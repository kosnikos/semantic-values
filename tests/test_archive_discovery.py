"""Archive-index discovery (method 3) and the archived-copy fallback, against fake transports.

All CDX and NDJSON responses are synthetic; no network, no real article titles or text.
"""

import json
import re
import sqlite3
from collections import Counter
from collections.abc import Callable
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from conftest import bare, make_source
from semval.sampling.adapters import adapters_for
from semval.sampling.archive import wayback_lookup_url
from semval.sampling.crawl_config import CrawlConfig
from semval.sampling.depth import Bucket, render_depth_md, run_depth
from semval.sampling.discovery import DiscoveredUrl
from semval.sampling.discovery.commoncrawl import CommonCrawlDiscovery
from semval.sampling.discovery.sitemaps import _path_date
from semval.sampling.discovery.wayback import WaybackDiscovery
from semval.sampling.fetch import (
    FetchOutcome,
    HostGate,
    PoliteFetcher,
    RequestBudgetExceeded,
    Response,
)
from semval.sampling.index import DiscoveryMethod, FetchStatus, IndexedFetcher, UrlIndex
from semval.sampling.urls import canonical_url
from semval.sources import Source
from test_url_index import ALLOW_ALL, FREE, PAID, NoClock

SINCE, UNTIL = date(2023, 1, 1), date(2024, 12, 31)
WB = DiscoveryMethod.WAYBACK
CC = DiscoveryMethod.COMMONCRAWL
SM = DiscoveryMethod.SITEMAP
OPINION_RULES = {"include": ["^/opinion/"], "genre_rules": [{"pattern": "^/opinion/", "genre": "opinion"}]}  # fmt: skip


class Router:
    """A transport answering from a handler; robots.txt allows everything unless given."""

    def __init__(
        self, handler: Callable[[str], Response], robots: dict[str, Response] | None = None
    ) -> None:
        self.handler = handler
        self.robots = robots or {}
        self.calls: list[str] = []

    def __call__(self, url: str, headers: dict[str, str]) -> Response:
        self.calls.append(url)
        if url.endswith("/robots.txt"):
            return self.robots.get(url, ALLOW_ALL)
        return self.handler(url)

    def pages(self) -> list[str]:
        return [u for u in self.calls if not u.endswith("/robots.txt")]

    def on(self, host: str) -> list[str]:
        return [u for u in self.pages() if urlsplit(u).netloc == host]


