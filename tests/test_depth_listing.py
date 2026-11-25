"""Listing discovery in depth (day listings of hand-written adapters), and honest archive
reporting. Fake transports only (no network)."""

from datetime import date
from pathlib import Path

from bs4 import BeautifulSoup

from conftest import make_source
from semval.cli import build_parser
from semval.sampling.adapters import ADAPTERS, adapters_for, guardian
from semval.sampling.adapters.base import ParseError
from semval.sampling.article import ParsedArticle
from semval.sampling.depth import (
    Bucket,
    DepthReport,
    SourceDepth,
    render_depth_md,
    run_depth,
)
from semval.sampling.fetch import HostGate, PoliteFetcher, Response
from semval.sampling.index import DiscoveryMethod, UrlIndex, date_kind_rank
from semval.sampling.listing import DatedListing
from semval.sampling.parsing import soup
from semval.sources import Source
from test_adapters import page
from test_url_index import CountingTransport, NoClock

LISTING = DiscoveryMethod.LISTING
SITEMAP = DiscoveryMethod.SITEMAP
RULES = {
    "include": ["^/opinion/"],
    "exclude": ["/live/"],
    "genre_rules": [
        {"pattern": "^/opinion/podcast/", "genre": "other"},
        {"pattern": "^/opinion/", "genre": "opinion"},
    ],
}


class FakeListing:
    """A Guardian-like adapter: one listing page per day at /list/YYYY-MM-DD."""

    source_id = "gb-list"

    def day_url(self, day: date) -> str:
        return f"https://l.test/list/{day.isoformat()}"

    def day_items(self, page: BeautifulSoup) -> list[str]:
        return [str(a["href"]) for a in page.select("a[href]")]

    def list_candidates(self, fetcher, since, until):
        return iter(())

    def parse(self, url: str, html: str) -> ParsedArticle:
        raise ParseError("never fetched in these tests")


def day_page(*urls: str) -> Response:
    return Response(200, "<html><body>" + "".join(f'<a href="{u}">x</a>' for u in urls) + "</body></html>")  # fmt: skip


def listing_source(**crawl) -> Source:
    fields = {"country": "GB", "url": "https://l.test/", "languages": ["en"]}
    return Source(**make_source(id="gb-list", crawl={**RULES, **crawl}, **fields))


def measure(tmp_path: Path, transport, src: Source, since: date, until: date, **kw) -> DepthReport:
    def factory(gate: HostGate) -> PoliteFetcher:
        return PoliteFetcher(
            "test-agent/0", cache_dir=tmp_path / "http", transport=transport, clock=NoClock(),
            host_gate=gate,
        )  # fmt: skip

    adapters = {**adapters_for([src]), src.id: FakeListing()}
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        return run_depth([src], adapters, since, until, index=index, fetcher_factory=factory, **kw)


def listing_calls(transport: CountingTransport) -> list[str]:
    return [u for u in transport.calls if "/list/" in u]


# -- listing discovery ------------------------------------------------------------------------


def test_depth_listing_counts_and_records_urls(tmp_path: Path) -> None:
    since, until = date(2024, 1, 1), date(2024, 1, 10)  # K=2 of 10 days: x5
    pages = {
        "https://l.test/list/2024-01-10": day_page(
            "https://l.test/opinion/2024/01/10/a",
            "https://l.test/opinion/2024/01/10/b",
            "https://l.test/news/2024/01/10/c",  # fails include: counted, not opinion
            "https://l.test/opinion/podcast/2024/d",  # genre rule "other": not opinion
            "https://l.test/opinion/live/e",  # excluded: not even counted
        ),
        "https://l.test/list/2024-01-01": day_page("https://l.test/opinion/2024/01/01/f"),
    }
    transport = CountingTransport(pages)
    report = measure(
        tmp_path, transport, listing_source(), since, until,
        methods=[LISTING], listing_days_per_year=2,
    )  # fmt: skip

    (src,) = report.sources
    assert src.status == "ok"
    assert (src.listing, src.listing_urls, src.listing_days) == ("ok", 5, 2)
    bucket = src.years[2024]
    assert (bucket.urls, bucket.opinion) == (25, 15)  # 5 URLs and 3 opinion, x5
    assert bucket.urls_estimate and bucket.opinion_estimate
    assert bucket.by_methods == {"sitemap": 15, "archive": 0, "both": 0}  # the site's own index
    assert sorted(listing_calls(transport)) == sorted(pages)  # day pages only, no article
    assert report.listing_days_per_year == 2
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        row = index.row("https://l.test/opinion/2024/01/10/a")
        assert row is not None
        assert row.methods == {LISTING}
        assert (row.date, row.date_kind) == (date(2024, 1, 10), "listing")
        assert index.row("https://l.test/opinion/live/e") is None
        assert index.row("https://l.test/list/2024-01-10") is None  # not an article row
    md = render_depth_md(report)
    assert "| Listing |" in md and "ok 5 URLs (2 days)" in md
    assert "site index only" in md
    assert "- **Listing**: for a source" in md and "2 day pages per year" in md


