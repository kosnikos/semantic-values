"""Archive-only sources and old URL shapes: discovery by the archive alone, pages from their
Wayback captures, query-string URLs, genre from the page. Fake transports, synthetic pages."""

import math
from datetime import date
from pathlib import Path

import pytest

from semval.sampling.archive import unusable_capture
from semval.sampling.article import NOT_SAMPLED, Genre, ParsedArticle
from semval.sampling.crawl_config import CrawlConfig
from semval.sampling.depth import UrlRules, run_depth
from semval.sampling.discovery import DiscoveredUrl
from semval.sampling.discovery.wayback import WaybackDiscovery
from semval.sampling.fetch import FetchOutcome, HostGate, PoliteFetcher, Response
from semval.sampling.index import DiscoveryMethod, FetchStatus, IndexedFetcher, UrlIndex
from semval.sampling.pool_plan import is_candidate
from semval.sampling.urls import canonical_url
from test_archive_discovery import (
    FakeClock,
    Router,
    archive_site,
    cdx_json,
    fetcher,
    is_wayback_cdx,
    query,
    snapshot,
    source,
)

WB = DiscoveryMethod.WAYBACK
SINCE, UNTIL = date(2007, 1, 1), date(2008, 12, 31)
ARTICLE = "<html><head><title>Ένα άρθρο</title></head><body><p>{}</p></body></html>"
GONE_CONFIG = {
    "archive_only": True,
    "match_query": True,
    "opaque_urls": True,
    "archive_prefixes": ["old.gone.test/online/", "/?i=article&id="],
    "include": [r"^/online/c=\d+,(?:dt=\d\d\.\d\d\.\d{4},)?id=\d+", r"^/\?i=article&id=\d+$"],
    "url_date_regex": r"dt=(?P<day>\d\d)\.(?P<month>\d\d)\.(?P<year>\d{4})",
}


def gone_source():
    return source("gr-gone", host="www.gone.test", country="GR", crawl=GONE_CONFIG)


# -- config ---------------------------------------------------------------------------------


def test_archive_prefixes_may_name_a_host_and_a_query() -> None:
    config = CrawlConfig(**GONE_CONFIG)
    assert config.archive_patterns("www.gone.test") == [
        ("old.gone.test/online/", "/online/"),
        ("www.gone.test/?i=article&id=", "/?i=article&id="),
    ]
    assert config.rule_target("http://www.gone.test/?i=article&id=7") == "/?i=article&id=7"
    assert CrawlConfig().rule_target("https://a.test/x?page=2") == "/x"
    with pytest.raises(ValueError, match="match_query"):
        CrawlConfig(archive_prefixes=["/?i=article"])
    with pytest.raises(ValueError, match="archive_only"):
        CrawlConfig(archive_only=True)
    for bad in ("https://a.test/x/", "a.test", "a.test/x*"):
        with pytest.raises(ValueError):
            CrawlConfig(archive_prefixes=[bad], match_query=True)


def test_genre_from_page_urls_are_candidates_of_a_non_opaque_source() -> None:
    config = CrawlConfig(
        match_query=True,
        include=[r"^/\d{4}/opinions/", r"^/print_article\.php\?(?=.*\bf=\d+)"],
        genre_from_page=[r"^/print_article\.php\?"],
        genre_rules=[{"pattern": r"^/\d{4}/opinions/", "genre": "opinion"}],
    )
    rules = UrlRules(config)
    old = "http://www.a.test/print_article.php?e=B&f=15254&m=A04&aa=2"
    assert rules.classify(old) == (True, None) and rules.from_page(old)
    assert rules.classify("https://a.test/2024/opinions/x") == (True, True)
    assert not rules.from_page("https://a.test/2024/opinions/x")
    assert rules.classify("http://www.a.test/print_article.php?e=B") == (False, False)
    assert not rules.from_page("http://www.a.test/print_article.php?e=B")

    class Row:
        url = old
        status = FetchStatus.PENDING
        doc_id = None
        attempts = 0

    assert is_candidate(Row(), rules, opaque=False)  # type: ignore[arg-type]
    Row.url = "https://a.test/2024/news/x"
    assert not is_candidate(Row(), rules, opaque=False)  # type: ignore[arg-type]


# -- discovery ------------------------------------------------------------------------------


