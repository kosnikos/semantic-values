"""The Greek lifestyle/magazine adapters (LiFO, Protagon) against synthetic fixture pages,
and their registry rows. No network."""

from datetime import date

from semval.sampling.adapters import ADAPTERS, CONFIGURED, GenericAdapter, adapters_for
from semval.sampling.adapters.lifo import LiFO, Section, page_items
from semval.sampling.adapters.protagon import Protagon
from semval.sampling.article import NOT_SAMPLED, Genre, ParseError
from semval.sampling.depth import UrlRules
from semval.sampling.listing import DatedListing, PagedListing, PagedSections
from semval.sampling.parsing import greek_date, soup
from semval.sources import USABLE_ACCESS, Source, is_open, load_sources
from test_adapters import REGISTRY, page


def registry_source(sid: str) -> Source:
    return next(s for s in load_sources(REGISTRY) if s.id == sid)


def adapter(sid: str):
    return adapters_for([registry_source(sid)])[sid]


def test_registry_rows_are_open_usable_and_configured() -> None:
    for sid in ("gr-lifo", "gr-protagon"):
        src = registry_source(sid)
        assert is_open(src) and src.access in USABLE_ACCESS, sid
        assert src.crawl is not None and src.crawl.min_delay_s == 5, sid
    assert registry_source("gr-lifo").year_start == 2008
    assert registry_source("gr-protagon").year_start == 2009
    assert registry_source("gr-athensvoice").crawl is None  # not discoverable (see notes)
    for cls in (LiFO, Protagon):
        assert CONFIGURED[cls.source_id] is cls and cls.source_id not in ADAPTERS


# -- LiFO -------------------------------------------------------------------------------------


def test_lifo_is_paged_sections() -> None:
    lifo = adapter("gr-lifo")
    assert isinstance(lifo, LiFO) and isinstance(lifo, GenericAdapter)
    assert isinstance(lifo, PagedSections)
    assert not isinstance(lifo, DatedListing)
    sections = lifo.paged_listings()
    assert all(isinstance(s, PagedListing) for s in sections)
    assert [s.page_url(1) for s in sections] == [
        "https://www.lifo.gr/apopseis",
        "https://www.lifo.gr/prosopa/synenteyjeis",
    ]
    assert Section("/apopseis").page_url(2) == "https://www.lifo.gr/apopseis?page=1"
    assert Section("/apopseis").page_url(432) == "https://www.lifo.gr/apopseis?page=431"


def test_lifo_listing_items() -> None:
    items = page_items(soup(page("lifo_listing.html")))
    assert items == [  # cards with a date, each URL once; the side box (no date) left out
        ("https://www.lifo.gr/stiles/daily/mia-synthetiki-stili", date(2026, 11, 24)),
        ("https://www.lifo.gr/stiles/ti-diavazoume-simera/synthetiki-lista", date(2026, 11, 23)),
        ("https://www.lifo.gr/lifoland/epistoles/synthetiko-gramma", date(2026, 11, 22)),
        ("https://www.lifo.gr/prosopa/synenteyjeis/synthetiki-synenteyxi", date(2026, 11, 20)),
        ("https://www.lifo.gr/stiles/palia-synthetiki-stili", date(2008, 4, 3)),
    ]
    assert page_items(soup("<html><body><article><a href='/x'>x</a></article></body></html>")) == []


def test_lifo_genres_from_the_path() -> None:
    lifo = adapter("gr-lifo")
    rules = UrlRules(registry_source("gr-lifo").crawl)
    cases = {
        "https://www.lifo.gr/stiles/daily/x": Genre.COLUMNS,
        "https://www.lifo.gr/stiles/old-slug": Genre.COLUMNS,
        "https://www.lifo.gr/lifoland/epistoles/x": Genre.LETTERS,
        "https://www.lifo.gr/apopseis/epistoles/x": Genre.LETTERS,
        "https://www.lifo.gr/apopseis/idees/x": Genre.OPINION,
        "https://www.lifo.gr/blogs/imerologio/x": Genre.OPINION,
        "https://www.lifo.gr/guest-editors/x": Genre.OPINION,
        "https://www.lifo.gr/prosopa/synenteyjeis/x": Genre.INTERVIEW,
        "https://www.lifo.gr/stiles/ti-diavazoume-simera/x": NOT_SAMPLED,
        "https://www.lifo.gr/culture/vivlio/x": NOT_SAMPLED,  # a book review
        "https://www.lifo.gr/now/greece/x": NOT_SAMPLED,
        "https://www.lifo.gr/recipes/x": NOT_SAMPLED,
        "https://www.other.gr/stiles/x": NOT_SAMPLED,
    }
    for url, genre in cases.items():
        assert lifo.genre_of(url) == genre, url
        if "other.gr" not in url:  # depth's URL rules say the same
            assert rules.classify(url)[1] is (genre != NOT_SAMPLED), url


