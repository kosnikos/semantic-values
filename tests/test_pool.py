"""Pool plan and pool collection against fake transports and a fake clock (no network)."""

import json
import math
import threading
import time
from collections import Counter
from datetime import date
from pathlib import Path

import pytest
import yaml

from conftest import make_source
from semval.cli import main
from semval.sampling.adapters import adapters_for
from semval.sampling.depth import Bucket, DepthReport, LossRate, SourceDepth, write_depth
from semval.sampling.fetch import HostGate, PoliteFetcher, Response
from semval.sampling.index import DiscoveryMethod, FetchStatus, UrlIndex
from semval.sampling.pool import (
    PoolPlan,
    collect_pool,
    load_plan,
    plan_pool,
    render_plan,
    write_plan,
)
from semval.sampling.pool_plan import _allocate, is_pool_source
from semval.sampling.sample import doc_text_path
from semval.sampling.urls import canonical_url
from semval.sources import Source
from test_url_index import ALLOW_ALL, NoClock

YEAR = 2023
OPINION_RULES = {"include": ["^/opinion/"], "genre_rules": [{"pattern": "^/opinion/", "genre": "opinion"}]}  # fmt: skip


def source(sid: str, host: str, access: str = "free", **crawl) -> Source:
    config = {"sitemaps": [f"https://{host}/s.xml"], **OPINION_RULES, **crawl}
    return Source(**make_source(id=sid, country="GB", url=f"https://{host}/", languages=["en"],
                                access=access, crawl=config))  # fmt: skip


def depth_entry(src: Source, opinion: dict[int, int], loss: float = 0.0) -> SourceDepth:
    return SourceDepth(
        id=src.id, name=src.name, country=src.country, access=src.access, adapter="generic",
        status="ok", years={y: Bucket(urls=n, opinion=n) for y, n in opinion.items()},
        loss=LossRate(rate=loss, basis="own", fetched=10, ok=round(10 * (1 - loss))),
    )  # fmt: skip


def report(*entries: SourceDepth) -> DepthReport:
    return DepthReport(
        generated=date(2026, 11, 24), methods=["sitemap"], countries=["GB"],
        since=date(YEAR, 1, 1), until=date(YEAR, 12, 31), sample_per_year=5,
        max_sitemaps_per_year=24, sources=list(entries),
    )  # fmt: skip


def opinion_url(host: str, month: int, i: int) -> str:
    return f"https://{host}/opinion/{YEAR}/{month:02d}/{i:03d}"


def seed(index: UrlIndex, src: Source, per_month: dict[int, int]) -> list[str]:
    """Opinion URLs of ``src`` dated in the given months (PENDING), plus a news URL each."""
    host = str(src.url).split("/")[2]
    urls = [opinion_url(host, m, i) for m, n in per_month.items() for i in range(n)]
    items = [(u, src.id, DiscoveryMethod.SITEMAP, date(YEAR, int(u.split("/")[-2]), 10), "url_path")
             for u in urls]  # fmt: skip
    items += [(f"https://{host}/news/{YEAR}/{m:02d}/x", src.id, DiscoveryMethod.SITEMAP,
               date(YEAR, m, 10), "url_path") for m in per_month]  # fmt: skip
    index.add_many(items)
    return urls


def plan(tmp_path: Path, sources: list[Source], depth: DepthReport, seeds: dict[str, dict], **kw):
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        for src in sources:
            seed(index, src, seeds[src.id])
        args = {"countries": ["GB"], "since": YEAR, "until": YEAR, "per_year": 300,
                "max_source_share": 0.4, **kw}  # fmt: skip
        return plan_pool(depth, sources, index, **args)


def all_months(n: int) -> dict[int, int]:
    return dict.fromkeys(range(1, 13), n)


# -- plan -----------------------------------------------------------------------------------


def test_plan_caps_source_share(tmp_path: Path) -> None:
    a, b, c = source("gb-a", "a.test"), source("gb-b", "b.test"), source("gb-c", "c.test")
    depth = report(depth_entry(a, {YEAR: 1000}), depth_entry(b, {YEAR: 200}),
                   depth_entry(c, {YEAR: 200}))  # fmt: skip
    p = plan(tmp_path, [a, b, c], depth, {s.id: all_months(100) for s in (a, b, c)})
    (cy,) = p.years
    assert cy.target == 300 and not cy.thin
    # a's proportional share (214) is cut to 40% of 300; b and c absorb the excess
    assert {sid: s.target for sid, s in cy.sources.items()} == {"gb-a": 120, "gb-b": 90, "gb-c": 90}


def test_plan_shrinks_when_others_cannot_absorb(tmp_path: Path) -> None:
    a, b, c = source("gb-a", "a.test"), source("gb-b", "b.test"), source("gb-c", "c.test")
    depth = report(depth_entry(a, {YEAR: 1000}), depth_entry(b, {YEAR: 100}),
                   depth_entry(c, {YEAR: 50}))  # fmt: skip
    p = plan(tmp_path, [a, b, c], depth, {s.id: all_months(100) for s in (a, b, c)})
    (cy,) = p.years
    # 120/100/50 would give a 44% of 270: the cap is re-applied to what is planned
    assert {sid: s.target for sid, s in cy.sources.items()} == {
        "gb-a": 100,
        "gb-b": 100,
        "gb-c": 50,
    }
    assert cy.target == 250
    assert cy.uncapped == 300 and cy.forgone == 50


