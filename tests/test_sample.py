"""collect_sample with a fake adapter and a fake transport (no network)."""

import hashlib
import json
from collections import Counter
from collections.abc import Iterable
from datetime import date
from pathlib import Path

import pytest
import yaml

from conftest import make_source
from semval.datasets.touche23_samples import NO_COUNTRY
from semval.sampling.adapters.base import Genre, ParsedArticle
from semval.sampling.article import NOT_SAMPLED
from semval.sampling.fetch import FetchOutcome, PoliteFetcher, Response
from semval.sampling.index import FetchStatus, UrlIndex
from semval.sampling.sample import collect_sample, doc_id_for, doc_meta_path, doc_text_path
from semval.units import Document

SINCE, UNTIL = date(2024, 1, 1), date(2026, 11, 19)
BODY = "This synthetic sentence must never reach the committed sample. " * 20


class FakeAdapter:
    """Lists /a1../aN on a host; /old is out of range, /news is the wrong genre."""

    def __init__(self, source_id: str, host: str, n: int) -> None:
        self.source_id = source_id
        self.host = host
        self.n = n

    def list_candidates(self, fetcher: PoliteFetcher, since: date, until: date) -> Iterable[str]:
        yield f"https://{self.host}/old"
        yield f"https://{self.host}/news"
        yield f"https://{self.host}/paid"
        for i in range(self.n):
            yield f"https://{self.host}/a{i}"

    def parse(self, url: str, html: str) -> ParsedArticle:
        path = url.rsplit("/", 1)[1]
        day = date(2020, 1, 1) if path == "old" else date(2025, 3, 4)
        genre = NOT_SAMPLED if path == "news" else Genre.OPINION
        # Distinct articles have distinct texts (the URL index drops repeated texts).
        text = f"{BODY}{self.host}/{path}"
        return ParsedArticle(title=f"Title {path}", date=day, genre=genre, text=text)


def transport_for(hosts: list[str], calls: list[str] | None = None):
    def transport(url: str, headers: dict[str, str]) -> Response:
        if calls is not None:
            calls.append(url)
        if url.endswith("/robots.txt"):
            return Response(200, "User-agent: *\nDisallow:\n")
        if url.endswith("/paid"):
            return Response(200, '<script type="application/ld+json">'
                                 '{"isAccessibleForFree": false}</script>')  # fmt: skip
        return Response(200, "<html>synthetic</html>")

    return transport


class NoClock:
    def now(self) -> float:
        return 0.0

    def sleep(self, seconds: float) -> None:
        pass


def setup(tmp_path: Path, sources: list[dict], calls: list[str] | None = None) -> dict:
    registry = tmp_path / "sources.yaml"
    registry.write_text(yaml.safe_dump(sources), encoding="utf-8")
    fetcher = PoliteFetcher(
        "test-agent/0",
        cache_dir=tmp_path / "http",
        transport=transport_for([], calls),
        clock=NoClock(),
    )
    return {
        "registry_path": registry,
        "fetcher": fetcher,
        "index": UrlIndex(tmp_path / "index" / "urls.sqlite"),
        "raw_dir": tmp_path / "raw" / "docs",
        "samples_dir": tmp_path / "samples",
    }


def test_collect_rejects_closed_source(tmp_path: Path) -> None:
    sources = [
        make_source(id="fr-closed", country="FR", restriction_scope="tdm_all"),
        make_source(id="gr-paywall", country="GR", access="paywall"),
    ]
    kw = setup(tmp_path, sources)
    adapters = {s["id"]: FakeAdapter(s["id"], "a.test", 3) for s in sources}
    for sid in ["fr-closed", "gr-paywall"]:
        with pytest.raises(ValueError, match=sid):
            collect_sample([sid], 2, SINCE, UNTIL, name="t", adapters=adapters, **kw)
    assert not (tmp_path / "samples").exists()


def test_collect_rejects_source_without_adapter(tmp_path: Path) -> None:
    kw = setup(tmp_path, [make_source(id="gr-a")])
    with pytest.raises(ValueError, match="gr-a"):
        collect_sample(["gr-a"], 2, SINCE, UNTIL, name="t", adapters={}, **kw)


