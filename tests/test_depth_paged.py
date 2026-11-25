"""Paged-listing discovery in depth (paginated section listings of hand-written adapters).
Fake transports only (no network)."""

from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from bs4 import BeautifulSoup

from conftest import make_source
from semval.cli import build_parser
from semval.sampling.adapters import adapters_for
from semval.sampling.adapters.base import ParseError
from semval.sampling.article import ParsedArticle
from semval.sampling.depth import DepthReport, render_depth_md, run_depth
from semval.sampling.discovery.paged import PagedDiscovery, spread_pages
from semval.sampling.fetch import HostGate, PoliteFetcher, Response
from semval.sampling.index import DiscoveryMethod, UrlIndex
from semval.sampling.listing import DatedListing, Item, PagedListing
from semval.sampling.parsing import iso_date
from semval.sources import Source
from test_url_index import CountingTransport, NoClock

PAGED = DiscoveryMethod.PAGED
SITEMAP = DiscoveryMethod.SITEMAP
BASE = "https://p.test/opinion/list"
RULES = {
    "include": ["^/opinion/"],
    "exclude": ["/live/"],
    "genre_rules": [
        {"pattern": "^/opinion/talk-", "genre": "interview"},
        {"pattern": "^/opinion/", "genre": "opinion"},
    ],
}


class FakePaged:
    """A paginated listing: page 1 at BASE, page n at BASE?page=n; items carry a data-date."""

    source_id = "gr-paged"

    def page_url(self, n: int) -> str:
        return BASE if n == 1 else f"{BASE}?page={n}"

    def page_items(self, page: BeautifulSoup) -> list[Item]:
        return [(str(a["href"]), iso_date(a.get("data-date"))) for a in page.select("a[href]")]

    def list_candidates(self, fetcher, since, until):
        return iter(())

    def parse(self, url: str, html: str) -> ParsedArticle:
        raise ParseError("never fetched in these tests")


def listing_page(items: list[tuple[str, date | None]]) -> Response:
    links = "".join(
        f'<a href="{u}" data-date="{d.isoformat()}">x</a>' if d else f'<a href="{u}">x</a>'
        for u, d in items
    )
    return Response(200, f"<html><body>{links}</body></html>")