def test_plan_cap_reaches_a_fixed_point(tmp_path: Path) -> None:
    big, *small = [source(f"gb-{x}", f"{x}.test") for x in "abcd"]
    depth = report(depth_entry(big, {YEAR: 1000}), *(depth_entry(s, {YEAR: 10}) for s in small))
    p = plan(tmp_path, [big, *small], depth, {s.id: all_months(100) for s in [big, *small]})
    (cy,) = p.years
    assert cy.target == 50
    assert all(s.target <= 0.4 * cy.target for s in cy.sources.values())
    assert cy.sources["gb-a"].target == 20 and cy.forgone == 250
    text = render_plan(p)
    assert "forgone" in text and "forgoes 250 articles" in text

    a, b = big, small[0]
    two = plan(tmp_path / "2", [a, b], report(depth_entry(a, {YEAR: 1000}),
               depth_entry(b, {YEAR: 10})), {"gb-a": all_months(100), "gb-b": all_months(100)})  # fmt: skip
    assert two.years[0].target == 0  # two sources can never both be at most 40%
    assert two.years[0].uncapped == 300


def test_held_candidates_count_whole_in_month_supply(tmp_path: Path) -> None:
    a = source("gb-a", "a.test")
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        urls = seed(index, a, {1: 24})
        for i, url in enumerate(urls[:12]):
            index.record(canonical_url(url), FetchStatus.OK, doc_id=f"gb-a:{i}",
                         text_sha256=f"{i:064d}", page_date=date(YEAR, 1, 10), genre="opinion")  # fmt: skip
        p = plan_pool(report(depth_entry(a, {YEAR: 100}, loss=0.5)), [a], index,
                      countries=["GB"], since=YEAR, until=YEAR, max_source_share=1.0)  # fmt: skip
    sy = p.years[0].sources["gb-a"]
    assert sy.target == 18  # 12 held + 12 fetchable x 0.5, not 24 x 0.5
    assert sy.held == 12 and sy.pages == 12  # (18 - 12) / 0.5


def test_remainder_ties_do_not_favour_january() -> None:
    months = dict.fromkeys(range(1, 13), 1.0)
    got = _allocate(6, months, dict.fromkeys(range(1, 13), 5))
    chosen = {m for m, n in got.items() if n}
    assert len(chosen) == 6 and chosen != set(range(1, 7))
    assert _allocate(6, months, dict.fromkeys(range(1, 13), 5)) == got  # deterministic


def test_plan_spreads_months(tmp_path: Path) -> None:
    a = source("gb-a", "a.test")
    months = {**dict.fromkeys(range(1, 11), 20), 11: 2}  # December has no candidate
    p = plan(tmp_path, [a], report(depth_entry(a, {YEAR: 200})), {"gb-a": months},
             per_year=60, max_source_share=1.0)  # fmt: skip
    sy = p.years[0].sources["gb-a"]
    assert sy.target == 60 and sum(sy.months.values()) == 60
    assert sy.months.get(11) == 2 and sy.months.get(12, 0) == 0
    assert sorted(sy.months[m] for m in range(1, 11)) == [5, 5] + [6] * 8  # the remainder moved


def test_undated_urls_are_not_candidates(tmp_path: Path) -> None:
    a = source("gb-a", "a.test")
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        index.add_many([(f"https://a.test/opinion/u{i}", "gb-a", DiscoveryMethod.SITEMAP, None)
                        for i in range(50)])  # fmt: skip
        p = plan_pool(report(depth_entry(a, {YEAR: 50})), [a], index, countries=["GB"],
                      since=YEAR, until=YEAR, per_year=300, max_source_share=1.0)  # fmt: skip
    assert p.years[0].target == 0 and p.years[0].thin


def test_thin_year_planned_and_marked(tmp_path: Path) -> None:
    a = source("gb-a", "a.test", min_delay_s=10)
    b = source("gb-b", "b.test")
    depth = report(depth_entry(a, {YEAR: 20}, loss=0.5), depth_entry(b, {YEAR: 10}))
    seeds = {"gb-a": all_months(5), "gb-b": all_months(5)}
    strict = plan(tmp_path, [a, b], depth, seeds)
    (cy,) = strict.years
    assert cy.thin and cy.target == 0 and cy.uncapped == 20 and not cy.cap_exempt
    assert not strict.cap_exempt_thin

    p = plan(tmp_path / "2", [a, b], depth, seeds, cap_exempt_thin=True)
    (cy,) = p.years
    assert p.cap_exempt_thin and cy.cap_exempt
    assert cy.thin and cy.expected == pytest.approx(20)
    assert {sid: s.target for sid, s in cy.sources.items()} == {"gb-a": 10, "gb-b": 10}
    assert cy.target == 20 and cy.forgone == 0
    assert cy.sources["gb-a"].pages == 20  # 10 / (1 - 0.5)
    assert cy.sources["gb-b"].pages == 10
    assert p.pages == 30
    # hosts in parallel: the slowest group is a's 20 pages x 10 s
    assert p.hours >= 200 / 3600
    assert max(g.seconds for g in p.groups) == pytest.approx(200)
    assert load_plan(write_plan(p, tmp_path / "plan.json")).cap_exempt_thin


def test_cap_exemption_only_for_thin_years(tmp_path: Path) -> None:
    a, b = source("gb-a", "a.test"), source("gb-b", "b.test")
    depth = report(depth_entry(a, {YEAR: 100}), depth_entry(b, {YEAR: 100}))
    p = plan(tmp_path, [a, b], depth, {"gb-a": all_months(20), "gb-b": all_months(20)},
             cap_exempt_thin=True)  # fmt: skip
    (cy,) = p.years
    assert not cy.cap_exempt and cy.target == 0  # expected 200: not thin, so capped


def test_partial_paywall_excluded_by_default(tmp_path: Path) -> None:
    a = source("gb-a", "a.test")
    pp = source("gb-pp", "pp.test", access="partial_paywall")
    depth = report(depth_entry(a, {YEAR: 500}), depth_entry(pp, {YEAR: 500}))
    seeds = {"gb-a": all_months(50), "gb-pp": all_months(50)}
    p = plan(tmp_path, [a, pp], depth, seeds, max_source_share=1.0)
    assert set(p.years[0].sources) == {"gb-a"}
    p2 = plan(tmp_path / "2", [a, pp], depth, seeds, max_source_share=1.0,
              include_partial_paywall=True)  # fmt: skip
    assert set(p2.years[0].sources) == {"gb-a", "gb-pp"}