def test_sample_yaml_has_no_text(tmp_path: Path) -> None:
    sources = [
        make_source(id="gr-a", country="GR", languages=["el"]),
        make_source(
            id="gb-a",
            country="GB",
            languages=["en"],
            restriction_scope="tdm_all",
            access_method="scrape",
        ),
    ]
    kw = setup(tmp_path, sources)
    adapters = {
        "gr-a": FakeAdapter("gr-a", "gr.test", 5),
        "gb-a": FakeAdapter("gb-a", "gb.test", 5),
    }
    manifest = collect_sample(["gr-a", "gb-a"], 3, SINCE, UNTIL, name="t", adapters=adapters, **kw)

    out = tmp_path / "samples" / "t.yaml"
    raw = out.read_text(encoding="utf-8")
    assert "synthetic sentence" not in raw
    data = yaml.safe_load(raw)
    docs = [Document(**d) for d in data["documents"]]
    assert len(docs) == 6
    assert {d.country for d in docs} == {"GR", "GB"}
    assert all(set(d) <= set(Document.model_fields) for d in data["documents"])
    for doc in docs:
        assert doc.id == doc_id_for(doc.source_id, doc.url)
        assert doc.genre == "opinion"
        assert doc.date == date(2025, 3, 4)
        text = doc_text_path(kw["raw_dir"], doc.id).read_text(encoding="utf-8")
        assert text.startswith(BODY)
        assert doc.text_sha256 == hashlib.sha256(text.encode("utf-8")).hexdigest()
    assert [d.language for d in docs if d.country == "GR"] == ["el"] * 3

    # Titles are not committed (spec 5.5): only a hash; the title stays in the raw cache.
    assert "Title a" not in raw
    assert all("title" not in d for d in data["documents"])
    for doc in docs:
        meta = json.loads(doc_meta_path(kw["raw_dir"], doc.id).read_text(encoding="utf-8"))
        assert meta["title"].startswith("Title a")
        assert doc.title_sha256 == hashlib.sha256(meta["title"].encode("utf-8")).hexdigest()

    stats = manifest.stats["gr-a"]
    assert stats[FetchOutcome.NOT_FREE] == 1
    assert stats["out_of_range"] == 1
    assert stats["wrong_genre"] == 1
    assert stats["kept"] == 3


def test_shortfall_moves_to_next_source(tmp_path: Path) -> None:
    sources = [make_source(id="gr-a"), make_source(id="gr-b")]
    kw = setup(tmp_path, sources)
    adapters = {
        "gr-a": FakeAdapter("gr-a", "a.test", 1),
        "gr-b": FakeAdapter("gr-b", "b.test", 10),
    }
    manifest = collect_sample(["gr-a", "gr-b"], 6, SINCE, UNTIL, name="t", adapters=adapters, **kw)
    counts = {sid: sum(d.source_id == sid for d in manifest.documents) for sid in adapters}
    assert counts == {"gr-a": 1, "gr-b": 5}


def test_doc_id_and_path() -> None:
    url = "https://a.test/x"
    doc_id = doc_id_for("gr-a", url)
    assert doc_id == "gr-a:" + hashlib.sha1(url.encode()).hexdigest()[:12]
    # The file name avoids ":" (not allowed in Windows file names).
    assert ":" not in doc_text_path(Path("raw"), doc_id).name


def test_cli_sample_selects_sources_by_country(tmp_path: Path, monkeypatch) -> None:
    import semval.sampling.sample as sample_mod
    from semval.cli import main

    calls: dict = {}

    def fake_collect(source_ids, per_country, since, until, **kw):
        calls.update(source_ids=list(source_ids), per_country=per_country, since=since,
                     until=until, name=kw["name"], budget=kw["fetcher"].max_requests)  # fmt: skip
        return sample_mod.SampleManifest(
            name=kw["name"], since=since, until=until, per_country=per_country, requests=0,
            stats={}, documents=[],
        )  # fmt: skip

    monkeypatch.setattr(sample_mod, "collect_sample", fake_collect)
    argv = ["sample", "--countries", "GR", "--per-country", "4", "--since", "2024-01-01",
            "--until", "2024-12-31", "--name", "t", "--max-requests", "9"]  # fmt: skip
    assert main(argv) == 0
    # The four hand-written GR adapters first, in order; then every other GR registry row
    # with a generic crawl config that is usable and open, in registry order. (The
    # hand-written sources' own crawl: blocks are for depth discovery; they stay hand-written.)
    from semval.cli import DEFAULT_SOURCES
    from semval.sampling.adapters import ADAPTERS
    from semval.sources import USABLE_ACCESS, is_open, load_sources

    hand_written = [
        "gr-tovima-website", "gr-tanea-website", "gr-efsyn-website", "gr-rizospastis-website"
    ]  # fmt: skip
    generic = [
        s.id
        for s in load_sources(DEFAULT_SOURCES)
        if s.country == "GR"
        and s.crawl is not None
        and s.id not in ADAPTERS
        and s.access in USABLE_ACCESS
        and is_open(s)
    ]
    assert calls["source_ids"][:4] == hand_written
    assert calls["source_ids"][4:] == generic
    assert (calls["per_country"], calls["name"], calls["budget"]) == (4, "t", 9)
    assert (calls["since"], calls["until"]) == (date(2024, 1, 1), date(2024, 12, 31))