def test_depth_listing_and_sitemap_same_url_counted_once(tmp_path: Path) -> None:
    since, until = date(2024, 1, 9), date(2024, 1, 10)  # K=2 of 2 days: exact
    a, b = "https://l.test/opinion/2024/01/10/a", "https://l.test/opinion/2024/01/09/b"
    pages = {
        "https://l.test/s.xml": Response(
            200,
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            f"<url><loc>{a}</loc></url></urlset>",
        ),
        "https://l.test/list/2024-01-10": day_page(a),
        "https://l.test/list/2024-01-09": day_page(b),
    }
    src = listing_source(sitemaps=["https://l.test/s.xml"])
    report = measure(
        tmp_path, CountingTransport(pages), src, since, until,
        methods=[SITEMAP, LISTING], listing_days_per_year=2,
    )  # fmt: skip
    bucket = report.sources[0].years[2024]
    assert (bucket.urls, bucket.opinion) == (2, 2)
    assert not bucket.urls_estimate and not bucket.opinion_estimate
    assert bucket.by_methods == {"sitemap": 2, "archive": 0, "both": 0}
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        row = index.row(a)
        assert row is not None and row.methods == {SITEMAP, LISTING}
        assert row.date_kind == "url_path"  # the URL's own date beats the listing day


def test_depth_listing_stops_after_three_failures(tmp_path: Path) -> None:
    since, until = date(2024, 1, 1), date(2024, 1, 10)
    transport = CountingTransport({
        f"https://l.test/list/2024-01-{d:02d}": Response(500, "") for d in range(1, 11)
    })  # fmt: skip
    report = measure(
        tmp_path, transport, listing_source(), since, until,
        methods=[LISTING], listing_days_per_year=10,
    )  # fmt: skip
    (src,) = report.sources
    assert src.listing == "error"
    assert len(listing_calls(transport)) == 3
    assert src.years == {}
    assert "**error**" in render_depth_md(report)


def test_listing_404_day_counts_zero(tmp_path: Path) -> None:
    since, until = date(2024, 1, 1), date(2024, 1, 4)  # K=4 of 4 days: exact
    transport = CountingTransport({  # 01-04 is newest; the others 404 (the default)
        "https://l.test/list/2024-01-02": day_page("https://l.test/opinion/2024/01/02/a"),
    })  # fmt: skip
    report = measure(
        tmp_path, transport, listing_source(), since, until,
        methods=[LISTING], listing_days_per_year=4,
    )  # fmt: skip
    (src,) = report.sources
    assert src.listing == "ok"  # three 404s in a row are no failure
    assert src.listing_days == 4
    bucket = src.years[2024]
    assert (bucket.urls, bucket.opinion, bucket.urls_estimate) == (1, 1, False)
    # a rerun asks nothing again: the 404s are remembered, the page is cached
    again = CountingTransport(transport.pages)
    measure(tmp_path, again, listing_source(), since, until, methods=[LISTING],
            listing_days_per_year=4)  # fmt: skip
    assert listing_calls(again) == []


def test_source_without_listing_adapter_is_not_applicable(tmp_path: Path) -> None:
    src = listing_source()

    def factory(gate: HostGate) -> PoliteFetcher:
        return PoliteFetcher("test-agent/0", cache_dir=tmp_path / "http",
                             transport=CountingTransport({}), clock=NoClock(), host_gate=gate)  # fmt: skip

    with UrlIndex(tmp_path / "urls.sqlite") as index:
        report = run_depth([src], adapters_for([src]), date(2024, 1, 1), date(2024, 1, 10),
                           index=index, fetcher_factory=factory, methods=[LISTING])  # fmt: skip
    assert report.sources[0].listing == "n/a"


def test_guardian_satisfies_dated_listing() -> None:
    adapter = ADAPTERS["gb-guardian-website"]
    assert isinstance(adapter, DatedListing)
    day = date(2024, 1, 5)
    assert adapter.day_url(day) == guardian.day_url(day)
    listing = soup(page("guardian_day.html"))
    assert adapter.day_items(listing) == guardian.day_items(listing)
    # a generic adapter has no day listing
    src = listing_source()
    assert not isinstance(adapters_for([src])[src.id], DatedListing)


def test_cli_accepts_listing() -> None:
    args = build_parser().parse_args(["depth", "--methods", "sitemap,listing"])
    assert [m for ms in args.methods for m in ms] == ["sitemap", "listing"]
    assert args.listing_days_per_year == 24
    args = build_parser().parse_args(["depth", "--listing-days-per-year", "6"])
    assert args.listing_days_per_year == 6


def test_date_kind_listing_rank(tmp_path: Path) -> None:
    assert date_kind_rank("url_path") < date_kind_rank("listing") < date_kind_rank("sitemap")
    with UrlIndex(tmp_path / "urls.sqlite") as index:
        c = index.add("https://a.test/a", "s", SITEMAP, date(2024, 1, 1), "sitemap")
        index.add("https://a.test/a", "s", LISTING, date(2024, 1, 2), "listing")
        assert (index.row(c).date, index.row(c).date_kind) == (date(2024, 1, 2), "listing")
        index.add("https://a.test/a", "s", SITEMAP, date(2024, 1, 3), "url_path")
        index.add("https://a.test/a", "s", LISTING, date(2024, 1, 4), "listing")
        assert (index.row(c).date, index.row(c).date_kind) == (date(2024, 1, 3), "url_path")