def test_partial_paywall_source_with_its_own_exception(tmp_path: Path) -> None:
    a = source("gb-a", "a.test")
    pp = source("gb-pp", "pp.test", access="partial_paywall")
    flagged = source("gb-ok", "ok.test", access="partial_paywall").model_dump(mode="json")
    ok = Source(**{**flagged, "pool_partial_paywall": True})
    assert not is_pool_source(pp, False) and is_pool_source(ok, False)
    assert is_pool_source(pp, True) and is_pool_source(ok, True)
    depth = report(*(depth_entry(s, {YEAR: 500}) for s in (a, pp, ok)))
    seeds = {"gb-a": all_months(50), "gb-pp": all_months(50), "gb-ok": all_months(50)}
    p = plan(tmp_path, [a, pp, ok], depth, seeds, max_source_share=1.0)
    assert set(p.years[0].sources) == {"gb-a", "gb-ok"}  # only the flagged one, by default


def test_plan_json_has_counts_only(tmp_path: Path) -> None:
    a, b = source("gb-a", "a.test"), source("gb-b", "b.test")
    depth = report(depth_entry(a, {YEAR: 100}), depth_entry(b, {YEAR: 100}))
    p = plan(tmp_path, [a, b], depth, {"gb-a": all_months(10), "gb-b": all_months(10)})
    path = write_plan(p, tmp_path / "pool" / "plan.json")
    text = path.read_text(encoding="utf-8")
    assert "http" not in text
    assert load_plan(path) == p


# -- collect --------------------------------------------------------------------------------


def article_html(url: str) -> str:
    y, m = url.split("/")[-3], url.split("/")[-2]  # .../opinion/2023/05/007
    obj = {"@type": "OpinionNewsArticle", "headline": f"SECRET-TITLE {url}",
           "datePublished": f"{y}-{m}-15", "articleBody": f"SECRET-BODY {url} " + "Words. " * 120}  # fmt: skip
    return (f'<html><head><script type="application/ld+json">{json.dumps(obj)}</script></head>'
            "<body></body></html>")  # fmt: skip


class SiteTransport:
    """Serves an opinion article for every /opinion/ URL; records concurrency per host."""

    def __init__(self, pause: float = 0.0, barrier: threading.Barrier | None = None) -> None:
        self.calls: list[str] = []
        self.pause = pause
        self.barrier = barrier
        self.overlapped = False
        self._lock = threading.Lock()
        self.active: Counter[str] = Counter()
        self.max_active: Counter[str] = Counter()

    def __call__(self, url: str, headers: dict[str, str]) -> Response:
        host = url.split("/")[2]
        with self._lock:
            self.calls.append(url)
            self.active[host] += 1
            self.max_active[host] = max(self.max_active[host], self.active[host])
        try:
            if url.endswith("/robots.txt"):
                return ALLOW_ALL
            if self.barrier is not None:
                try:
                    self.barrier.wait(timeout=5)
                    self.overlapped = True
                except threading.BrokenBarrierError:
                    pass
                self.barrier = None
            time.sleep(self.pause)
            if "/opinion/" in url:
                return Response(200, article_html(url))
            return Response(404, "")
        finally:
            with self._lock:
                self.active[host] -= 1

    def article_calls(self) -> Counter[str]:
        return Counter(u for u in self.calls if not u.endswith("/robots.txt"))


def collect(tmp_path: Path, p: PoolPlan, sources: list[Source], transport, adapters=None, **kw):
    def factory(gate: HostGate) -> PoliteFetcher:
        return PoliteFetcher("test-agent/0", cache_dir=tmp_path / "http", transport=transport,
                             clock=NoClock(), host_gate=gate)  # fmt: skip

    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        return collect_pool(p, sources, adapters or adapters_for(sources), index=index,
                            fetcher_factory=factory, raw_dir=tmp_path / "raw",
                            out_dir=tmp_path / "pool", **kw)  # fmt: skip


def two_hosts(tmp_path: Path) -> tuple[list[Source], PoolPlan]:
    a, b = source("gb-a", "a.test"), source("gb-b", "b.test")
    depth = report(depth_entry(a, {YEAR: 24}), depth_entry(b, {YEAR: 24}))
    p = plan(tmp_path, [a, b], depth, {"gb-a": all_months(2), "gb-b": all_months(2)},
             per_year=24, max_source_share=0.5)  # fmt: skip
    assert {s: y.target for s, y in p.years[0].sources.items()} == {"gb-a": 12, "gb-b": 12}
    return [a, b], p


def test_collect_parallel_hosts_sequential_per_host(tmp_path: Path) -> None:
    sources, p = two_hosts(tmp_path)
    transport = SiteTransport(pause=0.002, barrier=threading.Barrier(2))
    manifest = collect(tmp_path, p, sources, transport)
    assert transport.overlapped  # both hosts had a request in flight at once
    assert transport.max_active["a.test"] == 1 and transport.max_active["b.test"] == 1
    got = Counter(d.source_id for d in manifest.documents)
    assert got == {"gb-a": 12, "gb-b": 12}
    assert all("/news/" not in u for u in transport.calls)  # news URLs are never fetched
    months = Counter((d.source_id, d.date.month) for d in manifest.documents if d.date)
    assert set(months.values()) == {1}  # one per month per source


def test_collect_resumes_without_refetch(tmp_path: Path) -> None:
    sources, p = two_hosts(tmp_path)
    transport = SiteTransport()
    first = collect(tmp_path, p, sources, transport, max_requests=10)
    assert first.stopped_early is not None
    assert 0 < len(first.documents) < 24
    second = collect(tmp_path, p, sources, transport)
    assert second.stopped_early is None
    assert Counter(d.source_id for d in second.documents) == {"gb-a": 12, "gb-b": 12}
    assert max(transport.article_calls().values()) == 1  # nothing requested twice
    before = len(transport.article_calls())
    third = collect(tmp_path, p, sources, transport)
    assert len(transport.article_calls()) == before  # a finished pool requests nothing
    assert [d.id for d in third.documents] == [d.id for d in second.documents]
    stats = third.stats["gb-a:2023"]
    assert stats["target"] == 12 and stats["got"] == 12 and stats["held"] == 12