def test_gives_up_after_attempt_cap(tmp_path: Path) -> None:
    class AllPaid(FakeAdapter):
        def list_candidates(self, fetcher, since, until):
            i = 0
            while True:  # an endless listing must not mean endless requests
                i += 1
                yield f"https://{self.host}/{i}/paid"

    kw = setup(tmp_path, [make_source(id="gr-a")])
    manifest = collect_sample(
        ["gr-a"], 2, SINCE, UNTIL, name="t", adapters={"gr-a": AllPaid("gr-a", "a.test", 0)}, **kw
    )
    assert manifest.documents == []
    assert manifest.stats["gr-a"] == {"not_free": 6}


def test_sample_collection_uses_index(tmp_path: Path) -> None:
    """Two runs over the same site request each article once; the second still keeps its docs."""
    sources = [make_source(id="gr-a")]
    adapters = {"gr-a": FakeAdapter("gr-a", "a.test", 5)}
    calls: list[str] = []
    first = collect_sample(["gr-a"], 3, SINCE, UNTIL, name="t", adapters=adapters,
                           **setup(tmp_path, sources, calls))  # fmt: skip
    second = collect_sample(["gr-a"], 3, SINCE, UNTIL, name="t", adapters=adapters,
                            **setup(tmp_path, sources, calls))  # fmt: skip
    articles = Counter(u for u in calls if not u.endswith("/robots.txt"))
    assert articles and set(articles.values()) == {1}
    assert [d.id for d in second.documents] == [d.id for d in first.documents]
    assert len(first.documents) == 3
    index = UrlIndex(tmp_path / "index" / "urls.sqlite")
    assert index.row("https://a.test/paid").status is FetchStatus.NOT_FREE
    assert index.row("https://a.test/news").status is FetchStatus.WRONG_GENRE
    kept = index.row("https://a.test/a0")
    assert (kept.status, kept.doc_id) == (FetchStatus.OK, first.documents[0].id)
    assert kept.text_sha256 == first.documents[0].text_sha256


def test_duplicate_text_skipped(tmp_path: Path) -> None:
    class SameText(FakeAdapter):
        def parse(self, url: str, html: str) -> ParsedArticle:
            return ParsedArticle(title="T", date=date(2025, 3, 4), genre=Genre.OPINION, text=BODY)

    kw = setup(tmp_path, [make_source(id="gr-a")])
    adapters = {"gr-a": SameText("gr-a", "a.test", 3)}
    manifest = collect_sample(["gr-a"], 3, SINCE, UNTIL, name="t", adapters=adapters, **kw)
    assert len(manifest.documents) == 1  # /old is kept; /news and a0..a2 repeat its text
    assert manifest.stats["gr-a"]["duplicate_text"] == 4
    assert kw["index"].row("https://a.test/a2").status is FetchStatus.DUPLICATE_TEXT


def test_committed_samples_have_no_titles() -> None:
    """Committed sample files hold references without titles. Documents of samples collected
    by ``semval sample`` (per_country > 0) carry a title hash; samples drawn from the pool may
    hold pages that had no title, so only the no-title rule applies to them."""
    samples = Path(__file__).resolve().parents[1] / "data" / "samples"
    files = sorted(samples.glob("*.yaml"))
    assert files
    for path in files:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        for d in data["documents"]:
            assert "title" not in d, (path.name, d["id"])
            if data.get("per_country") and d["country"] != NO_COUNTRY:  # collected news docs
                assert Document(**d).title_sha256, (path.name, d["id"])


def test_collect_applies_crawl_min_delay(tmp_path: Path) -> None:
    sleeps: list[float] = []

    class RecordingClock(NoClock):
        def sleep(self, seconds: float) -> None:
            sleeps.append(seconds)

    crawl = {"min_delay_s": 30}
    kw = setup(tmp_path, [make_source(id="gr-a", url="https://a.test/", crawl=crawl)])
    kw["fetcher"].clock = RecordingClock()
    adapters = {"gr-a": FakeAdapter("gr-a", "a.test", 2)}
    collect_sample(["gr-a"], 1, SINCE, UNTIL, name="t", adapters=adapters, **kw)
    assert sleeps
    assert min(sleeps) >= 30  # every wait on a.test uses the raised delay, not the 5 s default