def test_wayback_asks_each_host_and_keeps_query_urls_when_rules_match_them(tmp_path) -> None:
    asked: list[str] = []

    def handler(url: str) -> Response:
        assert is_wayback_cdx(url), url
        pattern = query(url)["url"][0]
        asked.append(pattern)
        if query(url)["from"] != ["2008"]:
            return Response(200, cdx_json([]))
        if pattern == "old.gone.test/online/*":
            rows = [("http://old.gone.test:80/online/c=113,dt=19.07.2008,id=81", "20090417000000"),
                    ("http://old.gone.test/online/c=113,dt=19.07.2008", "20090417000000"),  # index
                    ("http://old.gone.test/online/", "20090101000000")]  # fmt: skip
        else:
            rows = [("http://www.gone.test/?i=article&id=456", "20080301000000"),
                    ("http://www.gone.test/?i=article&id=456&page=2", "20080301000000"),
                    ("http://www.gone.test/?i=article&id=", "20080101000000")]  # fmt: skip
        return Response(200, cdx_json(rows))

    src = gone_source()
    wayback = WaybackDiscovery()
    found = list(wayback.discover(src, src.crawl, fetcher(tmp_path, Router(handler)), SINCE, UNTIL))
    assert sorted(set(asked)) == ["old.gone.test/online/*", "www.gone.test/?i=article&id=*"]
    assert sorted(found, key=lambda d: d.url) == [
        DiscoveredUrl("http://old.gone.test:80/online/c=113,dt=19.07.2008,id=81",
                      date(2008, 7, 19), "url_path", WB),
        DiscoveredUrl("http://www.gone.test/?i=article&id=456", date(2008, 3, 1),
                      "first_capture", WB),
    ]  # fmt: skip


# -- fetching ---------------------------------------------------------------------------------


def test_archive_only_pages_come_from_captures_and_never_from_the_site(tmp_path: Path) -> None:
    good = "http://www.gone.test/?i=article&id=1"
    parked = "http://www.gone.test/?i=article&id=2"
    error = "http://www.gone.test/?i=article&id=3"
    lost = "http://www.gone.test/?i=article&id=4"  # never captured
    page = "<html><title>{}</title><body>{}</body></html>"
    snaps = {
        good: Response(200, ARTICLE.format("Κείμενο " * 300)),
        parked: Response(200, page.format("gone.test", "This domain is for sale! " * 40)),
        error: Response(200, page.format("404 Not Found", "Η σελίδα. " * 300)),
    }
    transport = Router(archive_site({}, snaps))
    src = gone_source()

    def run() -> dict:
        with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
            indexed = IndexedFetcher(fetcher(tmp_path, transport), index, archive_sources=[src])
            out = {}
            for url in (good, parked, error, lost):
                index.add(url, src.id, WB)
                out[url] = (indexed.get_or_archived(url), index.row(canonical_url(url)))
            return out

    results = run()
    assert transport.on("www.gone.test") == []  # the dead site is never asked, not even robots
    assert [u for u in transport.calls if "gone.test/robots.txt" in u] == []
    result, row = results[good]
    assert result.outcome is FetchOutcome.OK and "Κείμενο" in result.html
    assert (row.status, row.archived) == (FetchStatus.OK, True)
    assert snapshot("20200101000000", good) in transport.pages()
    for url in (parked, error, lost):
        result, row = results[url]
        assert (row.status, row.archived) == (FetchStatus.GONE, True), url
        assert result is None or result.html is None

    before = len(transport.pages())
    again = run()  # nothing is asked twice; the kept capture is read from the cache
    assert len(transport.pages()) == before
    assert again[good][0].html == results[good][0].html
    assert all(again[u][0] is None for u in (parked, error, lost))


def test_archive_only_busy_archive_keeps_the_attempt_due(tmp_path: Path) -> None:
    url = "http://www.gone.test/?i=article&id=9"
    busy = {"on": True}
    healthy = archive_site({}, {url: Response(200, ARTICLE.format("Λέξη " * 300))})

    def handler(u: str) -> Response:
        return Response(503, "") if busy["on"] else healthy(u)

    transport = Router(handler)
    src = gone_source()

    def run() -> tuple[FetchStatus, bool, int | None]:
        with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
            index.add(url, src.id, WB)
            f = fetcher(tmp_path, transport, FakeClock())  # the back-off waits on a fake clock
            IndexedFetcher(f, index, archive_sources=[src]).get_or_archived(url)
            row = index.row(canonical_url(url))
            return row.status, row.archived, row.archive_tries

    assert run() == (FetchStatus.GONE, False, 1)  # no answer: one try counted, still due
    busy["on"] = False
    assert run() == (FetchStatus.OK, True, 1)
    assert transport.on("www.gone.test") == []