def test_collect_records_wrong_genre_in_index(tmp_path: Path) -> None:
    sources, p = two_hosts(tmp_path)
    bad = {opinion_url("a.test", 1, 0), opinion_url("a.test", 1, 1)}  # all of a's January

    class NewsInJanuary(SiteTransport):
        def __call__(self, url: str, headers: dict[str, str]) -> Response:
            if url in bad:
                self.calls.append(url)
                return Response(200, article_html(url).replace("OpinionNewsArticle", "NewsArticle"))
            return super().__call__(url, headers)

    # the rule says opinion from the path; the page itself says news: wrong genre
    sources = [source(s.id, str(s.url).split("/")[2], genre_rules=[]) for s in sources]
    manifest = collect(tmp_path, p, sources, NewsInJanuary())
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        for url in bad:
            row = index.row(canonical_url(url))
            assert row is not None and row.status is FetchStatus.WRONG_GENRE
    assert manifest.stats["gb-a:2023"]["wrong_genre"] == 2
    assert manifest.stats["gb-a:2023"]["got"] == 12  # January's share came from another month


def test_collect_accepts_interviews(tmp_path: Path) -> None:
    from semval.sampling.article import Genre
    from semval.sampling.pool_plan import OPINION_GENRES

    assert str(Genre.INTERVIEW) in OPINION_GENRES  # the pool's genres are all of Genre
    sources, p = two_hosts(tmp_path)
    talks = {opinion_url("a.test", 1, 0), opinion_url("a.test", 1, 1)}  # all of a's January

    class InterviewsInJanuary(SiteTransport):
        def __call__(self, url: str, headers: dict[str, str]) -> Response:
            if url in talks:
                self.calls.append(url)
                html = article_html(url).replace(
                    '"OpinionNewsArticle"', '"NewsArticle", "articleSection": "Interview"'
                )
                return Response(200, html)
            return super().__call__(url, headers)

    rules = [{"pattern": "^Interview$", "genre": "interview"}]  # the page's section decides
    sources = [source(s.id, str(s.url).split("/")[2], genre_rules=rules) for s in sources]
    manifest = collect(tmp_path, p, sources, InterviewsInJanuary())
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        rows = [index.row(canonical_url(url)) for url in talks]
        fetched = [r for r in rows if r is not None and r.status is not FetchStatus.PENDING]
        assert len(fetched) == 1  # one slot for January: the first interview filled it
        assert fetched[0].status is FetchStatus.OK
        assert fetched[0].genre == "interview" and fetched[0].doc_id is not None
    genres = Counter(d.genre for d in manifest.documents if d.source_id == "gb-a")
    assert genres["interview"] == 1  # January's one pool slot went to an interview
    assert manifest.stats["gb-a:2023"].get("wrong_genre", 0) == 0


def test_pool_manifest_has_no_titles_or_text(tmp_path: Path) -> None:
    sources, p = two_hosts(tmp_path)
    collect(tmp_path, p, sources, SiteTransport())
    out = tmp_path / "pool" / "pool-v0.yaml"
    text = out.read_text(encoding="utf-8")
    assert "SECRET-TITLE" not in text and "SECRET-BODY" not in text
    data = yaml.safe_load(text)
    assert data["name"] == "pool-v0" and len(data["documents"]) == 24
    for d in data["documents"]:
        assert "title" not in d and d["title_sha256"] and d["text_sha256"]
    assert any((tmp_path / "raw").glob("*.txt"))  # the text stays in the raw cache


def test_cli_pool_plan(tmp_path: Path, capsys) -> None:
    a, b = source("gb-a", "a.test"), source("gb-b", "b.test")
    registry = tmp_path / "sources.yaml"
    registry.write_text(yaml.safe_dump([json.loads(s.model_dump_json(exclude_none=True))
                                        for s in (a, b)]), encoding="utf-8")  # fmt: skip
    depth_path = write_depth(report(depth_entry(a, {YEAR: 100}), depth_entry(b, {YEAR: 100})),
                             tmp_path / "depth")  # fmt: skip
    index_path = tmp_path / "index" / "urls.sqlite"
    with UrlIndex(index_path) as index:
        seed(index, a, all_months(10))
        seed(index, b, all_months(10))
    out = tmp_path / "pool" / "plan.json"
    code = main(["pool", "plan", "--countries", "GB", "--since", str(YEAR), "--until", str(YEAR),
                 "--depth", str(depth_path), "--sources", str(registry), "--index",
                 str(index_path), "--out", str(out), "--max-source-share", "0.5",
                 "--cap-exempt-thin"])  # fmt: skip
    assert code == 0
    printed = capsys.readouterr().out
    assert "GB 2023" in printed and "hours" in printed
    assert "forgoes 0 articles" in printed
    saved = load_plan(out)
    assert saved.years[0].target == 200 and saved.cap_exempt_thin


def test_collect_halts_a_source_after_repeated_errors(tmp_path: Path, monkeypatch) -> None:
    sources, p = two_hosts(tmp_path)
    years = [p.years[0].model_copy(update={"year": y}) for y in range(2019, 2024)]
    p = p.model_copy(update={"years": years})
    calls: list[tuple[str, int]] = []

    def broken(self, source_id: str, start: date, end: date):
        calls.append((source_id, start.year))
        raise RuntimeError("systematic")

    monkeypatch.setattr(UrlIndex, "dated_urls", broken)
    manifest = collect(tmp_path, p, sources, SiteTransport())
    assert sorted(y for s, y in calls if s == "gb-a") == [2019, 2020, 2021]  # then halted
    assert manifest.stats["gb-a:halted"] == {"error": 3}
    assert manifest.stats["gb-a:2019"]["error"] == 1


