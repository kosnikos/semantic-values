"""GenericAdapter, crawl config loading and adapters_for (synthetic fixtures, no network)."""

from datetime import date
from pathlib import Path

import pytest
import yaml

from conftest import make_source
from semval.sampling.adapters import ADAPTERS, adapters_for
from semval.sampling.adapters.generic import GenericAdapter, apply_politeness
from semval.sampling.article import MIN_TEXT_CHARS, NOT_SAMPLED, Genre, ParseError
from semval.sampling.crawl_config import CrawlConfig, GenreRule
from semval.sampling.discovery import DiscoveredUrl
from semval.sampling.fetch import PoliteFetcher, Response
from semval.sampling.index import DiscoveryMethod
from semval.sources import Source, load_sources
from test_fetch import FREE_PAGE, UA, FakeClock, FakeTransport, robots

PAGES = Path(__file__).parent / "fixtures" / "pages"
REGISTRY = Path(__file__).resolve().parents[1] / "data" / "sources" / "sources.yaml"
RULES = [
    GenreRule(pattern=r"^/comment/", genre=Genre.OPINION),
    GenreRule(pattern=r"^(Opinion|Comment)$", genre=Genre.OPINION),
    GenreRule(pattern=r"^Letters$", genre=Genre.LETTERS),
    GenreRule(pattern=r"^/news/", genre=NOT_SAMPLED),
]


def page(name: str) -> str:
    return (PAGES / name).read_text(encoding="utf-8")


def adapter(**crawl: object) -> GenericAdapter:
    config = CrawlConfig(genre_rules=RULES, **crawl)  # type: ignore[arg-type]
    src = Source(**make_source(id="xx-gazette", country="GB", url="https://gazette.test/"))
    return GenericAdapter(src, config)


def test_jsonld_article_parsed() -> None:
    art = adapter().parse("https://gazette.test/2015/06/07/gulls", page("jsonld_article.html"))
    assert art.title == "An Invented Headline About Gulls"
    assert art.date == date(2015, 6, 7)
    assert art.genre is Genre.OPINION  # articleSection "Opinion" matches a rule
    assert art.text.startswith("The lighthouse keeper counted the gulls")
    assert len(art.text) >= MIN_TEXT_CHARS
    assert "footer" not in art.text


def test_meta_fallback_parsed() -> None:
    art = adapter().parse("https://gazette.test/x/2012/meta", page("meta_fallback.html"))
    assert art.title == "A Meta Only Invented Title"
    assert art.date == date(2012, 2, 3)
    assert art.genre is Genre.OPINION  # article:section "Comment"
    assert "Entry number 8 in the invented ledger." in art.text
    assert len(art.text) >= MIN_TEXT_CHARS


def test_extractor_used_when_no_article_body() -> None:
    art = adapter().parse("https://gazette.test/comment/markup", page("html_body_only.html"))
    assert art.title == "Body Lives In The Markup"
    assert art.date == date(2019, 11, 12)
    assert "short invented teaser" not in art.text  # the teaser is under MIN_TEXT_CHARS
    assert "Entry number 1 in the invented ledger." in art.text
    assert "Entry number 8 in the invented ledger." in art.text
    assert "Example Gazette footer" not in art.text
    assert len(art.text) >= MIN_TEXT_CHARS


def test_opinion_type_maps_to_opinion() -> None:
    # @type given as a list; the /news/ rule would say "other", but the type wins.
    art = adapter().parse("https://gazette.test/news/view", page("opinion_type.html"))
    assert art.genre is Genre.OPINION
    assert art.date == date(2021, 3, 4)


def test_genre_rules_from_url_and_section() -> None:
    a = adapter()
    by_path = a.parse("https://gazette.test/comment/2020/report", page("news_page.html"))
    assert by_path.genre is Genre.OPINION
    # articleSection as a list: the "Letters" item matches.
    by_section = a.parse("https://gazette.test/2018/page", page("section_list.html"))
    assert by_section.genre is Genre.LETTERS
    # The first matching rule wins: /news/ comes after the "Letters" section rule.
    first = a.parse("https://gazette.test/news/page", page("section_list.html"))
    assert first.genre is Genre.LETTERS