def test_unusable_captures() -> None:
    page = "<html><head><title>{}</title></head><body>{}</body></html>"
    long_text = "Ένα κείμενο άρθρου. " * 200
    assert unusable_capture(page.format("Ένα άρθρο", long_text)) is None
    assert unusable_capture(page.format("404 Not Found", long_text)) == "error page"
    assert unusable_capture(page.format("Η σελίδα δεν βρέθηκε", long_text)) == "error page"
    assert unusable_capture(page.format("Error 404", long_text)) == "error page"
    assert unusable_capture(page.format("The error of our ways", long_text)) is None
    assert unusable_capture(page.format("x", "Buy this domain. " + long_text)) == "parked domain"
    wall = "We use cookies. Please accept to continue."
    assert unusable_capture(page.format("Ένα άρθρο", wall)) == "cookie wall"
    assert unusable_capture(page.format("Ένα άρθρο", wall + long_text)) is None
    # real articles that only look alike are kept (a rejection is permanent)
    for title in ("500 λόγοι να μείνουμε", "404 ημέρες στη φυλακή", "Error of judgment",
                  "Σφάλμα του κράτους | Η εφημερίδα", "Η σελίδα που δεν διαβάστηκε"):  # fmt: skip
        assert unusable_capture(page.format(title, long_text)) is None, title
    for title in ("404 Not Found", "Error 500 | Site", "Site - 503 Service Unavailable",
                  "Σφάλμα 404", "500 Internal Server Error"):  # fmt: skip
        assert unusable_capture(page.format(title, long_text)) == "error page", title
    letter = "Κύριε διευθυντά, χωρίς τη συναίνεση των πολιτών και με cookie στο χέρι, consent."
    assert unusable_capture(page.format("Επιστολή", letter)) is None
    assert unusable_capture(page.format("x", "Accept all cookies to read on.")) == "cookie wall"


# -- depth ------------------------------------------------------------------------------------


class Judge:
    """An adapter: opinion when the page says so."""

    source_id = "gr-gone"

    def list_candidates(self, fetcher, since, until):
        return iter(())

    def parse(self, url: str, html: str) -> ParsedArticle:
        genre = Genre.OPINION if "ΑΠΟΨΗ" in html else NOT_SAMPLED
        return ParsedArticle(title="t", date=None, genre=genre, text="κείμενο " * 100)


def test_depth_measures_an_archive_only_source_from_the_archive_alone(tmp_path: Path) -> None:
    urls = [f"http://www.gone.test/?i=article&id={n}" for n in range(1, 5)]
    snaps = {u: Response(200, ARTICLE.format(("ΑΠΟΨΗ " if n % 2 else "ΕΙΔΗΣΗ ") * 200))
             for n, u in enumerate(urls)}  # fmt: skip
    lookups = archive_site({}, snaps)

    def handler(url: str) -> Response:
        q = query(url) if is_wayback_cdx(url) else {}
        if "from" in q:  # a discovery query
            if q["from"] == ["2008"] and q["url"] == ["www.gone.test/?i=article&id=*"]:
                return Response(200, cdx_json([(u, "20080301000000") for u in urls]))
            return Response(200, cdx_json([]))
        return lookups(url)

    transport = Router(handler)
    src = gone_source()

    def factory(gate: HostGate) -> PoliteFetcher:
        return fetcher(tmp_path, transport, gate=gate)

    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        report = run_depth([src], {src.id: Judge()}, SINCE, UNTIL, index=index,
                           fetcher_factory=factory, methods=[DiscoveryMethod.SITEMAP, WB],
                           sample_per_year=4)  # fmt: skip
        rows = [index.row(canonical_url(u)) for u in urls]
    measured = report.sources[0]
    assert measured.status == "ok"
    assert measured.archives == {"wayback": "ok"}
    assert measured.years[2008].urls == 4
    assert measured.years[2008].sampled == 4 and measured.years[2008].sampled_opinion == 2
    assert transport.on("www.gone.test") == []  # no sitemap, robots.txt or page asked live
    assert all(r.archived for r in rows)
    snapshots = [u for u in transport.pages() if "/web/" in u]
    assert len(snapshots) == 4