def test_collect_halts_the_run_on_a_write_error(tmp_path: Path) -> None:
    sources, p = two_hosts(tmp_path)
    blocked = tmp_path / "raw"
    blocked.write_text("not a directory", encoding="utf-8")  # the raw text cannot be written
    transport = SiteTransport()
    manifest = collect(tmp_path, p, sources, transport)
    assert manifest.stopped_early is not None and "Error" in manifest.stopped_early
    assert not manifest.documents
    assert sum(c.get("error", 0) for c in manifest.stats.values()) >= 1
    assert len(transport.article_calls()) <= 2  # at most one page per worker, then stopped


# -- approximate (sampled_child) dates --------------------------------------------------------


def seed_child(index: UrlIndex, src: Source, real: dict[int, int], picked: date) -> list[str]:
    """Opinion URLs whose pages are dated in the years ``real`` gives (in the URL path, which
    the index is not told), all dated ``picked`` by their child sitemap's sampled article."""
    host = str(src.url).split("/")[2]
    urls = [f"https://{host}/opinion/{y}/06/{i:03d}" for y, n in real.items() for i in range(n)]
    index.add_many([(u, src.id, DiscoveryMethod.SITEMAP, picked, "sampled_child") for u in urls])
    return urls


def test_plan_counts_approximate_candidates(tmp_path: Path) -> None:
    a = source("gb-a", "a.test")
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        seed(index, a, {1: 10})  # dated by their URL path
        seed_child(index, a, {YEAR: 30}, date(YEAR, 6, 1))
        p = plan_pool(report(depth_entry(a, {YEAR: 40})), [a], index, countries=["GB"],
                      since=YEAR, until=YEAR, max_source_share=1.0)  # fmt: skip
    sy = p.years[0].sources["gb-a"]
    assert sy.candidates == 40 and sy.approx == 30 and sy.target == 40
    assert sy.months == {1: 10, 6: 30}  # a child's URLs fall in its dating article's month
    text = render_plan(p)
    assert "gb-a 40/40 ~75%" in text
    assert "30 of 40 candidates (75%)" in text and "own date decides its year" in text
    path = write_plan(p, tmp_path / "plan.json")
    assert load_plan(path) == p
    old = json.loads(path.read_text(encoding="utf-8"))  # a plan written before `approx`
    del old["years"][0]["sources"]["gb-a"]["approx"]
    assert PoolPlan.model_validate(old).years[0].sources["gb-a"].approx == 0


def plan_years(tmp_path: Path, a: Source, depth: dict[int, int], seeding) -> PoolPlan:
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        seeding(index)
        return plan_pool(report(depth_entry(a, depth)), [a], index, countries=["GB"],
                         since=YEAR - 1, until=YEAR, max_source_share=1.0)  # fmt: skip


def spill_plan(tmp_path: Path, a: Source, late_target: int) -> PoolPlan:
    """2022: two pages of 2023 picked in May (child-dated), four of 2022 in June; 2023: two
    URL-path-dated candidates in March and a target of ``late_target``."""

    def seeding(index: UrlIndex) -> None:
        seed_child(index, a, {YEAR: 2}, date(YEAR - 1, 5, 1))  # really of YEAR
        seed_child(index, a, {YEAR - 1: 4}, date(YEAR - 1, 6, 1))
        index.add_many([(f"https://a.test/opinion/{YEAR}/03/{i:03d}", "gb-a",
                         DiscoveryMethod.SITEMAP, date(YEAR, 3, 15), "url_path")
                        for i in range(2)])  # fmt: skip

    p = plan_years(tmp_path, a, {YEAR - 1: 4, YEAR: late_target}, seeding)
    assert {cy.year: cy.sources["gb-a"].target for cy in p.years} == {
        YEAR - 1: 4, YEAR: late_target,
    }  # fmt: skip
    assert p.years[0].sources["gb-a"].months == {5: 2, 6: 2}  # May is taken first
    return p


SPILLED = [f"https://a.test/opinion/{YEAR}/06/{i:03d}" for i in range(2)]  # 2023 pages
MARCH = [f"https://a.test/opinion/{YEAR}/03/{i:03d}" for i in range(2)]


def test_collect_holds_a_page_for_its_own_year(tmp_path: Path) -> None:
    a = source("gb-a", "a.test")
    p = spill_plan(tmp_path, a, late_target=2)
    transport = SiteTransport()
    manifest = collect(tmp_path, p, [a], transport)
    early, late = manifest.stats[f"gb-a:{YEAR - 1}"], manifest.stats[f"gb-a:{YEAR}"]
    assert early["other_year"] == 2  # both May picks were 2023 pages
    assert early["got"] == 4 and early["fetched"] == 4  # 2022 drew others for them
    assert manifest.stats[f"GB:{YEAR - 1}"]["other_year"] == 2
    assert manifest.stats[f"GB:{YEAR}"]["from_other_year"] == 2
    assert late["got"] == 2 and late["held"] == 2 and late.get("tried", 0) == 0
    years = Counter(d.date.year for d in manifest.documents if d.date)
    assert years == {YEAR - 1: 4, YEAR: 2}
    assert len({d.id for d in manifest.documents}) == len(manifest.documents)
    calls = transport.article_calls()
    assert max(calls.values()) == 1 and not set(MARCH) & set(calls)  # 2023 needed no fetch
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        for url in SPILLED:  # held for 2023, with their own date
            row = index.row(canonical_url(url))
            assert row.status is FetchStatus.OK
            assert row.page_date.year == YEAR and row.doc_id is not None