class FakeClock:
    def __init__(self) -> None:
        self.t = 0.0
        self.sleeps: list[float] = []

    def now(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.t += seconds


def source(sid: str = "gb-a", host: str = "a.test", **overrides) -> Source:
    fields = {"country": "GB", "url": f"https://{host}/", "languages": ["en"], **overrides}
    return Source(**make_source(id=sid, **fields))


def fetcher(tmp_path: Path, transport, clock=None, gate: HostGate | None = None) -> PoliteFetcher:
    return PoliteFetcher(
        "test-agent/0", cache_dir=tmp_path / "http", transport=transport,
        clock=clock or NoClock(), host_gate=gate,
    )  # fmt: skip


def query(url: str) -> dict[str, list[str]]:
    return parse_qs(urlsplit(url).query)


def cdx_json(rows: list[tuple[str, str]], resume: str | None = None) -> str:
    """A Wayback CDX JSON page: a header row, rows, and maybe [] and a resume key."""
    data: list[list[str]] = [["original", "timestamp", "statuscode", "mimetype"]]
    data += [[url, ts, "200", "text/html"] for url, ts in rows]
    if resume is not None:
        data += [[], [resume]]
    return json.dumps(data)


def cc_lines(*records: dict) -> str:
    return "\n".join(json.dumps(r) for r in records) + "\n"


def cc_record(url: str, ts: str, status: str = "200", mime: str = "text/html") -> dict:
    return {"urlkey": "x", "timestamp": ts, "url": url, "status": status, "mime": mime}


def collinfo(*ids: str) -> str:
    return json.dumps(
        [{"id": i, "name": i, "cdx-api": f"https://index.commoncrawl.org/{i}-index"} for i in ids]
    )


def is_wayback_cdx(url: str) -> bool:
    parts = urlsplit(url)
    return parts.netloc == "web.archive.org" and parts.path == "/cdx/search/cdx"


# -- Wayback ----------------------------------------------------------------------------------


def test_wayback_cdx_parsed_and_paged(tmp_path: Path) -> None:
    pages = {
        ("2023", None): cdx_json(
            [("http://a.test/opinion/first", "20230310120000"),
             ("https://www.a.test/opinion/2022/12/30/dated", "20230105000000")],  # path date out
            resume="k1",
        ),
        ("2023", "k1"): cdx_json(
            [("https://a.test/opinion/second", "20231101000000"),
             ("https://a.test/opinion/", "20230101000000")],  # the section front: not an article
        ),
        ("2024", None): cdx_json(
            [("https://a.test/opinion/first/", "20240101000000"),  # seen in 2023: earliest kept
             ("https://a.test/opinion/third?page=2", "20240202000000"),  # a query variant
             ("https://a.test/opinion/2024/02/03/fourth", "20240505000000"),
             ("https://a.test/opinion/live-blog", "20240606000000")],  # excluded
        ),
    }  # fmt: skip

    def handler(url: str) -> Response:
        assert is_wayback_cdx(url), url
        q = query(url)
        assert q["url"] == ["a.test/opinion/*"]
        assert q["output"] == ["json"]
        assert q["fl"] == ["original,timestamp,statuscode,mimetype"]
        assert q["filter"] == ["statuscode:200", "mimetype:text/html"]
        assert q["collapse"] == ["urlkey"]
        assert q["showResumeKey"] == ["true"]
        assert int(q["limit"][0]) > 0
        assert q["from"] == q["to"]
        return Response(200, pages[(q["from"][0], q.get("resumeKey", [None])[0])])

    crawl = {"archive_prefixes": ["/opinion/"], "exclude": ["^/opinion/live-"], **OPINION_RULES}
    src = source(crawl=crawl)
    transport = Router(handler)
    wayback = WaybackDiscovery()
    found = list(wayback.discover(src, src.crawl, fetcher(tmp_path, transport), SINCE, UNTIL))

    assert sorted(found, key=lambda d: d.url) == [
        DiscoveredUrl("http://a.test/opinion/first", date(2023, 3, 10), "first_capture", WB),
        DiscoveredUrl("https://a.test/opinion/2024/02/03/fourth", date(2024, 2, 3), "url_path", WB),
        DiscoveredUrl("https://a.test/opinion/second", date(2023, 11, 1), "first_capture", WB),
    ]  # fmt: skip
    assert len(transport.on("web.archive.org")) == 3  # two pages for 2023, one for 2024
    assert wayback.status == "ok"
    assert wayback.requests == 4  # robots.txt and three CDX pages

    # A rerun reads every CDX page from the cache.
    again = list(wayback.discover(src, src.crawl, fetcher(tmp_path, transport), SINCE, UNTIL))
    assert sorted(again, key=lambda d: d.url) == sorted(found, key=lambda d: d.url)
    assert len(transport.on("web.archive.org")) == 3


def test_wayback_without_prefixes_is_not_applicable(tmp_path: Path) -> None:
    src = source(crawl={"sitemaps": ["https://a.test/s.xml"]})
    transport = Router(lambda url: Response(404, ""))
    wayback = WaybackDiscovery()
    assert list(wayback.discover(src, src.crawl, fetcher(tmp_path, transport), SINCE, UNTIL)) == []
    assert wayback.status == "n/a"
    assert transport.calls == []


def test_archive_robots_disallow_skips_method(tmp_path: Path) -> None:
    robots = {"https://web.archive.org/robots.txt": Response(200, "User-agent: *\nDisallow: /cdx/\n")}  # fmt: skip
    transport = Router(lambda url: Response(200, cdx_json([])), robots)
    src = source(crawl={"archive_prefixes": ["/opinion/"]})
    wayback = WaybackDiscovery()
    assert list(wayback.discover(src, src.crawl, fetcher(tmp_path, transport), SINCE, UNTIL)) == []
    assert wayback.status == "robots"
    assert transport.pages() == []  # never circumvented


# -- Common Crawl -----------------------------------------------------------------------------


def test_commoncrawl_crawls_limited_to_window(tmp_path: Path) -> None:
    crawls = collinfo(
        "CC-MAIN-2025-05", "CC-MAIN-2024-33", "CC-MAIN-2024-10", "CC-MAIN-2023-40",
        "CC-MAIN-2023-23", "CC-MAIN-2023-14", "CC-MAIN-2023-06", "CC-MAIN-2019-04",
    )  # fmt: skip
    answers = {
        "CC-MAIN-2023-14": cc_lines(
            cc_record("https://a.test/opinion/x", "20230320101010"),
            cc_record("https://a.test/opinion/moved", "20230321101010", status="301"),
            cc_record("https://a.test/opinion/pic.jpg", "20230322101010", mime="image/jpeg"),
        ),
        "CC-MAIN-2023-40": cc_lines(
            cc_record("https://a.test/opinion/x", "20231001000000"),
            {"urlkey": "z", "timestamp": "20231002000000", "url": "https://www.a.test/opinion/z/",
             "status": "200", "mime-detected": "text/html"},
        ),
        "CC-MAIN-2024-10": cc_lines(cc_record("http://a.test/opinion/x", "20240303000000")),
    }  # fmt: skip

    def handler(url: str) -> Response:
        parts = urlsplit(url)
        assert parts.netloc == "index.commoncrawl.org", url
        if parts.path == "/collinfo.json":
            return Response(200, crawls)
        crawl_id = parts.path.strip("/").removesuffix("-index")
        q = query(url)
        assert q["url"][0].endswith(".test/opinion/*") and q["output"] == ["json"]
        if crawl_id in answers:
            return Response(200, answers[crawl_id])
        return Response(404, '{"message": "No Captures found for: a.test/opinion/*"}')

    src = source(crawl={"archive_prefixes": ["/opinion/"], **OPINION_RULES})
    transport = Router(handler)
    cc = CommonCrawlDiscovery(crawls_per_year=2)
    found = list(cc.discover(src, src.crawl, fetcher(tmp_path, transport), SINCE, UNTIL))

    queried = {urlsplit(u).path.strip("/").removesuffix("-index") for u in transport.pages()}
    # 2023 has four crawls: two, evenly spread; 2024 has two: both; 2019 and 2025 are outside.
    assert queried == {
        "collinfo.json", "CC-MAIN-2023-14", "CC-MAIN-2023-40", "CC-MAIN-2024-10", "CC-MAIN-2024-33"
    }  # fmt: skip
    assert sorted(found, key=lambda d: d.url) == [
        DiscoveredUrl("https://a.test/opinion/x", date(2023, 3, 20), "first_capture", CC),
        DiscoveredUrl("https://www.a.test/opinion/z/", date(2023, 10, 2), "first_capture", CC),
    ]
    assert cc.status == "ok"

    # collinfo.json is read once per run; a second source asks only the crawls.
    other = source("gb-b", host="b.test", crawl={"archive_prefixes": ["/opinion/"]})
    before = len(transport.pages())
    list(cc.discover(other, other.crawl, fetcher(tmp_path, transport), SINCE, UNTIL))
    assert len(transport.pages()) == before + 4

    # A rerun (a new run: new discovery, new fetcher) asks nothing: the answers, the 404 of
    # CC-MAIN-2024-33 too, are cached.
    before = len(transport.pages())
    rerun = CommonCrawlDiscovery(crawls_per_year=2)
    again = list(rerun.discover(src, src.crawl, fetcher(tmp_path, transport), SINCE, UNTIL))
    assert again == found
    assert len(transport.pages()) == before
    assert rerun.status == "ok"


def test_commoncrawl_without_crawl_list_is_error(tmp_path: Path) -> None:
    transport = Router(lambda url: Response(403, "Forbidden"))
    cc = CommonCrawlDiscovery()
    for sid in ("gb-a", "gb-b"):
        src = source(sid, host=f"{sid}.test", crawl={"archive_prefixes": ["/opinion/"]})
        assert list(cc.discover(src, src.crawl, fetcher(tmp_path, transport), SINCE, UNTIL)) == []
        assert cc.status == "error"
    assert transport.pages() == ["https://index.commoncrawl.org/collinfo.json"]


def test_wayback_failed_query_marks_error_and_keeps_the_rest(tmp_path: Path) -> None:
    def handler(url: str) -> Response:
        if query(url)["from"] == ["2023"]:
            return Response(400, "Bad request")
        return Response(200, cdx_json([("https://a.test/opinion/p", "20240101000000")]))

    src = source(crawl={"archive_prefixes": ["/opinion/"]})
    transport = Router(handler)
    wayback = WaybackDiscovery()
    found = list(wayback.discover(src, src.crawl, fetcher(tmp_path, transport), SINCE, UNTIL))
    assert [d.url for d in found] == ["https://a.test/opinion/p"]
    assert (wayback.status, wayback.failed) == ("error", 1)
    # The 400 is a definite answer: cached, not asked again on a rerun.
    calls = len(transport.pages())
    list(WaybackDiscovery().discover(src, src.crawl, fetcher(tmp_path, transport), SINCE, UNTIL))
    assert len(transport.pages()) == calls


def test_archive_robots_unreadable_is_transient(tmp_path: Path) -> None:
    robots = {"https://web.archive.org/robots.txt": Response(429, "Too many requests")}
    transport = Router(lambda url: Response(200, cdx_json([])), robots)
    src = source(crawl={"archive_prefixes": ["/opinion/"]})
    wayback = WaybackDiscovery()
    assert list(wayback.discover(src, src.crawl, fetcher(tmp_path, transport), SINCE, UNTIL)) == []
    assert wayback.status == "transient"  # not "robots": a later run tries again
    assert transport.pages() == []  # nothing asked while the rules are unknown


# -- politeness: back-off -------------------------------------------------------------------


def test_archive_429_backs_off_and_marks_transient(tmp_path: Path) -> None:
    clock = FakeClock()
    transport = Router(lambda url: Response(429, "Too many requests"))  # plain: no challenge
    src = source(crawl={"archive_prefixes": ["/opinion/"]})
    wayback = WaybackDiscovery()
    f = fetcher(tmp_path, transport, clock)
    assert list(wayback.discover(src, src.crawl, f, SINCE, UNTIL)) == []

    assert wayback.status == "transient"
    assert [s for s in clock.sleeps if s >= 30] == [30, 60, 120, 240, 480, 600]
    assert len(transport.pages()) == 7  # the first try and six after waiting, then stop
    # Stopped for this run: the next source asks nothing.
    other = source("gb-b", host="b.test", crawl={"archive_prefixes": ["/opinion/"]})
    assert list(wayback.discover(other, other.crawl, f, SINCE, UNTIL)) == []
    assert wayback.status == "transient"
    assert len(transport.pages()) == 7

    # In depth, the source's wayback attempt is reported as transient.
    def factory(gate: HostGate) -> PoliteFetcher:
        return fetcher(tmp_path, transport, FakeClock(), gate)

    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        report = run_depth(
            [src], adapters_for([src]), SINCE, UNTIL, index=index, fetcher_factory=factory,
            methods=[WB],
        )  # fmt: skip
    assert report.sources[0].archives == {"wayback": "transient"}


def test_archive_503_then_ok_recovers(tmp_path: Path) -> None:
    clock = FakeClock()
    answers = iter([Response(503, "Service unavailable")])

    def handler(url: str) -> Response:
        return next(answers, None) or Response(200, cdx_json([("https://a.test/opinion/p", "20230101000000")]))  # fmt: skip

    src = source(crawl={"archive_prefixes": ["/opinion/"]})
    wayback = WaybackDiscovery()
    found = list(wayback.discover(src, src.crawl, fetcher(tmp_path, Router(handler), clock), SINCE, UNTIL))  # fmt: skip
    assert [d.url for d in found] == ["https://a.test/opinion/p"]
    assert [s for s in clock.sleeps if s >= 30] == [30]
    assert wayback.status == "ok"


def test_archive_worker_failure_resolves_its_sources(tmp_path: Path, monkeypatch) -> None:
    from semval.sampling import depth

    def broken(method, opts):
        raise RuntimeError("cannot build the discovery")

    monkeypatch.setattr(depth, "_archive_discovery", broken)
    src = source(crawl={"archive_prefixes": ["/opinion/"]})
    transport = Router(lambda url: Response(404, ""))

    def factory(gate: HostGate) -> PoliteFetcher:
        return fetcher(tmp_path, transport, gate=gate)

    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        report = run_depth(
            [src], adapters_for([src]), SINCE, UNTIL, index=index, fetcher_factory=factory,
            methods=[WB, CC],
        )  # fmt: skip
    assert report.sources[0].archives == {"wayback": "error", "commoncrawl": "error"}


def test_cc_crawls_per_year_checked_before_any_worker(tmp_path: Path) -> None:
    from semval.cli import build_parser

    src = source(crawl={"archive_prefixes": ["/opinion/"]})
    made: list[PoliteFetcher] = []

    def factory(gate: HostGate) -> PoliteFetcher:
        made.append(fetcher(tmp_path, Router(lambda url: Response(404, "")), gate=gate))
        return made[-1]

    with UrlIndex(tmp_path / "urls.sqlite") as index, pytest.raises(ValueError):
        run_depth([src], {}, SINCE, UNTIL, index=index, fetcher_factory=factory,
                  methods=[CC], cc_crawls_per_year=0)  # fmt: skip
    assert made == []
    with pytest.raises(SystemExit):
        build_parser().parse_args(["depth", "--cc-crawls-per-year", "0"])


# -- the archived-copy fallback ------------------------------------------------------------


def snapshot(ts: str, url: str) -> str:
    return f"https://web.archive.org/web/{ts}id_/{url}"


def archive_site(live: dict[str, Response], snapshots: dict[str, Response]):
    """A handler: live pages, and a Wayback with one capture for each URL in ``snapshots``."""

    def handler(url: str) -> Response:
        if is_wayback_cdx(url):
            q = query(url)
            assert q["limit"] == ["1"] and q["filter"] == ["statuscode:200"]
            original = q["url"][0]
            rows = [["timestamp", "original"]]
            if original in snapshots:
                rows.append(["20200101000000", original])
            return Response(200, json.dumps(rows))
        if url.startswith("https://web.archive.org/web/"):
            original = url.split("id_/", 1)[1]
            return snapshots.get(original, Response(404, ""))
        return live.get(url, Response(404, ""))

    return handler


def test_archived_copy_used_only_when_live_gone(tmp_path: Path) -> None:
    ok, gone, flaky = (f"https://a.test/opinion/{n}" for n in ("ok", "gone", "flaky"))
    lost = "https://a.test/opinion/lost"  # gone, and never captured
    closed = "https://c.test/opinion/gone"  # gone, but its source is not open
    refused = "https://a.test/opinion/refused"  # 403: a refusal, never worked around
    live = {ok: Response(200, FREE), flaky: Response(503, ""), refused: Response(403, "")}
    snaps = {gone: Response(200, FREE), closed: Response(200, FREE), ok: Response(200, FREE),
             flaky: Response(200, FREE), refused: Response(200, FREE)}  # fmt: skip
    open_src = source(crawl={"archive_prefixes": ["/opinion/"]})
    closed_src = source("gr-c", host="c.test", country="GR", restriction_scope="tdm_all")
    transport = Router(archive_site(live, snaps))

    def run() -> tuple[UrlIndex, dict]:
        index = UrlIndex(tmp_path / "index" / "urls.sqlite")
        indexed = IndexedFetcher(fetcher(tmp_path, transport), index,
                                 archive_sources=[open_src, closed_src])  # fmt: skip
        results = {}
        for url, sid in ((ok, "gb-a"), (flaky, "gb-a"), (gone, "gb-a"), (lost, "gb-a"),
                         (closed, "gr-c"), (refused, "gb-a")):  # fmt: skip
            index.add(url, sid, DiscoveryMethod.LISTING)
            results[url] = indexed.get_or_archived(url)
        return index, results

    index, results = run()
    assert results[ok].outcome is FetchOutcome.OK
    assert results[flaky].outcome is FetchOutcome.HTTP_ERROR
    assert results[closed].outcome is FetchOutcome.HTTP_ERROR
    assert results[gone].outcome is FetchOutcome.OK and results[gone].html == FREE
    archive_calls = transport.on("web.archive.org")
    looked_up = {query(u)["url"][0] for u in archive_calls if is_wayback_cdx(u)}
    assert looked_up == {gone, lost}  # only for gone pages of open sources
    assert snapshot("20200101000000", gone) in archive_calls

    row = index.row(canonical_url(gone))
    assert (row.status, row.archived, row.url) == (FetchStatus.OK, True, gone)
    assert index.row(canonical_url(snapshot("20200101000000", gone))) is None
    assert index.row(canonical_url(ok)).archived is False
    assert index.row(canonical_url(flaky)).status is FetchStatus.TRANSIENT
    assert index.row(canonical_url(closed)).status is FetchStatus.GONE
    assert index.row(canonical_url(refused)).status is FetchStatus.GONE
    lost_row = index.row(canonical_url(lost))
    assert (lost_row.status, lost_row.archived) == (FetchStatus.GONE, True)  # archive tried
    index.close()

    # A rerun requests nothing for these (the flaky one is retried live: transient), and the
    # archived page is served from the cache.
    calls = Counter(transport.pages())
    index, results = run()
    new = Counter(transport.pages()) - calls
    assert set(new) == {flaky}
    assert results[gone].html == FREE
    index.close()


def test_busy_archive_keeps_live_gone_and_retries_only_the_archive(tmp_path: Path) -> None:
    gone = "https://a.test/opinion/gone"
    busy = {"on": True}
    healthy = archive_site({}, {gone: Response(200, FREE)})

    def handler(url: str) -> Response:
        if busy["on"] and urlsplit(url).netloc == "web.archive.org":
            return Response(503, "Service unavailable")
        return healthy(url)

    transport = Router(handler)
    open_src = source(crawl={"archive_prefixes": ["/opinion/"]})

    def run() -> tuple[FetchStatus, bool, int | None]:
        with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
            index.add(gone, "gb-a", DiscoveryMethod.LISTING)
            indexed = IndexedFetcher(fetcher(tmp_path, transport), index,
                                     archive_sources=[open_src])  # fmt: skip
            indexed.get_or_archived(gone)
            row = index.row(canonical_url(gone))
            return row.status, row.archived, row.archive_tries

    assert run() == (FetchStatus.GONE, False, 1)  # the live answer kept; one archive try
    assert transport.pages().count(gone) == 1
    lookups = len([u for u in transport.pages() if is_wayback_cdx(u)])
    assert run() == (FetchStatus.GONE, False, 2)  # still busy: the archive asked again
    assert transport.pages().count(gone) == 1  # never the live site again
    assert len([u for u in transport.pages() if is_wayback_cdx(u)]) == 2 * lookups
    busy["on"] = False
    assert run() == (FetchStatus.OK, True, 2)
    assert transport.pages().count(gone) == 1

    # The tries are capped at 3, as for transient failures.
    other = "https://a.test/opinion/other"
    busy["on"] = True
    for expected in (1, 2, 3):
        with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
            index.add(other, "gb-a", DiscoveryMethod.LISTING)
            IndexedFetcher(fetcher(tmp_path, transport), index,
                           archive_sources=[open_src]).get_or_archived(other)  # fmt: skip
            assert index.row(canonical_url(other)).archive_tries == expected
    calls = len(transport.pages())
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        IndexedFetcher(fetcher(tmp_path, transport), index,
                       archive_sources=[open_src]).get_or_archived(other)  # fmt: skip
    assert len(transport.pages()) == calls


def test_archived_copy_paywall_stub_skipped(tmp_path: Path) -> None:
    paid, challenged = "https://a.test/opinion/paid", "https://a.test/opinion/challenged"
    snaps = {paid: Response(200, PAID)}
    open_src = source(crawl={"archive_prefixes": ["/opinion/"]})
    transport = Router(archive_site({}, snaps))
    index = UrlIndex(tmp_path / "index" / "urls.sqlite")
    indexed = IndexedFetcher(fetcher(tmp_path, transport), index, archive_sources=[open_src])
    index.add(paid, "gb-a", DiscoveryMethod.LISTING)
    result = indexed.get_or_archived(paid)
    assert result is not None and result.outcome is FetchOutcome.NOT_FREE
    assert result.html is None
    row = index.row(canonical_url(paid))
    assert (row.status, row.archived) == (FetchStatus.NOT_FREE, True)
    calls = len(transport.pages())
    assert indexed.get_or_archived(paid) is None  # recorded: never asked again
    assert len(transport.pages()) == calls

    # A snapshot that is a bot challenge is skipped and recorded too.
    challenge = "<html><title>Just a moment...</title><div id='cf-chl-widget'></div></html>"
    snaps[challenged] = Response(403, challenge)
    index.add(challenged, "gb-a", DiscoveryMethod.LISTING)
    result = indexed.get_or_archived(challenged)
    assert result is not None and result.outcome is FetchOutcome.CHALLENGE
    row = index.row(canonical_url(challenged))
    assert (row.status, row.archived) == (FetchStatus.CHALLENGE, True)
    index.close()


# -- the index ------------------------------------------------------------------------------


def test_index_migrates_old_database_in_place(tmp_path: Path) -> None:
    path = tmp_path / "urls.sqlite"
    db = sqlite3.connect(path)
    db.executescript(
        "CREATE TABLE urls (canonical TEXT PRIMARY KEY, url TEXT NOT NULL, source_id TEXT NOT"
        " NULL, status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, date TEXT, page_date"
        " TEXT, genre TEXT, doc_id TEXT, text_sha256 TEXT, alias_of TEXT, first_seen TEXT NOT"
        " NULL, updated TEXT NOT NULL);"
        "CREATE TABLE methods (canonical TEXT NOT NULL, method TEXT NOT NULL,"
        " PRIMARY KEY (canonical, method));"
        "INSERT INTO urls VALUES ('https://a.test/x', 'https://a.test/x', 's', 'ok', 0,"
        " '2023-01-01', NULL, NULL, NULL, NULL, NULL, 'now', 'now');"
    )
    db.commit()
    db.close()
    with UrlIndex(path) as index:
        row = index.row("https://a.test/x")
        assert (row.status, row.archived, row.date, row.date_kind) == (
            FetchStatus.OK, False, date(2023, 1, 1), None,
        )  # fmt: skip
        # A legacy date (no kind) ranks with sitemap: a capture date does not replace it.
        index.add("https://a.test/x", "s", WB, date(2022, 6, 1), "first_capture")
        assert index.row("https://a.test/x").date == date(2023, 1, 1)
    with UrlIndex(path) as index:  # reopening an already migrated file
        assert index.row("https://a.test/x").methods == {WB}
        assert index.row("https://a.test/x").archive_tries is None


def test_index_migration_tolerates_a_concurrent_migration(tmp_path: Path) -> None:
    path = tmp_path / "urls.sqlite"
    with UrlIndex(path) as index:
        real = index._columns
        calls = {"n": 0}

        def stale() -> set[str]:  # another process added the column after our first look
            calls["n"] += 1
            return real() - {"archived"} if calls["n"] == 2 else real()

        index._columns = stale
        index._migrate()  # the duplicate-column error is caught, re-checked, and passed
        assert "archived" in real()


def test_index_keeps_the_best_date_kind(tmp_path: Path) -> None:
    with UrlIndex(tmp_path / "urls.sqlite") as index:
        c = index.add("https://a.test/a", "s", CC, date(2024, 3, 1), "first_capture")
        index.add("https://a.test/a", "s", WB, date(2024, 2, 1), "first_capture")  # earlier
        assert (index.row(c).date, index.row(c).date_kind) == (date(2024, 2, 1), "first_capture")
        index.add("https://a.test/a", "s", WB, date(2024, 2, 5), "first_capture")  # later: kept
        index.add("https://a.test/a", "s", SM, date(2024, 1, 7), "sitemap")  # better kind
        assert (index.row(c).date, index.row(c).date_kind) == (date(2024, 1, 7), "sitemap")
        index.add("https://a.test/a", "s", SM, date(2024, 1, 9), "url_path")
        index.add("https://a.test/a", "s", WB, date(2023, 1, 1), "first_capture")  # worse kind
        assert (index.row(c).date, index.row(c).date_kind) == (date(2024, 1, 9), "url_path")


# -- depth --------------------------------------------------------------------------------


def test_methods_merge_with_sitemap_in_index(tmp_path: Path) -> None:
    a = "https://a.test/opinion/2023/04/04/a"
    b, c, d = (f"https://a.test/opinion/{n}" for n in "bcd")
    sitemap = (
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        f"<url><loc>{a}</loc></url><url><loc>{b}</loc></url></urlset>"
    )
    wayback = {
        "2023": cdx_json([(a, "20230405000000"), (b, "20230601000000")]),
        "2024": cdx_json([(c, "20240215000000")]),
    }

    def handler(url: str) -> Response:
        parts = urlsplit(url)
        if url == "https://a.test/s.xml":
            return Response(200, sitemap)
        if is_wayback_cdx(url):
            return Response(200, wayback[query(url)["from"][0]])
        if parts.path == "/collinfo.json":
            return Response(200, collinfo("CC-MAIN-2024-05"))
        if parts.path == "/CC-MAIN-2024-05-index":
            return Response(200, cc_lines(cc_record(c, "20240110000000"),
                                          cc_record(d, "20240120000000")))  # fmt: skip
        return Response(404, "")

    crawl = {"sitemaps": ["https://a.test/s.xml"], "archive_prefixes": ["/opinion/"], **OPINION_RULES}  # fmt: skip
    src = source(crawl=crawl)
    plain = source("gb-n", host="n.test", crawl={"sitemaps": ["https://n.test/s.xml"]})
    transport = Router(handler)

    def measure(methods: list[DiscoveryMethod]):
        def factory(gate: HostGate) -> PoliteFetcher:
            return fetcher(tmp_path, transport, gate=gate)

        with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
            return run_depth(
                [src, plain], adapters_for([src, plain]), SINCE, UNTIL, index=index,
                fetcher_factory=factory, methods=methods, date_children=False,
            )  # fmt: skip

    first = measure([SM])
    assert bare(first.sources[0].undated) == Bucket(urls=1, opinion=1)  # b: no date of its own
    report = measure([SM, WB, CC])
    assert transport.pages().count("https://a.test/s.xml") == 1  # sitemap work is cached

    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        rows = {u: index.row(canonical_url(u)) for u in (a, b, c, d)}
        assert {u: r.methods for u, r in rows.items()} == {
            a: {SM, WB}, b: {SM, WB}, c: {WB, CC}, d: {CC},
        }  # fmt: skip
        assert (rows[a].date, rows[a].date_kind) == (date(2023, 4, 4), "url_path")
        assert (rows[b].date, rows[b].date_kind) == (date(2023, 6, 1), "first_capture")
        assert (rows[c].date, rows[c].date_kind) == (date(2024, 1, 10), "first_capture")
        assert index.methods_by_source_year("gb-a") == {
            2023: Counter({frozenset({SM, WB}): 2}),
            2024: Counter({frozenset({WB, CC}): 1, frozenset({CC}): 1}),
        }

    measured, other = report.sources
    assert measured.status == "ok"
    assert bare(measured.years) == {
        2023: Bucket(urls=2, urls_estimate=True, opinion=2, opinion_estimate=True,
                     capture_dated=1),
        2024: Bucket(urls=2, urls_estimate=True, opinion=2, opinion_estimate=True,
                     capture_dated=2),
    }  # fmt: skip
    assert measured.undated == Bucket()  # b moved to the year of its first capture
    assert measured.archives == {"wayback": "ok", "commoncrawl": "ok"}
    assert measured.archive_urls == {"wayback": 3, "commoncrawl": 2}
    assert other.archives == {"wayback": "n/a", "commoncrawl": "n/a"}
    md = render_depth_md(report)
    assert "`first_capture`" in md and "~2 first capture" in md

    again = measure([SM, WB, CC])  # nothing is requested twice, and the counts are stable
    assert again.sources == report.sources
    asked = Counter(u for u in transport.pages() if urlsplit(u).netloc != "n.test")
    assert set(asked.values()) == {1}


# -- config --------------------------------------------------------------------------------


def test_archive_prefixes_must_be_literal_paths() -> None:
    assert CrawlConfig(archive_prefixes=["/commentisfree/"]).archive_prefixes == ["/commentisfree/"]  # fmt: skip
    for bad in ("opinion/", "/opinion/*", "/op?inion/", "https://a.test/opinion/"):
        with pytest.raises(ValueError):
            CrawlConfig(archive_prefixes=[bad])


def test_path_date_with_month_name() -> None:
    regex = r"/(?P<year>(?:19|20)\d\d)/(?P<month>[a-z]{3})/(?P<day>\d\d)/"

    assert _path_date("/commentisfree/2019/jan/05/x", re.compile(regex)) == date(2019, 1, 5)
    assert _path_date("/commentisfree/2019/foo/05/x", re.compile(regex)) is None


def test_cli_methods_accept_spaces_and_commas() -> None:
    from semval.cli import build_parser

    args = build_parser().parse_args(["depth", "--methods", "sitemap,wayback", "commoncrawl"])
    assert [m for ms in args.methods for m in ms] == ["sitemap", "wayback", "commoncrawl"]
    assert args.cc_crawls_per_year == 2
    with pytest.raises(SystemExit):
        build_parser().parse_args(["depth", "--methods", "sitemap,forum"])


def test_budget_stop_before_the_archive_keeps_the_attempt_due(tmp_path: Path) -> None:
    gone = "https://a.test/opinion/gone"
    transport = Router(archive_site({}, {gone: Response(200, FREE)}))
    open_src = source(crawl={"archive_prefixes": ["/opinion/"]})
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        index.add(gone, "gb-a", DiscoveryMethod.LISTING)
        budgeted = fetcher(tmp_path, transport)
        budgeted.max_requests = 2  # live robots.txt and the page (404); the archive is over
        indexed = IndexedFetcher(budgeted, index, archive_sources=[open_src])
        with pytest.raises(RequestBudgetExceeded):
            indexed.get_or_archived(gone)
        row = index.row(canonical_url(gone))
        assert (row.status, row.archived, row.archive_tries) == (FetchStatus.GONE, False, 0)

    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:  # a later run
        indexed = IndexedFetcher(fetcher(tmp_path, transport), index, archive_sources=[open_src])
        assert indexed.get_or_archived(gone).html == FREE
        row = index.row(canonical_url(gone))
        assert (row.status, row.archived) == (FetchStatus.OK, True)
    assert transport.pages().count(gone) == 1  # the live site was asked once


def test_an_unreadable_negative_entry_never_reasks_a_recorded_url(tmp_path: Path) -> None:
    """A ``.neg`` file cut short is a cache miss, but fetch once still holds: a URL the index
    records as gone with no capture is never asked of the archive again."""
    gone = "https://a.test/opinion/gone"

    def handler(url: str) -> Response:  # live: gone; archive: "no captures" (a 404)
        return Response(404, "")

    transport = Router(handler)
    src = source(crawl={"archive_prefixes": ["/opinion/"]})

    def run() -> None:
        with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
            index.add(gone, src.id, SM)
            IndexedFetcher(fetcher(tmp_path, transport), index,
                           archive_sources=[src]).get_or_archived(gone)  # fmt: skip

    run()
    asked = transport.pages()
    assert asked == [gone, wayback_lookup_url(gone)]
    (neg,) = (tmp_path / "http").glob("*.neg")
    neg.write_text('{"url": "', encoding="utf-8")  # cut short by a hard kill
    run()
    assert transport.pages() == asked  # nothing asked again, live or archive
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        row = index.row(canonical_url(gone))
        assert (row.status, row.archived) == (FetchStatus.GONE, True)