def test_pool_plan_puts_archive_only_pages_on_the_archive_host(tmp_path: Path) -> None:
    from test_pool import YEAR, all_months, depth_entry, plan, report
    from test_pool import source as pool_source

    a, c = pool_source("gb-a", "a.test"), pool_source("gb-c", "c.test")
    b = pool_source("gb-b", "b.test", archive_only=True, archive_prefixes=["/opinion/"])
    depth = report(*(depth_entry(s, {YEAR: 200}) for s in (a, b, c)))
    p = plan(tmp_path, [a, b, c], depth, {s.id: all_months(100) for s in (a, b, c)})
    groups = {tuple(g.sources): g for g in p.groups}
    live = [groups[("gb-a",)], groups[("gb-c",)]]
    gone = groups[("gb-b",)]
    assert gone.pages > 0 and gone.seconds == 0  # none of its requests go to its own host
    assert all(g.seconds > 0 for g in live)
    # a lookup and a capture on the archive host for each archive-only page
    live_pages = sum(g.pages for g in live)
    assert p.archive_seconds == (math.ceil(0.1 * live_pages) + gone.pages) * 2 * 5.0


def test_depth_samples_old_url_shapes_from_the_archive_when_the_site_lost_them(
    tmp_path: Path,
) -> None:
    urls = [f"http://www.old.test/print_article.php?f={n}&aa=1" for n in range(1, 5)]
    snaps = {u: Response(200, ARTICLE.format(("ΑΠΟΨΗ " if n % 2 else "ΕΙΔΗΣΗ ") * 200))
             for n, u in enumerate(urls)}  # fmt: skip
    site = archive_site({}, snaps)  # the live site answers 404 for the old URLs

    def handler(url: str) -> Response:
        q = query(url) if is_wayback_cdx(url) else {}
        if "from" in q:
            if q["from"] == ["2008"]:
                return Response(200, cdx_json([(u, "20080301000000") for u in urls]))
            return Response(200, cdx_json([]))
        return site(url)

    transport = Router(handler)
    crawl = {"match_query": True, "archive_prefixes": ["/print_article.php"],
             "include": [r"^/print_article\.php\?"], "genre_from_page": [r"^/print_article\.php\?"]}  # fmt: skip
    src = source("gr-old", host="www.old.test", country="GR", crawl=crawl)

    def factory(gate: HostGate) -> PoliteFetcher:
        return fetcher(tmp_path, transport, gate=gate)

    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        report = run_depth([src], {src.id: Judge()}, SINCE, UNTIL, index=index,
                           fetcher_factory=factory, methods=[WB], sample_per_year=4)  # fmt: skip
        rows = [index.row(canonical_url(u)) for u in urls]
    bucket = report.sources[0].years[2008]
    assert (bucket.urls, bucket.opinion) == (4, 2)  # no opinion by URL: the pages decide
    assert (bucket.sampled, bucket.sampled_opinion) == (4, 2)
    assert all(transport.pages().count(u) == 1 for u in urls)  # asked live once: 404
    assert all(r.archived for r in rows)


def test_a_refused_lookup_never_uses_up_the_archive_tries(tmp_path: Path) -> None:
    urls = [f"http://www.gone.test/?i=article&id={n}" for n in (1, 2)]
    keyed = {"on": False}
    healthy = archive_site({}, {u: Response(200, ARTICLE.format("Λέξη " * 300)) for u in urls})

    def handler(url: str) -> Response:
        if is_wayback_cdx(url) and not keyed["on"]:
            return Response(403, "This type of CDX query requires authorization")
        return healthy(url)

    transport = Router(handler)
    src = gone_source()

    def run() -> list[tuple[FetchStatus, bool, int | None]]:
        with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
            indexed = IndexedFetcher(fetcher(tmp_path, transport), index, archive_sources=[src])
            out = []
            for url in urls:
                index.add(url, src.id, WB)
                indexed.get_or_archived(url)
                row = index.row(canonical_url(url))
                out.append((row.status, row.archived, row.archive_tries))
            return out

    for _ in range(4):  # more keyless runs than MAX_ARCHIVE_TRIES
        before = len([u for u in transport.pages() if is_wayback_cdx(u)])
        assert run() == [(FetchStatus.GONE, False, 0)] * 2  # still due, nothing counted
        after = len([u for u in transport.pages() if is_wayback_cdx(u)])
        assert after - before == 1  # the first refusal stops the archive for the run
    keyed["on"] = True
    assert run() == [(FetchStatus.OK, True, 0)] * 2
