"""The in.gr adapter against synthetic fixture pages, and its registry row. No network."""

from datetime import date

import pytest

from semval.sampling.adapters import ADAPTERS, CONFIGURED, GenericAdapter, adapters_for
from semval.sampling.adapters.ingr import InGr, Section, page_items
from semval.sampling.article import NOT_SAMPLED, Genre, ParseError
from semval.sampling.depth import UrlRules
from semval.sampling.listing import DatedListing, PagedListing, PagedSections
from semval.sampling.parsing import soup
from semval.sources import USABLE_ACCESS, Source, is_open, load_sources
from test_adapters import REGISTRY, page

SID = "gr-in-gr"


def registry_source() -> Source:
    return next(s for s in load_sources(REGISTRY) if s.id == SID)


def adapter() -> InGr:
    found = adapters_for([registry_source()])[SID]
    assert isinstance(found, InGr)
    return found


def test_registry_row_is_open_usable_and_configured() -> None:
    src = registry_source()
    assert is_open(src) and src.access in USABLE_ACCESS
    assert src.crawl is not None and src.crawl.min_delay_s == 5
    assert src.crawl.sitemaps == [] and src.crawl.archive_prefixes == []
    assert src.year_start == 2005
    assert CONFIGURED[SID] is InGr and SID not in ADAPTERS


def test_is_paged_sections() -> None:
    ingr = adapter()
    assert isinstance(ingr, GenericAdapter) and isinstance(ingr, PagedSections)
    assert not isinstance(ingr, DatedListing)
    sections = ingr.paged_listings()
    assert all(isinstance(s, PagedListing) for s in sections)
    assert [s.page_url(1) for s in sections] == [
        "https://www.in.gr/apopsi/",
        "https://www.in.gr/interviews/",
    ]
    assert Section("/apopsi/").page_url(2) == "https://www.in.gr/apopsi/page/2/"
    assert Section("/interviews/").page_url(110) == "https://www.in.gr/interviews/page/110/"


def test_listing_items() -> None:
    items = page_items(soup(page("ingr_listing.html")))
    assert items == [  # ListItem rows with a dated URL, each once; the page's own row left out
        ("https://www.in.gr/2026/11/25/editorial/synthetiko-kyrio-arthro/", date(2026, 11, 25)),
        ("https://www.in.gr/2026/11/24/apopsi/synthetiki-apopsi/", date(2026, 11, 24)),
        (
            "https://www.in.gr/2026/11/23/life/culture-live/synthetiki-synenteyxi/",
            date(2026, 11, 23),
        ),
        (
            "https://www.in.gr/2014/06/23/interviews/palia-synthetiki-synenteyxi/",
            date(2014, 6, 23),
        ),
        ("https://www.in.gr/2005/06/02/apopsi/palia-synthetiki-apopsi/", date(2005, 6, 2)),
    ]
    assert page_items(soup("<html><body><a href='/2026/11/24/apopsi/x/'>x</a></body></html>")) == []


def test_genres_from_the_path() -> None:
    ingr = adapter()
    rules = UrlRules(registry_source().crawl)
    cases = {
        "https://www.in.gr/2026/11/25/editorial/x/": Genre.EDITORIAL,
        "https://www.in.gr/2026/11/24/apopsi/x/": Genre.OPINION,
        "https://www.in.gr/2005/06/02/apopsi/x/": Genre.OPINION,
        "https://www.in.gr/2014/06/23/interviews/x/": Genre.INTERVIEW,
        "https://in.gr/2026/11/24/apopsi/x/": Genre.OPINION,
        "https://www.in.gr:443/2026/11/24/apopsi/x/": Genre.OPINION,
        # an interview filed under a news section: the URL cannot tell it from news
        "https://www.in.gr/2026/11/23/life/culture-live/x/": NOT_SAMPLED,
        "https://www.in.gr/2026/11/26/greece/x/": NOT_SAMPLED,
        "https://www.in.gr/2026/11/23/inbox/x/": NOT_SAMPLED,  # sports news
        "https://www.in.gr/apopsi/": NOT_SAMPLED,  # the listing itself
        "https://www.other.gr/2026/11/24/apopsi/x/": NOT_SAMPLED,
    }
    for url, genre in cases.items():
        assert ingr.genre_of(url) == genre, url
        if "other.gr" not in url:  # depth's URL rules say the same
            assert rules.classify(url)[1] is (genre != NOT_SAMPLED), url


def test_parse() -> None:
    url = "https://www.in.gr/2020/07/16/apopsi/mia-synthetiki-apopsi/"
    art = adapter().parse(url, page("ingr_article.html"))
    assert art.title == "Μια συνθετική άποψη"
    assert art.date == date(2020, 7, 16)  # the JSON-LD local date
    assert art.genre == Genre.OPINION
    assert art.text.split("\n\n") == [  # the Google widget and ad units dropped
        "Πρώτη συνθετική παράγραφος της άποψης.",
        "Δεύτερη συνθετική παράγραφος.",
        "Ένα συνθετικό απόσπασμα.",
        "Τρίτη συνθετική παράγραφος.",
    ]
    talk = "https://www.in.gr/2014/06/23/interviews/x/"
    assert adapter().parse(talk, page("ingr_article.html")).genre == Genre.INTERVIEW


def test_parse_date_falls_back_to_the_url() -> None:
    html = page("ingr_article.html").replace('"datePublished"', '"dateX"')
    url = "https://www.in.gr/2020/07/15/apopsi/x/"
    assert adapter().parse(url, html).date == date(2020, 7, 15)
    with pytest.raises(ParseError):
        adapter().parse("https://www.in.gr/apopsi/x/", html)
    with pytest.raises(ParseError):  # no article body
        adapter().parse(url, html.replace("inner-main-article", "other"))