def test_news_page_is_other() -> None:
    art = adapter().parse("https://gazette.test/politics/report", page("news_page.html"))
    assert art.genre == NOT_SAMPLED
    assert art.title == "An Invented Report"


def test_time_element_date_fallback() -> None:
    art = adapter().parse("https://gazette.test/comment/t", page("time_only.html"))
    assert art.date == date(2010, 5, 6)
    assert art.title == "Invented Page Title"


def test_missing_date_is_parse_error() -> None:
    with pytest.raises(ParseError, match="date"):
        adapter().parse("https://gazette.test/comment/n", page("no_date.html"))


def test_date_fallbacks_in_order() -> None:
    """``date_fallbacks``: the WebPage datePublished, then the page's first ``<time>``; only
    when the generic places give no date, and only for a source that asks for them."""
    url = "https://gazette.test/comment/n"
    html = page("no_date.html")
    webpage = (
        '<script type="application/ld+json">{"@type": "WebPage", '
        '"datePublished": "2011-06-01T10:00:00+00:00", "dateModified": "2017-10-04"}</script>'
    )
    outside = '<div class="byline"><time datetime="2014-03-11T09:00:00-04:00">x</time></div>'
    with_webpage = html.replace("</head>", webpage + "</head>")
    with_time = html.replace("<main>", outside + "<main>")
    both = with_webpage.replace("<main>", outside + "<main>")
    with pytest.raises(ParseError, match="date"):
        adapter().parse(url, both)  # no fallbacks asked for
    assert adapter(date_fallbacks=["webpage"]).parse(url, with_webpage).date == date(2011, 6, 1)
    assert adapter(date_fallbacks=["time"]).parse(url, with_time).date == date(2014, 3, 11)
    assert adapter(date_fallbacks=["webpage", "time"]).parse(url, both).date == date(2011, 6, 1)
    assert adapter(date_fallbacks=["time", "webpage"]).parse(url, both).date == date(2014, 3, 11)
    with pytest.raises(ParseError, match="date"):
        adapter(date_fallbacks=["webpage"]).parse(url, with_time)
    meta = '<meta property="article:published_time" content="2020-02-02T00:00:00Z">'
    dated = both.replace("</head>", meta + "</head>")
    assert adapter(date_fallbacks=["webpage", "time"]).parse(url, dated).date == date(2020, 2, 2)
    with pytest.raises(ValueError):
        CrawlConfig(date_fallbacks=["sitemap"])  # type: ignore[list-item]


def test_time_fallback_skips_furniture_and_takes_the_selector() -> None:
    """The ``time`` fallback never takes a header, sidebar or related-card date that comes
    before the piece's own; ``time_selector`` names the holder outright."""
    url = "https://gazette.test/comment/n"
    html = page("no_date.html")
    earlier = (
        '<header><time datetime="2026-11-25T08:00:00Z">today</time></header>'
        '<aside><time datetime="2025-01-01">event</time></aside>'
        '<div class="related-card"><time datetime="2024-02-02">other piece</time></div>'
        '<nav><time datetime="2023-03-03">menu</time></nav>'
    )
    own = '<div class="byline"><time datetime="2014-03-11T09:00:00-04:00">x</time></div>'
    later = '<div class="exhibition"><time datetime="2019-05-05">show dates</time></div>'
    both = html.replace("<main>", earlier + own + later + "<main>")
    assert adapter(date_fallbacks=["time"]).parse(url, both).date == date(2014, 3, 11)
    only_furniture = html.replace("<main>", earlier + "<main>")
    with pytest.raises(ParseError, match="date"):
        adapter(date_fallbacks=["time"]).parse(url, only_furniture)
    picked = adapter(date_fallbacks=["time"], time_selector="div.exhibition")
    assert picked.parse(url, both).date == date(2019, 5, 5)
    by_time = adapter(date_fallbacks=["time"], time_selector="div.byline time")
    assert by_time.parse(url, both).date == date(2014, 3, 11)
    missing = adapter(date_fallbacks=["time"], time_selector="div.nothing-here")
    with pytest.raises(ParseError, match="date"):
        missing.parse(url, both)


def test_empty_body_is_parse_error() -> None:
    html = (
        '<html><head><script type="application/ld+json">'
        '{"@type": "NewsArticle", "headline": "Empty", "datePublished": "2020-01-01"}'
        "</script></head><body></body></html>"
    )
    with pytest.raises(ParseError, match="body"):
        adapter().parse("https://gazette.test/comment/e", html)