# -- honest archive reporting -----------------------------------------------------------------


def archive_report(statuses: dict[str, dict[str, str]], errors=None) -> DepthReport:
    """GB sources with one year each: sitemap 10, archive-only 4 per source."""
    sources = [
        SourceDepth(
            id=sid, name=sid, country="GB", access="free", adapter="generic", status="ok",
            sitemaps_read=1,
            years={2024: Bucket(urls=20, opinion=14,
                                by_methods={"sitemap": 10, "archive": 4, "both": 0})},
            archives=archives, archive_urls=dict.fromkeys(archives, 4),
            archive_errors=(errors or {}).get(sid, {}),
        )
        for sid, archives in statuses.items()
    ]  # fmt: skip
    return DepthReport(
        generated=date(2026, 11, 25), methods=["sitemap", "wayback", "commoncrawl"],
        countries=["GB"], since=date(2024, 1, 1), until=date(2024, 12, 31),
        sample_per_year=5, max_sitemaps_per_year=24, cc_crawls_per_year=2, sources=sources,
    )  # fmt: skip


def method_section(md: str) -> str:
    return md[md.index("## Method comparison") : md.index("## Thin country-years")]


def test_report_archive_not_measured() -> None:
    report = archive_report(
        {
            "gb-a": {"wayback": "error", "commoncrawl": "robots"},
            "gb-b": {"wayback": "transient", "commoncrawl": "robots"},
            "gb-c": {"wayback": "n/a", "commoncrawl": "n/a"},
        },
        errors={
            "gb-a": {"wayback": "HTTP 403 on 2 queries", "commoncrawl": "robots.txt disallows"}
        },
    )
    section = method_section(render_depth_md(report))
    assert "| 2024 | 30 | 12 | 0 | 42 | not measured |" in section
    assert "| all years | 30 | 12 | 0 | 42 | not measured |" in section
    assert "+0" not in section and "+12" not in section
    # the legend names the reasons found in the data (detail where kept, else the status)
    assert "wayback: HTTP 403 on 2 queries (error, 1 source)" in section
    assert "commoncrawl: robots.txt disallows (robots, 2 sources)" in section
    assert "no archive prefixes (n/a, 1 source)" in section
    assert "site index" in section
    assert "**Listing**" not in render_depth_md(report)  # the listing method did not run


def test_report_archive_partly_measured() -> None:
    report = archive_report({
        "gb-a": {"wayback": "ok", "commoncrawl": "robots"},
        "gb-b": {"wayback": "transient", "commoncrawl": "robots"},
        "gb-c": {"wayback": "ok", "commoncrawl": "ok"},
    })  # fmt: skip
    section = method_section(render_depth_md(report))
    # the gain is over the two measured sources only: archive 8 over site index 20
    assert "| 2024 | 30 | 12 | 0 | 42 | partly measured (2 of 3 sources): +8 (40%) |" in section
    assert "commoncrawl: robots.txt disallows (robots, 2 sources)" in section


def test_report_archive_all_measured_keeps_the_gain() -> None:
    report = archive_report({"gb-a": {"wayback": "ok"}, "gb-b": {"wayback": "ok"}})
    section = method_section(render_depth_md(report))
    assert "| 2024 | 20 | 8 | 0 | 28 | +8 (40%) |" in section


def test_archive_errors_recorded_per_source(tmp_path: Path) -> None:
    from semval.sampling.discovery.wayback import WaybackDiscovery
    from test_archive_discovery import Router

    def factory(gate: HostGate) -> PoliteFetcher:
        return PoliteFetcher("test-agent/0", cache_dir=tmp_path / "http", transport=transport,
                             clock=NoClock(), host_gate=gate)  # fmt: skip

    since, until = date(2023, 1, 1), date(2024, 12, 31)
    src = listing_source(archive_prefixes=["/opinion/"])
    transport = Router(lambda url: Response(403, "This type of CDX query requires authorization"))
    with UrlIndex(tmp_path / "urls.sqlite") as index:
        report = run_depth([src], adapters_for([src]), since, until, index=index,
                           fetcher_factory=factory, methods=[DiscoveryMethod.WAYBACK])  # fmt: skip
    (res,) = report.sources
    assert res.archives == {"wayback": "error"}
    assert res.archive_errors == {"wayback": "HTTP 403 on 2 queries"}  # one query per year

    robots = {"https://web.archive.org/robots.txt": Response(200, "User-agent: *\nDisallow: /\n")}
    transport = Router(lambda url: Response(200, "[]"), robots)
    wayback = WaybackDiscovery()
    fetcher = factory(HostGate())
    assert list(wayback.discover(src, src.crawl, fetcher, since, until)) == []
    assert (wayback.status, wayback.detail) == ("robots", "robots.txt disallows")
    assert list(wayback.discover(src, src.crawl, fetcher, since, until)) == []  # not asked
    assert (wayback.status, wayback.detail) == ("robots", "robots.txt disallows")