def test_collect_spill_never_exceeds_the_other_year_target(tmp_path: Path) -> None:
    a = source("gb-a", "a.test")
    p = spill_plan(tmp_path, a, late_target=1)
    transport = SiteTransport()
    manifest = collect(tmp_path, p, [a], transport)
    assert manifest.stats[f"gb-a:{YEAR - 1}"]["other_year"] == 2
    assert manifest.stats[f"GB:{YEAR}"]["from_other_year"] == 1  # one room left in 2023
    assert manifest.stats[f"gb-a:{YEAR}"]["got"] == 1
    years = Counter(d.date.year for d in manifest.documents if d.date)
    assert years == {YEAR - 1: 4, YEAR: 1}  # the target, not the spill
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        rows = [index.row(canonical_url(u)) for u in SPILLED]
        assert all(r.doc_id is not None and r.page_date.year == YEAR for r in rows)  # held
    again = collect(tmp_path, p, [a], transport)  # a rerun gives the same totals
    assert Counter(d.date.year for d in again.documents if d.date) == years
    assert max(transport.article_calls().values()) == 1


def test_collect_caps_draws_for_other_years(tmp_path: Path) -> None:
    a = source("gb-a", "a.test")
    p = plan_years(tmp_path, a, {YEAR - 1: 2},
                   lambda index: seed_child(index, a, {YEAR: 8}, date(YEAR - 1, 6, 1)))  # fmt: skip
    sy = p.years[0].sources["gb-a"]
    assert p.years[0].year == YEAR - 1 and sy.target == 2 and sy.pages == 2 and sy.approx == 8
    transport = SiteTransport()
    manifest = collect(tmp_path, p, [a], transport)
    stats = manifest.stats[f"gb-a:{YEAR - 1}"]
    # 2 x 2 tries, plus 0.5 x 2 = 1 extra draw for the picks of another year: then it stops
    assert stats["tried"] == 5 and stats["other_year"] == 5 and stats["got"] == 0
    assert len(transport.article_calls()) == 5
    assert manifest.stats[f"GB:{YEAR - 1}"]["other_year"] == 5
    assert not manifest.documents  # no target in 2023: held in the index only, as on a rerun
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        rows = index.dated_urls("gb-a", date(YEAR, 1, 1), date(YEAR, 12, 31))
        assert sum(r.doc_id is not None and r.page_date.year == YEAR for r in rows) == 5


# -- per-source share cap ---------------------------------------------------------------------


def test_source_own_cap_frees_slots_for_others(tmp_path: Path) -> None:
    a = source("gb-a", "a.test", max_pool_share=0.05)
    b, c = source("gb-b", "b.test"), source("gb-c", "c.test")
    depth = report(depth_entry(a, {YEAR: 1000}), depth_entry(b, {YEAR: 200}),
                   depth_entry(c, {YEAR: 200}))  # fmt: skip
    p = plan(tmp_path, [a, b, c], depth, {s.id: all_months(100) for s in (a, b, c)},
             max_source_share=0.6)  # fmt: skip
    (cy,) = p.years
    got = {sid: s.target for sid, s in cy.sources.items()}
    assert cy.target == 300 and got["gb-a"] == 15 and got["gb-b"] + got["gb-c"] == 285
    assert cy.sources["gb-a"].max_share == 0.05 and cy.sources["gb-b"].max_share is None
    assert "[cap 5%]" in render_plan(p)
    assert load_plan(write_plan(p, tmp_path / "plan.json")).years[0].sources["gb-a"].max_share


def test_source_cap_above_global_has_no_effect(tmp_path: Path) -> None:
    kw = {"gb-a": 1000, "gb-b": 200, "gb-c": 200}
    plans = []
    for i, own in enumerate((None, 0.9)):
        extra = {} if own is None else {"max_pool_share": own}
        a = source("gb-a", "a.test", **extra)
        b, c = source("gb-b", "b.test"), source("gb-c", "c.test")
        depth = report(*(depth_entry(s, {YEAR: kw[s.id]}) for s in (a, b, c)))
        p = plan(tmp_path / str(i), [a, b, c], depth, {s.id: all_months(100) for s in (a, b, c)})
        plans.append(p.years[0])
    assert {k: v.target for k, v in plans[0].sources.items()} == \
           {k: v.target for k, v in plans[1].sources.items()}  # fmt: skip
    assert plans[1].sources["gb-a"].max_share is None


@pytest.mark.parametrize("bad", [0, -0.1, 1.5])
def test_invalid_source_cap_rejected(bad: float) -> None:
    with pytest.raises(ValueError):
        source("gb-a", "a.test", max_pool_share=bad)
    assert source("gb-a", "a.test", max_pool_share=1).crawl.max_pool_share == 1


def test_thin_exemption_lifts_global_cap_not_own(tmp_path: Path) -> None:
    a = source("gb-a", "a.test", max_pool_share=0.2)
    b = source("gb-b", "b.test")
    depth = report(depth_entry(a, {YEAR: 30}), depth_entry(b, {YEAR: 10}))
    seeds = {"gb-a": all_months(5), "gb-b": all_months(5)}
    p = plan(tmp_path, [a, b], depth, seeds, cap_exempt_thin=True)
    (cy,) = p.years
    assert cy.cap_exempt and cy.thin and cy.uncapped == 40
    # the global 40% cap is lifted (b takes all 10), but a keeps its own 20% of what is planned
    ta, tb = cy.sources["gb-a"].target, cy.sources["gb-b"].target
    assert tb == 10 and ta == 2 and ta <= math.floor(0.2 * cy.target + 1e-9)