def fake_listing(
    n_pages: int, per_page: int, newest: date, oldest: date
) -> tuple[dict[str, Response], dict[int, list[tuple[str, date]]]]:
    """``n_pages`` pages of ``per_page`` items, dates falling evenly from newest to oldest."""
    total = n_pages * per_page
    span = (newest - oldest).days
    pages: dict[int, list[tuple[str, date]]] = {}
    for i in range(total):
        day = newest - timedelta(days=i * span // (total - 1))
        pages.setdefault(i // per_page + 1, []).append((f"https://p.test/opinion/a{i}", day))
    adapter = FakePaged()
    return {adapter.page_url(n): listing_page(items) for n, items in pages.items()}, pages


def paged_source(**crawl) -> Source:
    fields = {"country": "GR", "url": "https://p.test/", "languages": ["el"]}
    return Source(**make_source(id="gr-paged", crawl={**RULES, **crawl}, **fields))


def fetcher_for(tmp_path: Path, transport) -> PoliteFetcher:
    return PoliteFetcher(
        "test-agent/0", cache_dir=tmp_path / "http", transport=transport, clock=NoClock()
    )


def measure(tmp_path: Path, transport, src: Source, since: date, until: date, **kw) -> DepthReport:
    def factory(gate: HostGate) -> PoliteFetcher:
        return PoliteFetcher(
            "test-agent/0", cache_dir=tmp_path / "http", transport=transport, clock=NoClock(),
            host_gate=gate,
        )  # fmt: skip

    adapters = {**adapters_for([src]), src.id: FakePaged()}
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        return run_depth([src], adapters, since, until, index=index, fetcher_factory=factory, **kw)


def listing_calls(transport: CountingTransport) -> list[str]:
    return [u for u in transport.calls if u.startswith(BASE)]


# -- the search -------------------------------------------------------------------------------


def test_spread_pages() -> None:
    assert spread_pages(5, 4, 3) == []
    assert spread_pages(5, 7, 12) == [5, 6, 7]
    assert spread_pages(1, 100, 4) == [1, 34, 67, 100]
    assert spread_pages(10, 20, 1) == [15]


def test_last_page_found_by_exponential_then_binary_search(tmp_path: Path) -> None:
    pages, _ = fake_listing(37, 5, date(2024, 12, 31), date(2024, 1, 1))
    transport = CountingTransport(pages)
    discovery = PagedDiscovery(FakePaged(), pages_per_year=2)
    src = paged_source()
    fetcher = fetcher_for(tmp_path, transport)
    list(discovery.discover(src, src.crawl, fetcher, date(2020, 1, 1), date(2024, 12, 31)))
    assert discovery.last_page == 37
    asked = [int(u.rsplit("=", 1)[1]) if "=" in u else 1 for u in listing_calls(transport)]
    assert asked[:7] == [1, 2, 4, 8, 16, 32, 64]  # exponential, then bisection in 32..64
    assert len(asked) == len(set(asked)) < 20  # each page once, far from all 37 + 27 past
    assert discovery.status == "ok"


def test_listing_older_than_the_window_stops_the_search_early(tmp_path: Path) -> None:
    pages, _ = fake_listing(200, 10, date(2024, 12, 31), date(2015, 1, 1))
    transport = CountingTransport(pages)
    discovery = PagedDiscovery(FakePaged(), pages_per_year=3)
    src = paged_source()
    fetcher = fetcher_for(tmp_path, transport)
    list(discovery.discover(src, src.crawl, fetcher, date(2024, 1, 1), date(2024, 12, 31)))
    assert discovery.last_page == 32  # page 32 is wholly older than 2024: the end need not be
    assert f"{BASE}?page=64" not in transport.calls


def test_year_ranges_by_binary_search_on_a_200_page_listing(tmp_path: Path) -> None:
    newest, oldest = date(2024, 12, 31), date(2020, 1, 1)
    pages, truth = fake_listing(200, 10, newest, oldest)
    transport = CountingTransport(pages)
    src = paged_source()
    fetcher = fetcher_for(tmp_path, transport)

    # every page read (K above any year's range): exact counts, by each item's own date
    discovery = PagedDiscovery(FakePaged(), pages_per_year=200)
    found = list(discovery.discover(src, src.crawl, fetcher, oldest, newest))
    by_year = Counter(d.date.year for d in found)
    true_years = Counter(day.year for items in truth.values() for _, day in items)
    assert by_year == true_years
    assert all(d.weight == 1.0 for d in found)
    assert all(d.method is PAGED and d.date_kind == "listing" for d in found)

    # K = 4 pages per year: the year ranges come from the search, counts scale to ~the truth
    transport = CountingTransport(pages)
    discovery = PagedDiscovery(FakePaged(), pages_per_year=4)
    found = list(
        discovery.discover(src, src.crawl, fetcher_for(tmp_path / "b", transport), oldest, newest)
    )
    weighted: Counter[int] = Counter()
    for d in found:
        weighted[d.date.year] += d.weight
    for year, n in true_years.items():
        assert abs(weighted[year] - n) <= 0.1 * n, (year, weighted[year], n)
    assert all(d.weight > 1 for d in found)
    asked = listing_calls(transport)
    assert len(asked) == len(set(asked)) < 80  # far from all 200 pages
    # the binary search found each year's pages: a year's sample pages hold that year
    sampled = Counter(round(d.weight) for d in found)
    assert len(sampled) <= 3  # every year's range is about 40 pages: weights about 10


def test_window_inside_the_listing_reads_only_its_years(tmp_path: Path) -> None:
    pages, truth = fake_listing(200, 10, date(2024, 12, 31), date(2020, 1, 1))
    since, until = date(2022, 3, 1), date(2022, 9, 30)
    src = paged_source()
    discovery = PagedDiscovery(FakePaged(), pages_per_year=200)
    found = list(
        discovery.discover(
            src, src.crawl, fetcher_for(tmp_path, CountingTransport(pages)), since, until
        )
    )
    expected = sum(1 for items in truth.values() for _, d in items if since <= d <= until)
    assert len(found) == expected
    assert all(since <= d.date <= until for d in found)


# -- depth ------------------------------------------------------------------------------------


def test_depth_paged_counts_scales_and_records_urls(tmp_path: Path) -> None:
    since, until = date(2024, 1, 1), date(2024, 12, 31)
    a, b = date(2024, 6, 1), date(2024, 5, 1)
    items = {
        1: [
            ("https://p.test/opinion/x", a),  # dated by the listing
            ("https://p.test/opinion/2024/05/30/y", a),  # its URL path date wins
            ("https://p.test/opinion/talk-z", a),  # an interview: in the pool
            ("https://p.test/news/n", a),  # fails include: counted, not opinion
            ("https://p.test/opinion/live/e", a),  # excluded: not even counted
            ("https://p.test/opinion/undated", None),  # no date at all: undated
        ],
        2: [("https://p.test/opinion/p2", b)],
        3: [("https://p.test/opinion/p3", b)],
        4: [("https://p.test/opinion/p4", date(2023, 12, 1))],  # older than the window
    }
    adapter = FakePaged()
    pages = {adapter.page_url(n): listing_page(v) for n, v in items.items()}
    transport = CountingTransport(pages)
    report = measure(
        tmp_path, transport, paged_source(), since, until,
        methods=[PAGED], paged_pages_per_year=2,
    )  # fmt: skip
    (src,) = report.sources
    assert src.status == "ok"
    assert (src.paged, src.paged_urls, src.paged_undated) == ("ok", 6, 1)
    # 2024 holds pages 1-3; pages 1 and 3 read: x1.5
    bucket = src.years[2024]
    assert (bucket.urls, bucket.opinion) == (8, 6)  # 5 URLs (4 opinion-type) x 1.5, rounded
    assert bucket.urls_estimate and bucket.opinion_estimate
    assert src.undated.urls == 1
    assert report.paged_pages_per_year == 2
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        row = index.row("https://p.test/opinion/x")
        assert row is not None and row.methods == {PAGED}
        assert (row.date, row.date_kind) == (a, "listing")
        row = index.row("https://p.test/opinion/2024/05/30/y")
        assert row is not None and (row.date, row.date_kind) == (date(2024, 5, 30), "url_path")
        undated = index.row("https://p.test/opinion/undated")
        assert undated is not None and undated.date is None  # recorded, not as dated
        assert index.row("https://p.test/opinion/live/e") is None
        assert index.row(BASE) is None  # listing pages are not article rows
    md = render_depth_md(report)
    assert "| Paged listing |" in md and "ok 6 URLs (" in md and "1 undated)" in md
    assert "- **Paged listing**:" in md and "2 pages per year" in md


def test_depth_paged_exact_when_every_page_is_read(tmp_path: Path) -> None:
    since, until = date(2024, 1, 1), date(2024, 12, 31)
    adapter = FakePaged()
    pages = {
        adapter.page_url(1): listing_page([("https://p.test/opinion/a", date(2024, 3, 1))]),
        adapter.page_url(2): listing_page([("https://p.test/opinion/b", date(2024, 2, 1))]),
    }
    sitemap = (
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        "<url><loc>https://p.test/opinion/a</loc></url></urlset>"
    )
    pages["https://p.test/s.xml"] = Response(200, sitemap)
    report = measure(
        tmp_path, CountingTransport(pages), paged_source(sitemaps=["https://p.test/s.xml"]),
        since, until, methods=[SITEMAP, PAGED], paged_pages_per_year=12,
    )  # fmt: skip
    bucket = report.sources[0].years[2024]
    assert (bucket.urls, bucket.opinion, bucket.urls_estimate) == (2, 2, False)  # a counted once
    assert bucket.by_methods == {"sitemap": 2, "archive": 0, "both": 0}  # the site's own index
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        row = index.row("https://p.test/opinion/a")
        assert row is not None and row.methods == {SITEMAP, PAGED}


def test_depth_paged_stops_after_three_failures(tmp_path: Path) -> None:
    pages, _ = fake_listing(20, 5, date(2024, 12, 31), date(2024, 1, 1))
    adapter = FakePaged()
    for n in range(2, 21):
        pages[adapter.page_url(n)] = Response(500, "")
    transport = CountingTransport(pages)
    report = measure(
        tmp_path, transport, paged_source(), date(2024, 1, 1), date(2024, 12, 31),
        methods=[PAGED],
    )  # fmt: skip
    (src,) = report.sources
    assert src.paged == "error"
    assert len(listing_calls(transport)) == 4  # page 1, then three failed pages
    assert "**error**" in render_depth_md(report)


def test_depth_paged_year_cut_short_is_not_scaled(tmp_path: Path, monkeypatch) -> None:
    # 2024 on pages 1-10, 2023 on pages 11-200; 2023 is read first (oldest year first)
    from semval.sampling.discovery import paged

    adapter = FakePaged()
    items = {}
    for n in range(1, 201):
        if n <= 10:
            day = date(2024, 12, 28) - timedelta(days=30 * (n - 1))
        else:
            day = date(2023, 12, 31) - timedelta(days=(n - 11) * 364 // 189)
        items[n] = [(f"https://p.test/opinion/n{n}", day)]
    pages = {adapter.page_url(n): listing_page(v) for n, v in items.items()}
    since, until = date(2023, 1, 1), date(2024, 12, 31)
    src = paged_source()
    # the pages the search reads (no sample pages), so the test fails only sample pages
    with monkeypatch.context() as m:
        m.setattr(paged, "spread_pages", lambda first, last, k: [])
        probe = PagedDiscovery(adapter)
        transport = CountingTransport(pages)
        list(probe.discover(src, src.crawl, fetcher_for(tmp_path / "a", transport), since, until))
    searched = set(probe._pages)
    wanted = spread_pages(11, 200, 6)
    failing = [n for n in wanted[1:] if n not in searched][:3]
    assert len(failing) == 3 and wanted[0] < failing[0]
    for n in failing:
        pages[adapter.page_url(n)] = Response(500, "")
    report = measure(
        tmp_path, CountingTransport(pages), src, since, until,
        methods=[PAGED], paged_pages_per_year=6,
    )  # fmt: skip
    (res,) = report.sources
    assert (res.paged, res.paged_cut_year) == ("error", 2023)
    bucket = res.years[2023]
    assert not bucket.urls_estimate and bucket.urls >= 1  # unscaled: a floor
    assert 2024 not in res.years  # later years are not read
    assert "2023 unscaled" in render_depth_md(report)


def test_source_without_paged_adapter_is_not_applicable(tmp_path: Path) -> None:
    src = paged_source()

    def factory(gate: HostGate) -> PoliteFetcher:
        return PoliteFetcher("test-agent/0", cache_dir=tmp_path / "http",
                             transport=CountingTransport({}), clock=NoClock(), host_gate=gate)  # fmt: skip

    with UrlIndex(tmp_path / "urls.sqlite") as index:
        report = run_depth([src], adapters_for([src]), date(2024, 1, 1), date(2024, 1, 10),
                           index=index, fetcher_factory=factory, methods=[PAGED])  # fmt: skip
    assert report.sources[0].paged == "n/a"
    assert not isinstance(adapters_for([src])[src.id], PagedListing)
    assert isinstance(FakePaged(), PagedListing) and not isinstance(FakePaged(), DatedListing)


def test_cli_accepts_paged() -> None:
    args = build_parser().parse_args(["depth", "--methods", "sitemap,paged"])
    assert [m for ms in args.methods for m in ms] == ["sitemap", "paged"]
    assert args.paged_pages_per_year == 12
    args = build_parser().parse_args(["depth", "--paged-pages-per-year", "6"])
    assert args.paged_pages_per_year == 6


class FakeSection(FakePaged):
    def __init__(self, base: str) -> None:
        self.base = base

    def page_url(self, n: int) -> str:
        return self.base if n == 1 else f"{self.base}?page={n}"


class FakeSections:
    """A source with two section listings (as LiFO: opinion and interviews)."""

    source_id = "gr-paged"

    def paged_listings(self) -> list[PagedListing]:
        return [FakeSection(BASE), FakeSection("https://p.test/opinion/talks")]

    def list_candidates(self, fetcher, since, until):
        return iter(())

    def parse(self, url: str, html: str) -> ParsedArticle:
        raise ParseError("never fetched in these tests")


def test_depth_paged_reads_every_section(tmp_path: Path) -> None:
    from semval.sampling.listing import PagedSections

    since, until = date(2024, 1, 1), date(2024, 12, 31)
    day = date(2024, 6, 1)
    both = ("https://p.test/opinion/shared", day)
    pages = {
        BASE: listing_page([("https://p.test/opinion/a", day), both]),
        "https://p.test/opinion/talks": listing_page(
            [("https://p.test/opinion/talk-b", day), both]
        ),
    }
    src = paged_source()

    def factory(gate: HostGate) -> PoliteFetcher:
        return PoliteFetcher("test-agent/0", cache_dir=tmp_path / "http",
                             transport=CountingTransport(pages), clock=NoClock(), host_gate=gate)  # fmt: skip

    assert isinstance(FakeSections(), PagedSections)
    adapters = {**adapters_for([src]), src.id: FakeSections()}
    with UrlIndex(tmp_path / "urls.sqlite") as index:
        report = run_depth([src], adapters, since, until, index=index, fetcher_factory=factory,
                           methods=[PAGED])  # fmt: skip
    (res,) = report.sources
    assert (res.paged, res.paged_urls) == ("ok", 3)  # the shared URL counts once
    assert (res.years[2024].urls, res.years[2024].opinion) == (3, 3)