def write(tmp_path: Path, entries: list[dict]) -> Path:
    p = tmp_path / "sources.yaml"
    p.write_text(yaml.safe_dump(entries), encoding="utf-8")
    return p


def test_crawl_block_loads(tmp_path: Path) -> None:
    crawl = {
        "sitemaps": ["https://example.org/sitemap.xml"],
        "include": ["^/opinion/"],
        "genre_rules": [{"pattern": "^/opinion/", "genre": "opinion"}],
        "min_delay_s": 10,
    }
    (src,) = load_sources(write(tmp_path, [make_source(crawl=crawl)]))
    assert isinstance(src.crawl, CrawlConfig)
    assert src.crawl.genre_rules[0].genre is Genre.OPINION
    assert load_sources(write(tmp_path, [make_source()]))[0].crawl is None


@pytest.mark.parametrize(
    "crawl",
    [
        {"include": ["(unclosed"]},
        {"exclude": ["[bad"]},
        {"url_date_regex": "(?P<year"},
        {"genre_rules": [{"pattern": "*oops", "genre": "opinion"}]},
        {"sitemap_exclude": ["(bad"]},
    ],
)
def test_bad_regex_rejected_at_load(tmp_path: Path, crawl: dict) -> None:
    with pytest.raises(ValueError, match="bad-regex-src"):
        load_sources(write(tmp_path, [make_source(id="bad-regex-src", crawl=crawl)]))


def test_unknown_crawl_key_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="bogus"):
        load_sources(write(tmp_path, [make_source(crawl={"bogus": 1})]))


def test_adapters_for_prefers_handwritten() -> None:
    crawl = CrawlConfig(include=["^/x/"])
    guardian = Source(**make_source(id="gb-guardian-website", country="GB", crawl=crawl))
    generic = Source(**make_source(id="gb-new-paper", country="GB", crawl=crawl))
    plain = Source(**make_source(id="gb-no-crawl", country="GB"))
    out = adapters_for([guardian, generic, plain])
    assert out["gb-guardian-website"] is ADAPTERS["gb-guardian-website"]
    assert isinstance(out["gb-new-paper"], GenericAdapter)
    assert out["gb-new-paper"].source_id == "gb-new-paper"
    assert "gb-no-crawl" not in out
    assert set(ADAPTERS) <= set(out)


def test_existing_registry_still_loads() -> None:
    sources = load_sources(REGISTRY)
    assert len(sources) > 6
    assert set(ADAPTERS) <= set(adapters_for(sources))


def test_registry_crawl_blocks_on_handwritten_sources_keep_their_adapters() -> None:
    sources = load_sources(REGISTRY)
    with_crawl = {s.id for s in sources if s.crawl is not None} & set(ADAPTERS)
    assert with_crawl  # discovery-only crawl: blocks (Task 5, R11)
    out = adapters_for(sources)
    assert all(out[sid] is ADAPTERS[sid] for sid in ADAPTERS)


def test_discover_and_list_candidates(tmp_path: Path) -> None:
    sitemap = (
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        "<url><loc>https://gazette.test/comment/2024/03/05/a</loc></url>"
        "<url><loc>https://gazette.test/news/2024/03/05/b</loc></url>"
        "</urlset>"
    )
    pages = {
        "https://gazette.test/robots.txt": robots("User-agent: *\nDisallow:\n"),
        "https://gazette.test/sitemap.xml": Response(200, sitemap),
    }
    clock = FakeClock()
    transport = FakeTransport(pages, clock)
    fetcher = PoliteFetcher(UA, cache_dir=tmp_path / "http", transport=transport, clock=clock)
    a = adapter(sitemaps=["https://gazette.test/sitemap.xml"], include=["^/comment/"])
    found = list(a.discover(fetcher, date(2024, 1, 1), date(2024, 12, 31)))
    assert found == [
        DiscoveredUrl(
            "https://gazette.test/comment/2024/03/05/a",
            date(2024, 3, 5),
            "url_path",
            DiscoveryMethod.SITEMAP,
        )
    ]
    urls = list(a.list_candidates(fetcher, date(2024, 1, 1), date(2024, 12, 31)))
    assert urls == ["https://gazette.test/comment/2024/03/05/a"]