def test_collect_reparses_held_documents_after_a_reset(tmp_path: Path) -> None:
    """A held page reset to PENDING (``semval index reset --include-ok``) is parsed again from
    the HTTP cache and replaces its document: same id and slot, the new text, no request."""
    sources, p = two_hosts(tmp_path)
    transport = SiteTransport()
    first = collect(tmp_path, p, sources, transport)
    held = {d.id: d for d in first.documents if d.source_id == "gb-a"}
    assert len(held) == 12
    requested = Counter(transport.article_calls())
    # an adapter fix, seen as a fuller text in the cached pages of a's held documents
    fetcher = PoliteFetcher("test-agent/0", cache_dir=tmp_path / "http", clock=NoClock())
    for doc in held.values():
        fetcher._cache_write(doc.url, article_html(doc.url).replace("Words.", "More words."))
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        done = index.reset("gb-a", [FetchStatus.OK], include_ok=True)
        assert len(done) == 12  # the held pages (a's other pages were never fetched)
        # new candidates found since, some ranked above the held pages in their month
        index.add_many([(opinion_url("a.test", m, i), "gb-a", DiscoveryMethod.SITEMAP,
                         date(YEAR, m, 10), "url_path")
                        for m in range(1, 13) for i in range(2, 12)])  # fmt: skip

    second = collect(tmp_path, p, sources, transport)
    assert transport.article_calls() == requested  # read from the cache: no request
    again = {d.id: d for d in second.documents if d.source_id == "gb-a"}
    assert again.keys() == held.keys()  # the same documents keep their slots, once each
    assert len(second.documents) == len(first.documents) == 24
    for doc_id, doc in again.items():
        assert doc.text_sha256 != held[doc_id].text_sha256  # the new text replaced the old
        text = doc_text_path(tmp_path / "raw", doc_id).read_text(encoding="utf-8")
        assert "More words." in text
    stats = second.stats["gb-a:2023"]
    assert stats["reparsed"] == 12 and stats["got"] == 12
    assert stats.get("tried", 0) == 0  # re-parses spend no tries
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        rows = [index.row(canonical_url(d.url)) for d in again.values()]
        assert all(r.status is FetchStatus.OK and r.text_sha256 for r in rows)


def test_collect_never_refetches_a_reset_page_gone_from_the_cache(tmp_path: Path) -> None:
    sources, p = two_hosts(tmp_path)
    transport = SiteTransport()
    first = collect(tmp_path, p, sources, transport)
    doc = next(d for d in first.documents if d.source_id == "gb-a")
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        index.reset("gb-a", [FetchStatus.OK], include_ok=True)
    fetcher = PoliteFetcher("test-agent/0", cache_dir=tmp_path / "http", clock=NoClock())
    fetcher._cache_path(doc.url).unlink()  # the cache lost this page
    second = collect(tmp_path, p, sources, transport)
    assert transport.article_calls()[doc.url] == 1  # fetched once, ever
    kept = [d for d in second.documents if d.id == doc.id]
    assert [d.text_sha256 for d in kept] == [doc.text_sha256]  # the old document stays
    assert second.stats["gb-a:2023"]["reparse_not_cached"] == 1
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        assert index.row(canonical_url(doc.url)).status is FetchStatus.OK


class _OutOfScopeFor:
    """The generic adapter, but ``urls`` are out of scope (as an adapter change could make them)."""

    def __init__(self, inner, urls: set[str]) -> None:
        self.inner, self.urls = inner, urls
        self.source_id = inner.source_id

    def list_candidates(self, *args, **kwargs):
        return self.inner.list_candidates(*args, **kwargs)

    def parse(self, url: str, html: str):
        from semval.sampling.article import OutOfScope

        if url in self.urls:
            raise OutOfScope(f"test: {url}")
        return self.inner.parse(url, html)


def _reset_with_page(tmp_path: Path, doc_url: str, html: str) -> None:
    """Reset gb-a's held pages for a re-parse; ``doc_url``'s cached page becomes ``html``."""
    fetcher = PoliteFetcher("test-agent/0", cache_dir=tmp_path / "http", clock=NoClock())
    fetcher._cache_write(doc_url, html)
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        index.reset("gb-a", [FetchStatus.OK], include_ok=True)


def _assert_old_doc_kept(tmp_path: Path, manifest, old, old_text: str) -> None:
    kept = [d for d in manifest.documents if d.id == old.id]
    assert [(d.text_sha256, d.date) for d in kept] == [(old.text_sha256, old.date)]
    assert doc_text_path(tmp_path / "raw", old.id).read_text(encoding="utf-8") == old_text
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        row = index.row(canonical_url(old.url))
        assert row.status is FetchStatus.OK
        assert (row.doc_id, row.text_sha256, row.page_date, row.genre) == (
            old.id, old.text_sha256, old.date, old.genre,
        )  # fmt: skip


@pytest.mark.parametrize(
    "outcome",
    ["parse_error", "too_short", "wrong_genre", "out_of_scope", "duplicate_text", "not_free"],
)
def test_a_failed_reparse_keeps_the_held_document(tmp_path: Path, outcome: str) -> None:
    sources, p = two_hosts(tmp_path)
    if outcome == "wrong_genre":  # the page, not the URL, decides the genre
        sources = [source(s.id, str(s.url).split("/")[2], genre_rules=[]) for s in sources]
    transport = SiteTransport()
    first = collect(tmp_path, p, sources, transport)
    held = sorted((d for d in first.documents if d.source_id == "gb-a"), key=lambda d: d.url)
    old, other = held[0], held[1]
    old_text = doc_text_path(tmp_path / "raw", old.id).read_text(encoding="utf-8")
    html = {
        "parse_error": "<html><body></body></html>",
        "too_short": article_html(old.url).replace("Words. ", ""),
        "wrong_genre": article_html(old.url).replace("OpinionNewsArticle", "NewsArticle"),
        "out_of_scope": article_html(old.url).replace("Words.", "More words."),
        "duplicate_text": article_html(other.url),  # the text of another held document
        "not_free": article_html(old.url).replace(
            '"@type"', '"isAccessibleForFree": false, "@type"'
        ),
    }[outcome]
    _reset_with_page(tmp_path, old.url, html)
    adapters = adapters_for(sources)
    if outcome == "out_of_scope":
        adapters["gb-a"] = _OutOfScopeFor(adapters["gb-a"], {old.url})
    requested = Counter(transport.article_calls())

    second = collect(tmp_path, p, sources, transport, adapters=adapters)
    assert transport.article_calls() == requested  # no request
    assert len(second.documents) == len(first.documents) == 24
    assert {d.id for d in second.documents} == {d.id for d in first.documents}
    _assert_old_doc_kept(tmp_path, second, old, old_text)
    stats = second.stats["gb-a:2023"]
    assert stats["reparse_failed"] == 1 and stats["reparsed"] == 11 and stats["got"] == 12
    third = collect(tmp_path, p, sources, transport, adapters=adapters)  # held again, as is
    _assert_old_doc_kept(tmp_path, third, old, old_text)
    assert third.stats["gb-a:2023"]["held"] == 12