def test_lifo_parse() -> None:
    url = "https://www.lifo.gr/stiles/palia-synthetiki-stili"
    art = adapter("gr-lifo").parse(url, page("lifo_article.html"))
    assert art.title == "Μια συνθετική στήλη"
    assert art.date == date(2008, 4, 3)
    assert art.genre == Genre.COLUMNS
    assert art.text.split("\n\n") == [
        "Πρώτη συνθετική παράγραφος της στήλης.",
        "Ένα συνθετικό απόσπασμα.",
        "Απόσπασμα με παράγραφο μέσα.",
        "Δεύτερη συνθετική παράγραφος.",
    ]
    talk = "https://www.lifo.gr/prosopa/synenteyjeis/x"
    assert adapter("gr-lifo").parse(talk, page("lifo_article.html")).genre == Genre.INTERVIEW
    no_date = page("lifo_article.html").replace('"datePublished"', '"dateX"')
    try:
        adapter("gr-lifo").parse(url, no_date)
    except ParseError:
        pass
    else:
        raise AssertionError("a page with no date must not parse")


# -- Protagon ---------------------------------------------------------------------------------


def test_protagon_is_configured_sitemap_adapter() -> None:
    protagon = adapter("gr-protagon")
    assert isinstance(protagon, Protagon) and isinstance(protagon, GenericAdapter)
    assert not isinstance(protagon, PagedListing | PagedSections | DatedListing)


def test_protagon_parse_takes_the_header_date() -> None:
    url = "https://www.protagon.gr/apopseis/mia-synthetiki-apopsi-44300000001"
    art = adapter("gr-protagon").parse(url, page("protagon_article.html"))
    assert art.title == "Μια συνθετική άποψη"
    assert art.date == date(2019, 4, 27)  # the header's local date, not the UTC JSON-LD date
    assert art.genre == Genre.OPINION
    assert art.text.split("\n\n") == [
        "Πρώτη συνθετική παράγραφος της άποψης.",
        "Δεύτερη συνθετική παράγραφος.",
        "Τρίτη συνθετική παράγραφος.",
    ]  # ad slots and the closing "follow on Google" lines dropped
    # no header date: the Yoast WebPage datePublished; neither: no date, a parse error
    html = page("protagon_article.html").replace("27 Απριλίου 2019, 00:55", "")
    assert adapter("gr-protagon").parse(url, html).date == date(2019, 4, 26)
    html = html.replace('"datePublished"', '"dateX"')
    try:
        adapter("gr-protagon").parse(url, html)
    except ParseError:
        pass
    else:
        raise AssertionError("a page with no date must not parse")


def test_protagon_genres_from_the_path() -> None:
    protagon = adapter("gr-protagon")
    rules = UrlRules(registry_source("gr-protagon").crawl)
    html = page("protagon_article.html")
    cases = {
        "https://www.protagon.gr/apopseis/slug-44343474758": Genre.OPINION,
        "https://www.protagon.gr/apopseis/blogs/slug-137000000": Genre.OPINION,
        "https://www.protagon.gr/apopseis/editorial/slug-44341827232": Genre.OPINION,
        "https://www.protagon.gr/anagnwstes/slug-44341827209": Genre.LETTERS,
        "https://www.protagon.gr/apopseis/17-11-2026-44343475391": NOT_SAMPLED,  # cartoon
        "https://www.protagon.gr/apopseis/sketch/28-04-2019-44341826130": NOT_SAMPLED,
        "https://www.protagon.gr/epikairotita/ellada/slug-1": NOT_SAMPLED,
    }
    for url, genre in cases.items():
        assert protagon.parse(url, html).genre == genre, url
        _, opinion = rules.classify(url)
        assert opinion is (genre != NOT_SAMPLED), url


def test_greek_date_with_genitive_months() -> None:
    assert greek_date("16 Νοεμβρίου 2026, 13:15") == date(2026, 11, 16)
    assert greek_date("1 Σεπτεμβρίου 2009, 14:44") == date(2009, 9, 1)
    assert greek_date("Νοέμβριος 2026") is None