# -- R6: per-source politeness override ------------------------------------------------


def _delay_run(tmp_path: Path, robots_body: str, raise_to: float | None) -> float:
    clock = FakeClock()
    pages = {
        "https://a.test/robots.txt": robots(robots_body),
        "https://a.test/1": Response(200, FREE_PAGE),
        "https://a.test/2": Response(200, FREE_PAGE),
    }
    transport = FakeTransport(pages, clock)
    fetcher = PoliteFetcher(UA, cache_dir=tmp_path / "http", transport=transport, clock=clock)
    if raise_to is not None:
        fetcher.raise_host_delay("https://a.test/some/page", raise_to)
    fetcher.get("https://a.test/1")
    fetcher.get("https://a.test/2")
    times = dict(zip(transport.calls, transport.request_times, strict=True))
    return times["https://a.test/2"] - times["https://a.test/1"]


def test_raise_host_delay_survives_lower_robots_crawl_delay(tmp_path: Path) -> None:
    assert _delay_run(tmp_path / "a", "User-agent: *\nCrawl-delay: 1\n", 20) >= 20


def test_raise_host_delay_never_lowers(tmp_path: Path) -> None:
    gap = _delay_run(tmp_path / "a", "User-agent: *\nCrawl-delay: 30\n", 10)
    assert gap >= 30
    gap = _delay_run(tmp_path / "b", "User-agent: *\nDisallow:\n", 1)
    assert gap >= 5


def test_raise_host_delay_after_robots_fetched(tmp_path: Path) -> None:
    clock = FakeClock()
    pages = {
        "https://a.test/robots.txt": robots("User-agent: *\nDisallow:\n"),
        "https://a.test/1": Response(200, FREE_PAGE),
        "https://a.test/2": Response(200, FREE_PAGE),
    }
    transport = FakeTransport(pages, clock)
    fetcher = PoliteFetcher(UA, cache_dir=tmp_path / "http", transport=transport, clock=clock)
    fetcher.get("https://a.test/1")
    fetcher.raise_host_delay("https://a.test/", 15)
    fetcher.get("https://a.test/2")
    times = dict(zip(transport.calls, transport.request_times, strict=True))
    assert times["https://a.test/2"] - times["https://a.test/1"] >= 15


def test_apply_politeness_uses_source_host(tmp_path: Path) -> None:
    calls: list[tuple[str, float]] = []

    class Spy:
        def raise_host_delay(self, host_url: str, seconds: float) -> None:
            calls.append((host_url, seconds))

    slow = Source(
        **make_source(id="a-src", url="https://a.test/", crawl=CrawlConfig(min_delay_s=12))
    )
    default = Source(**make_source(id="b-src", url="https://b.test/", crawl=CrawlConfig()))
    plain = Source(**make_source(id="c-src", url="https://c.test/"))
    apply_politeness(Spy(), [slow, default, plain])  # type: ignore[arg-type]
    assert calls == [("https://a.test", 12)]


def test_apply_politeness_covers_sitemap_hosts() -> None:
    calls: list[tuple[str, float]] = []

    class Spy:
        def raise_host_delay(self, host_url: str, seconds: float) -> None:
            calls.append((host_url, seconds))

    crawl = CrawlConfig(
        min_delay_s=9,
        sitemaps=[
            "https://www.a.test/sitemap-1.xml",
            "https://www.a.test/sitemap-2.xml",
            "https://cdn.a.test/news.xml",
            "https://a.test/other.xml",
        ],
    )
    src = Source(**make_source(id="a-src", url="https://a.test/home", crawl=crawl))
    apply_politeness(Spy(), [src])  # type: ignore[arg-type]
    assert calls == [("https://a.test", 9), ("https://www.a.test", 9), ("https://cdn.a.test", 9)]


def test_open_range_matching_its_exclude_rejected_at_load(tmp_path: Path) -> None:
    crawl = {
        "sitemap_ranges": [{"template": "https://example.org/tag-sitemap{n}.xml"}],
        "sitemap_exclude": ["tag-sitemap"],
    }
    with pytest.raises(ValueError, match="endless-src"):
        load_sources(write(tmp_path, [make_source(id="endless-src", crawl=crawl)]))