def test_a_reparse_moving_to_a_full_year_keeps_the_held_document(tmp_path: Path) -> None:
    a = source("gb-a", "a.test")

    def seeding(index: UrlIndex) -> None:
        index.add_many([(f"https://a.test/opinion/{y}/{m:02d}/000", "gb-a",
                         DiscoveryMethod.SITEMAP, date(y, m, 10), "url_path")
                        for y in (YEAR - 1, YEAR) for m in range(1, 13)])  # fmt: skip

    p = plan_years(tmp_path, a, {YEAR - 1: 12, YEAR: 12}, seeding)
    assert {cy.year: cy.sources["gb-a"].target for cy in p.years} == {YEAR - 1: 12, YEAR: 12}
    transport = SiteTransport()
    first = collect(tmp_path, p, [a], transport)
    assert len(first.documents) == 24
    old = next(d for d in first.documents if d.url == f"https://a.test/opinion/{YEAR}/01/000")
    old_text = doc_text_path(tmp_path / "raw", old.id).read_text(encoding="utf-8")
    moved = article_html(old.url).replace(
        f'"datePublished": "{YEAR}-', f'"datePublished": "{YEAR - 1}-'
    )
    assert moved != article_html(old.url)
    _reset_with_page(tmp_path, old.url, moved)  # now dated in 2022, which is full by then

    second = collect(tmp_path, p, [a], transport)
    _assert_old_doc_kept(tmp_path, second, old, old_text)
    assert Counter(d.date.year for d in second.documents if d.date) == {YEAR - 1: 12, YEAR: 12}
    assert second.stats[f"gb-a:{YEAR}"]["reparse_failed"] == 1
    assert max(transport.article_calls().values()) == 1
    assert len(transport.article_calls()) == 24  # no new request


def _with_months(p: PoolPlan, sid: str, months: dict[int, int]) -> PoolPlan:
    """``p`` with source ``sid``'s month quotas replaced (its target and pages their sum)."""
    (cy,) = p.years
    total = sum(months.values())
    sy = cy.sources[sid].model_copy(update={"months": months, "target": total, "pages": total})
    cy = cy.model_copy(update={"sources": {sid: sy}, "target": total})
    return p.model_copy(update={"years": [cy]})


def test_a_rerun_takes_every_held_document_before_a_fresh_try(tmp_path: Path) -> None:
    """Held documents of an over-quota month are taken before any fresh try in another month:
    a rerun never drops a held document nor requests a page while held ones wait."""
    a = source("gb-a", "a.test")
    depth = report(depth_entry(a, {YEAR: 20}))
    base = plan(tmp_path, [a], depth, {"gb-a": {1: 10, 2: 10}}, per_year=12,
                max_source_share=1.0)  # fmt: skip
    transport = SiteTransport()
    first = collect(tmp_path, _with_months(base, "gb-a", {1: 8, 2: 4}), [a], transport)
    assert Counter(d.date.month for d in first.documents if d.date) == {1: 8, 2: 4}
    requested = Counter(transport.article_calls())

    second = collect(tmp_path, _with_months(base, "gb-a", {1: 6, 2: 6}), [a], transport)
    assert transport.article_calls() == requested  # no fresh request while held ones wait
    assert {d.id for d in second.documents} == {d.id for d in first.documents}
    stats = second.stats["gb-a:2023"]
    assert stats["held"] == 12 and stats["got"] == 12 and stats.get("tried", 0) == 0


class GoneSitesBusyArchive:
    """Every live page is gone (404), so each worker asks web.archive.org; the archive answers
    ``first`` (a plain 503) ``overloaded`` times, then a bot challenge (or 503 for ever)."""

    def __init__(self, overloaded: int | None) -> None:
        self.overloaded = overloaded  # None: overloaded for ever
        self.archive: list[tuple[str, int]] = []  # (url, status) served by the archive
        self._lock = threading.Lock()

    def __call__(self, url: str, headers: dict[str, str]) -> Response:
        if url.endswith("/robots.txt"):
            return ALLOW_ALL
        if "web.archive.org" not in url:
            return Response(404, "")
        with self._lock:
            served = sum(1 for u, _ in self.archive if not u.endswith("/robots.txt"))
            if self.overloaded is None or served < self.overloaded:
                response = Response(503, "Service Unavailable")
            else:
                response = Response(403, "<html><title>Just a moment...</title>cf-chl</html>")
            self.archive.append((url, response.status))
        return response


def test_an_archive_challenge_stops_every_worker(tmp_path: Path) -> None:
    sources, p = two_hosts(tmp_path)
    transport = GoneSitesBusyArchive(overloaded=1)
    collect(tmp_path, p, sources, transport)
    statuses = [s for _, s in transport.archive]
    assert statuses == [503, 403]  # one back-off retry, then the challenge: nothing after it


def test_one_archive_back_off_for_all_workers(tmp_path: Path) -> None:
    sources, p = two_hosts(tmp_path)
    transport = GoneSitesBusyArchive(overloaded=None)
    manifest = collect(tmp_path, p, sources, transport)
    # each worker's turns on the shared archive count among its own requests
    counted = sum(c.get("requests", 0) for k, c in manifest.stats.items() if k.startswith("gb-"))
    assert counted == manifest.requests
    # one back-off ladder (30 s ... 600 s: 6 waits, 7 requests) for the run, then stopped
    assert len(transport.archive) == 7
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        assert index.row(canonical_url(opinion_url("b.test", 1, 0))).status is FetchStatus.GONE
