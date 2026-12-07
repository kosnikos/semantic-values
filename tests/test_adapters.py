"""Each source adapter against its synthetic fixture pages (tests/fixtures/sampling)."""

import re
from datetime import date
from pathlib import Path

import pytest

from semval.sampling.adapters import (
    ADAPTERS,
    GenericAdapter,
    adapters_for,
    conversation,
    efsyn,
    guardian,
    rizospastis,
    standard,
    tanea,
    tovima,
)
from semval.sampling.adapters.slugger import SluggerOToole
from semval.sampling.article import NOT_SAMPLED, Genre, OutOfScope, ParseError
from semval.sampling.depth import UrlRules
from semval.sampling.listing import DatedListing
from semval.sampling.parsing import soup
from semval.sources import USABLE_ACCESS, Source, is_open, load_sources

FIXTURES = Path(__file__).parent / "fixtures" / "sampling"
REGISTRY = Path(__file__).resolve().parents[1] / "data" / "sources" / "sources.yaml"


def page(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_registry_has_open_usable_entry_for_each_adapter() -> None:
    sources = {s.id: s for s in load_sources(REGISTRY)}
    for sid in ADAPTERS:
        assert is_open(sources[sid]), sid
        assert sources[sid].access in USABLE_ACCESS, sid


def test_tovima_parse() -> None:
    url = "https://www.tovima.gr/2025/03/04/opinions/proto-arthro/"
    art = ADAPTERS["gr-tovima-website"].parse(url, page("tovima_article.html"))
    assert art.title == "Ένας συνθετικός τίτλος"
    assert art.date == date(2025, 3, 4)
    assert art.genre == Genre.OPINION
    # Unclosed <p> tags, the ad box and the "preferred source" link are handled.
    assert art.text.split("\n\n") == [
        "Πρώτη συνθετική παράγραφος για δοκιμή.",
        "Δεύτερη παράγραφος με σύνδεσμο μέσα.",
        "Τρίτη και τελευταία παράγραφος.",
    ]
    assert tovima.genre_of("https://www.tovima.gr/print/stiles/x/y/") == Genre.COLUMNS
    assert tovima.genre_of("https://www.tovima.gr/2025/03/04/politics/x/") == NOT_SAMPLED


def test_tovima_2011_2018_paragraphs_are_bare_divs() -> None:
    url = "https://www.tovima.gr/2013/04/19/opinions/palio/"
    art = ADAPTERS["gr-tovima-website"].parse(url, page("tovima_article_divs.html"))
    assert art.title == "Παλιός συνθετικός τίτλος"
    assert art.date == date(2013, 4, 19)
    assert art.genre == Genre.OPINION
    assert art.text.split(tanea.PARAGRAPH_BREAK) == [
        "Πρώτη συνθετική παράγραφος με έμφαση για δοκιμή.",
        "Δεύτερη παράγραφος με έντονα μέσα.",
        "Τρίτη παράγραφος σε p.",
        "Τέταρτη και τελευταία.",
    ]


def test_tovima_bulk_import_of_2008_11_24_25_is_out_of_scope() -> None:
    # The pre-relaunch archive was imported on 2008-11-24/25: those URLs and pages carry the
    # import date, not the publication date, so they are never sampled or dated.
    adapter = ADAPTERS["gr-tovima-website"]
    html = page("tovima_article.html")
    with pytest.raises(OutOfScope):
        adapter.parse("https://www.tovima.gr/2008/11/25/opinions/proto-arthro/", html)
    imported = html.replace("2025-03-04", "2008-11-24")
    assert "2008-11-24" in imported
    with pytest.raises(OutOfScope):
        adapter.parse("https://www.tovima.gr/2025/03/04/opinions/proto-arthro/", imported)
    # the day after the import is an ordinary date
    later = html.replace("2025-03-04", "2008-11-26")
    url = "https://www.tovima.gr/2008/11/26/opinions/proto-arthro/"
    assert adapter.parse(url, later).date == date(2008, 11, 26)


def test_tovima_listing() -> None:
    assert tovima.page_items(soup(page("tovima_listing.html"))) == [
        ("https://www.tovima.gr/2025/03/04/opinions/proto-arthro/", date(2025, 3, 4)),
        ("https://www.tovima.gr/print/opinions/deytero-arthro/", date(2025, 3, 3)),
    ]
    assert tovima.page_url(1) == "https://www.tovima.gr/category/opinions/"
    assert tovima.page_url(7) == "https://www.tovima.gr/category/opinions/page/7/"


def test_tanea_parse() -> None:
    url = "https://www.tanea.gr/print/2024/06/10/opinions/proti/"
    art = ADAPTERS["gr-tanea-website"].parse(url, page("tanea_article.html"))
    assert art.title == "Συνθετική άποψη"
    assert art.date == date(2024, 6, 10)
    assert art.genre == Genre.OPINION
    assert art.text.split("\n\n") == [
        "Η πρώτη παράγραφος της δοκιμής.",
        "1. Ένα αριθμημένο σημείο.",
        "Ο συγγραφέας είναι φανταστικός.",
    ]


def test_tanea_2011_2018_paragraphs_are_bare_divs() -> None:
    url = "https://www.tanea.gr/2014/01/02/opinions/palia/"
    art = ADAPTERS["gr-tanea-website"].parse(url, page("tanea_article_divs.html"))
    assert art.title == "Παλιά συνθετική άποψη"
    assert art.date == date(2014, 1, 2)
    assert art.genre == Genre.OPINION
    assert art.text.split("\n\n") == [
        "Η πρώτη παράγραφος της δοκιμής.",
        "Έντονο: η δεύτερη παράγραφος.",
        "Μια γραμμή και η επόμενη.",
        "Ο συγγραφέας είναι φανταστικός.",
    ]


def test_tanea_page_with_only_an_ad_slot_is_still_rejected() -> None:
    url = "https://www.tanea.gr/2006/12/02/opinions/epistoles/"
    with pytest.raises(ParseError):
        ADAPTERS["gr-tanea-website"].parse(url, page("tanea_article_empty.html"))


def test_tanea_interviews_section() -> None:
    adapter = ADAPTERS["gr-tanea-website"]
    for url in (
        "https://www.tanea.gr/print/2024/06/10/interviews/proti/",
        "https://www.tanea.gr/2024/06/10/interviews/proti/",
        "https://tanea.gr:443/2024/06/10/interviews/proti/",
    ):
        assert adapter.parse(url, page("tanea_article.html")).genre == Genre.INTERVIEW, url
    assert (
        tanea.genre_of("https://www.tanea.gr/2024/06/10/greece/synenteyksi-typou/") == NOT_SAMPLED
    )


def test_tanea_listing_uses_item_list_only() -> None:
    assert tanea.page_items(soup(page("tanea_listing.html"))) == [
        ("https://www.tanea.gr/print/2024/06/10/opinions/proti/", date(2024, 6, 10)),
        ("https://www.tanea.gr/2024/06/09/opinions/deyteri/", date(2024, 6, 9)),
    ]


def test_efsyn_parse() -> None:
    url = "https://www.efsyn.gr/stiles/1400001/proti-stili/"
    art = ADAPTERS["gr-efsyn-website"].parse(url, page("efsyn_article.html"))
    assert art.title == "Συνθετική στήλη"
    assert art.date == date(2025, 11, 18)
    assert art.genre == Genre.OPINION
    assert art.text.split("\n\n") == [
        "Πρώτη παράγραφος.",
        "Δεύτερη παράγραφος.",
        "Τρίτη παράγραφος μετά τη διαφήμιση.",
    ]
    assert efsyn.genre_of(url, "Η άποψη της ΕφΣυν") == Genre.EDITORIAL
    assert efsyn.genre_of(url, "Στήλες") == Genre.COLUMNS


def test_efsyn_interviews() -> None:
    adapter = ADAPTERS["gr-efsyn-website"]
    html = page("efsyn_article.html").replace('"Απόψεις, Στήλες"', '"Πολιτική, Συνεντεύξεις"')
    # new style: the section names it; old style: the URL does (Efsyn City has no section)
    new = "https://www.efsyn.gr/politiki/1515937/synthetiki-synenteyxi/"
    assert adapter.parse(new, html).genre == Genre.INTERVIEW
    old = "https://www.efsyn.gr/efsyn-city/synenteyxeis/507976_synthetiki/"
    assert efsyn.genre_of(old, "Efsyn City, Τέχνες") == Genre.INTERVIEW
    assert efsyn.genre_of("https://efsyn.gr/politiki/synenteyxeis/99716_x/", "") == Genre.INTERVIEW
    assert efsyn.genre_of("https://www.efsyn.gr/politiki/1515937/x/", "Πολιτική") == NOT_SAMPLED
    # a column stays a column; a section page is no article
    assert efsyn.genre_of("https://www.efsyn.gr/stiles/1400001/x/", "Στήλες, Συνεντεύξεις") == Genre.COLUMNS  # fmt: skip
    assert (
        efsyn.genre_of("https://www.efsyn.gr/politiki/synenteyxeis/", "Συνεντεύξεις") == NOT_SAMPLED
    )


def test_efsyn_listing() -> None:
    assert efsyn.page_items(soup(page("efsyn_listing.html"))) == [
        ("https://www.efsyn.gr/stiles/1400001/proti-stili/", date(2025, 11, 18)),
        ("https://www.efsyn.gr/stiles/1400000/deyteri-stili/", date(2025, 11, 17)),
        ("https://www.efsyn.gr/stiles/apopseis/400001_palia-morfi/", date(2024, 11, 16)),
    ]
    assert efsyn.page_url(3) == "https://www.efsyn.gr/stiles/apopseis/page/3/"


def test_guardian_parse() -> None:
    url = "https://www.theguardian.com/commentisfree/2024/jan/15/why-tests-matter"
    art = ADAPTERS["gb-guardian-website"].parse(url, page("guardian_article.html"))
    assert art.title == "A synthetic view on testing"
    assert art.date == date(2024, 1, 15)
    assert art.genre == Genre.OPINION
    assert art.text.split("\n\n") == [
        "The first synthetic paragraph argues a point.",
        "The second synthetic paragraph – with an entity.",
        "A. Writer is a fictional columnist",
    ]
    editorial = url.replace("why-tests-matter", "the-guardian-view-on-tests")
    assert guardian.genre_of(editorial) == Genre.EDITORIAL


def test_guardian_day_listing() -> None:
    assert guardian.day_url(date(2024, 1, 5)) == (
        "https://www.theguardian.com/commentisfree/2024/jan/05/all"
    )
    assert guardian.day_items(soup(page("guardian_day.html"))) == [
        "https://www.theguardian.com/commentisfree/2024/jan/15/the-guardian-view-on-tests-they-matter",
        "https://www.theguardian.com/commentisfree/2024/jan/15/why-tests-matter",
    ]


def test_standard_parse() -> None:
    url = "https://www.standard.co.uk/comment/tests-should-pass-b1000001.html"
    art = ADAPTERS["gb-evening-standard"].parse(url, page("standard_article.html"))
    assert art.title == "The Standard View: Tests should pass"
    assert art.date == date(2024, 1, 15)
    assert art.genre == Genre.EDITORIAL
    assert art.text.split("\n\n") == [
        "First synthetic leader paragraph.",
        "Second synthetic leader paragraph.",
    ]


def test_standard_sport_interviews() -> None:
    adapter = ADAPTERS["gb-evening-standard"]
    url = "https://www.standard.co.uk/sport/interviews/a-synthetic-interview-9245662.html"
    assert adapter.parse(url, page("standard_article.html")).genre == Genre.INTERVIEW
    assert standard.genre_of("https://standard.co.uk:443/sport/interviews/x-y-9245662.html", "") == Genre.INTERVIEW  # fmt: skip
    # "interview" in a news or culture slug is not a section
    news = "https://www.standard.co.uk/culture/music/x-interview-new-album-b1304345.html"
    assert standard.genre_of(news, "") == NOT_SAMPLED


def test_standard_day_listing() -> None:
    assert standard.day_url(date(2024, 1, 15)) == "https://www.standard.co.uk/archive/2024-01-15"
    assert standard.day_items(soup(page("standard_day.html"))) == [
        "https://www.standard.co.uk/comment/tests-should-pass-b1000001.html",
        "https://www.standard.co.uk/comment/a-column-on-testing-b1000002.html",
    ]


def test_conversation_parse() -> None:
    url = "https://theconversation.com/synthetic-piece-on-testing-296001"
    adapter = ADAPTERS["gb-conversation-uk"]
    art = adapter.parse(url, page("conversation_article.html"))
    assert art.title == "Synthetic academics explain tests"
    assert art.date == date(2025, 11, 18)
    assert art.genre == Genre.OPINION
    assert art.text.split("\n\n") == [
        "An explanatory synthetic paragraph.",
        "A second synthetic paragraph with a source.",
    ]
    other_edition = page("conversation_article.html").replace('content="uk"', 'content="au"')
    with pytest.raises(OutOfScope):
        adapter.parse(url, other_edition)


def test_conversation_listing() -> None:
    assert conversation.page_items(soup(page("conversation_listing.html"))) == [
        ("https://theconversation.com/synthetic-piece-on-testing-296001", date(2025, 11, 17)),
        ("https://theconversation.com/another-synthetic-piece-295999", None),
    ]
    assert conversation.page_url(4) == "https://theconversation.com/uk/politics/articles?page=4"


def _slugger_source() -> Source:
    return next(s for s in load_sources(REGISTRY) if s.id == "gb-slugger-otoole")


def test_slugger_adapter_chosen_for_its_crawl_source() -> None:
    src = _slugger_source()
    assert src.crawl is not None
    assert is_open(src)
    assert src.access in USABLE_ACCESS
    adapter = adapters_for([src])[src.id]
    assert isinstance(adapter, SluggerOToole)
    assert isinstance(adapter, GenericAdapter)  # sitemap discovery comes from crawl:


def test_slugger_parse_takes_the_url_date_not_the_related_posts_date() -> None:
    url = "https://sluggerotoole.com/2007/02/23/an-invented-heading/"
    art = adapters_for([_slugger_source()])["gb-slugger-otoole"].parse(
        url, page("slugger_article.html")
    )
    assert art.title == "An invented heading"
    # The page has no publication date of its own; the only <time> is a related post's.
    assert art.date == date(2007, 2, 23)
    assert art.genre == Genre.OPINION
    paras = art.text.split("\n\n")
    assert len(paras) == 6
    assert paras[0].endswith("First invented paragraph for the test.")
    assert paras[5].endswith("Sixth invented paragraph.")  # body inside a group block kept
    assert "Invented Author writes" not in art.text  # author box dropped
    assert "subscribe" not in art.text.lower()  # email-subscription box dropped
    assert "Type your email" not in art.text


def test_slugger_parse_needs_a_dated_post_url() -> None:
    adapter = adapters_for([_slugger_source()])["gb-slugger-otoole"]
    with pytest.raises(ParseError):
        adapter.parse("https://sluggerotoole.com/about/", page("slugger_article.html"))


RIZO_STORY = "https://www.rizospastis.gr/story.do?id=1000001"


def test_rizospastis_day_listing() -> None:
    assert rizospastis.day_url(date(2008, 3, 5)) == (
        "https://www.rizospastis.gr/columnPage.do?publDate=5/3/2008&columnId=161"
    )
    # only the stories' permalinks on the commentary page: not the promo link in the side bar
    assert rizospastis.day_items(soup(page("rizospastis_day.html"))) == [
        "https://www.rizospastis.gr/story.do?id=1000001",
        "https://www.rizospastis.gr/story.do?id=1000002",
        "https://www.rizospastis.gr/story.do?id=1000003",
    ]


def test_rizospastis_day_without_commentary_page_has_no_items() -> None:
    # a Monday (no issue): the site answers 200 with an error text and no stories
    no_issue = (
        "<html><head><title> ΡΙΖΟΣΠΑΣΤΗΣ </title></head><body>Μη αποδεκτή αίτηση</body></html>"
    )
    assert rizospastis.day_items(soup(no_issue)) == []
    # another page that happens to hold permalinks is not the commentary page
    other = page("rizospastis_day.html").replace("ΑΠΟ ΜΕΡΑ ΣΕ ΜΕΡΑ |", "ΠΟΛΙΤΙΚΗ |")
    assert rizospastis.day_items(soup(other)) == []


def test_rizospastis_is_a_dated_listing() -> None:
    assert isinstance(ADAPTERS["gr-rizospastis-website"], DatedListing)


def test_rizospastis_parse() -> None:
    art = ADAPTERS["gr-rizospastis-website"].parse(RIZO_STORY, page("rizospastis_story.html"))
    assert art.title == "Ένα συνθετικό σχόλιο"
    assert art.date == date(2005, 5, 10)
    assert art.genre == Genre.OPINION
    assert art.text.split("\n\n") == [
        "Πρώτη συνθετική παράγραφος του σχολίου.",
        "Δεύτερη συνθετική παράγραφος.",
    ]


def test_rizospastis_genre_from_the_page_and_column_labels() -> None:
    html = page("rizospastis_story.html")
    adapter = ADAPTERS["gr-rizospastis-website"]
    editorial = html.replace("σχόλιο | ΑΠΟ ΜΕΡΑ", "σχόλιο | Η ΑΠΟΨΗ ΜΑΣ | ΑΠΟ ΜΕΡΑ")
    assert adapter.parse(RIZO_STORY, editorial).genre == Genre.EDITORIAL
    signed = html.replace("σχόλιο | ΑΠΟ ΜΕΡΑ", "σχόλιο | Επωνύμως | ΑΠΟ ΜΕΡΑ")
    assert adapter.parse(RIZO_STORY, signed).genre == Genre.COLUMNS
    news = html.replace("ΑΠΟ ΜΕΡΑ ΣΕ ΜΕΡΑ", "ΠΟΛΙΤΙΚΗ")
    assert adapter.parse(RIZO_STORY, news).genre == NOT_SAMPLED
    # a headline that names the commentary page does not make a news story opinion
    headline = news.replace("Ένα συνθετικό σχόλιο |", "Από μέρα σε μέρα |")
    assert adapter.parse(RIZO_STORY, headline).genre == NOT_SAMPLED


def test_rizospastis_greek_dates() -> None:
    assert rizospastis.greek_date("Σάββατο 15 Μάρτη 2008") == date(2008, 3, 15)
    assert rizospastis.greek_date("Κυριακή 1 Γενάρη 2006") == date(2006, 1, 1)
    assert rizospastis.greek_date("Πέμπτη 4 Μαΐου 2006") == date(2006, 5, 4)
    assert rizospastis.greek_date("Τετάρτη 9 Νοέμβρη 2011") == date(2011, 11, 9)
    assert rizospastis.greek_date("Σελίδα 5") is None


def test_rizospastis_parse_needs_a_story_body() -> None:
    with pytest.raises(ParseError):
        ADAPTERS["gr-rizospastis-website"].parse(RIZO_STORY, "<html><title>x</title></html>")


def test_rizospastis_row_lets_depth_count_its_day_listing() -> None:
    src = next(s for s in load_sources(REGISTRY) if s.id == "gr-rizospastis-website")
    assert src.crawl is not None and not src.crawl.sitemaps and not src.crawl.archive_prefixes
    adapter = adapters_for([src])[src.id]
    assert isinstance(adapter, rizospastis.Rizospastis)  # the hand-written adapter wins
    rules = UrlRules(src.crawl)
    for url in rizospastis.day_items(soup(page("rizospastis_day.html"))):
        assert rules.classify(url) == (True, True)


# -- old URL shapes and archive-only sources (Task 8f) ------------------------------------------

OLD_TOVIMA = "http://www.tovima.gr/print_article.php?e=B&f=15254&m=A04&aa=2"
OLD_TANEA = "http://www.tanea.gr/default.asp?pid=10&la=1&ct=13&artid=4559251"
OLD_ENET = "http://archive.enet.gr/online/online_text/c=113,dt=19.07.2008,id=81736448,95918208"
NEW_ENET = "http://www.enet.gr/?i=news.el.article&id=123456"
THREE = ["Δεύτερη συνθετική παράγραφος.", "Τρίτη και τελευταία παράγραφος."]


def test_tovima_old_print_article_page() -> None:
    adapter = ADAPTERS["gr-tovima-website"]
    html = page("tovima_old_article.html")
    art = adapter.parse(OLD_TOVIMA, html)
    assert art.title == "Ένας συνθετικός τίτλος"
    assert art.date == date(2008, 1, 6)  # the issue line
    assert art.genre == Genre.OPINION  # the section in the <title>
    assert art.text.split("\n\n") == [
        "Πρώτη συνθετική παράγραφος για δοκιμή σε δύο γραμμές.",
        *THREE,
    ]
    # the same layout on the old dolnet host; other sections by title, the vignette as fallback
    dolnet = OLD_TOVIMA.replace("www.tovima.gr", "tovima.dolnet.gr")
    assert adapter.parse(dolnet, html).genre == Genre.OPINION
    editorial = html.replace("onLine - ΓΝΩΜΕΣ", "onLine - ΚΥΡΙΟ ΑΡΘΡΟ")
    assert adapter.parse(OLD_TOVIMA, editorial).genre == Genre.EDITORIAL
    news = html.replace("onLine - ΓΝΩΜΕΣ", "onLine - ΠΟΛΙΤΙΚΑ")
    assert adapter.parse(OLD_TOVIMA, news).genre == Genre.OPINION  # the opinion vignette
    news = news.replace("/vignettes/opinion.gif", "/vignettes/politics.gif")
    assert adapter.parse(OLD_TOVIMA, news).genre == NOT_SAMPLED


def test_tanea_old_default_asp_page() -> None:
    adapter = ADAPTERS["gr-tanea-website"]
    art = adapter.parse(OLD_TANEA, page("tanea_old_article.html"))
    assert art.title == "Ένας συνθετικός τίτλος"
    assert art.date == date(2010, 2, 6)
    assert art.genre == Genre.OPINION
    # the byline paragraph and the side column are left out
    assert art.text.split("\n\n") == ["Πρώτη συνθετική παράγραφος για δοκιμή.",
                                      "Δεύτερη παράγραφος.", THREE[1]]  # fmt: skip
    for url, genre in (
        ("http://www.tanea.gr/default.asp?pid=2&artId=4559333&ct=13", Genre.OPINION),
        ("http://www.tanea.gr:80/default.asp?pid=2&ct=13&artid=1", Genre.OPINION),
        ("http://www.tanea.gr/default.asp?pid=2&artid=4559220&ct=2", NOT_SAMPLED),
        ("http://www.tanea.gr/default.asp?pid=96&ct=13&artid=4559251", NOT_SAMPLED),  # print
        ("http://www.tanea.gr/default.asp?pid=10&ct=13", NOT_SAMPLED),  # the section page
    ):
        assert tanea.genre_of(url) == genre, url


def test_eleftherotypia_old_archive_page() -> None:
    from semval.sampling.adapters import eleftherotypia

    adapter = ADAPTERS["gr-eleftherotypia"]
    html = page("eleftherotypia_old_article.html")
    art = adapter.parse(OLD_ENET, html)
    assert art.title == "Ένας συνθετικός τίτλος"
    assert art.date == date(2008, 7, 19)
    assert art.genre == Genre.COLUMNS  # current item of the day's "ΣΤΗΛΕΣ" list
    assert art.text.split("\n\n") == ["Πρώτη συνθετική παράγραφος για δοκιμή.",
                                      "Δεύτερη παράγραφος με πλάγια.", THREE[1]]  # fmt: skip
    # undated URL (the live site of the time): the issue line dates it
    undated = "http://www.enet.gr/online/online_text/c=113,id=81736448"
    assert adapter.parse(undated, html).date == date(2008, 7, 19)
    opinion = html.replace("<div id=sz12b>Συνθετική στήλη", "<div id=sz12b>Απόψεις")
    assert adapter.parse(OLD_ENET, opinion).genre == Genre.OPINION
    news = html.replace("<div id=sz12b>Συνθετική στήλη", "<div id=sz12b>Ρεπορτάζ")
    assert adapter.parse(OLD_ENET, news.replace("class=ynd", "class=wnd")).genre == NOT_SAMPLED
    with pytest.raises(ParseError):  # a section index: no article title
        adapter.parse(OLD_ENET, html.replace("id=sz20b", "id=sz20x"))
    assert eleftherotypia.rubric_genre("Επιστολές") == Genre.LETTERS
    assert eleftherotypia.rubric_genre("ΣΥΝΕΝΤΕΥΞΗ") == Genre.INTERVIEW
    assert eleftherotypia.rubric_genre("Κύριο άρθρο") == Genre.EDITORIAL
    assert eleftherotypia.rubric_genre("Πολιτική") == NOT_SAMPLED
    assert list(adapter.list_candidates(None, date(2008, 1, 1), date(2008, 12, 31))) == []


def test_eleftherotypia_new_site_page() -> None:
    adapter = ADAPTERS["gr-eleftherotypia"]
    html = page("eleftherotypia_new_article.html")
    art = adapter.parse(NEW_ENET, html)
    assert art.title == "Ένας συνθετικός τίτλος"
    assert art.date == date(2014, 11, 21)
    # the category name (synthetic: no real opinion page of this layout was seen)
    assert art.genre == Genre.OPINION
    assert art.text.split("\n\n") == ["Πρώτη συνθετική παράγραφος. Σε δεύτερη γραμμή.", *THREE]
    news = html.replace(">Απόψεις</a>", ">Πολιτική</a>")
    assert adapter.parse(NEW_ENET, news).genre == NOT_SAMPLED


INTERVIEW_URLS = {
    "gr-tanea-website": (
        "https://www.tanea.gr/print/2026/09/12/interviews/x/",
        "https://www.tanea.gr/2026/08/21/interviews/x/",
    ),
    "gr-efsyn-website": (
        "https://www.efsyn.gr/politiki/synenteyxeis/513051_x/",
        "https://www.efsyn.gr/tehnes/efsyn-city/synenteyxeis/253189_x/",
    ),
    "gr-ot": ("https://www.ot.gr/2021/05/18/plus/interviews/x/",),
    "gr-liberal": ("https://www.liberal.gr/synenteyxeis/g-balinakis",),
    "gr-eleftherostypos": ("https://www.eleftherostypos.gr/synentefxeis/44175-x",),
    "gr-capital": ("https://www.capital.gr/sunenteuxi/4004723/x/",),
    "gb-evening-standard": ("https://www.standard.co.uk/sport/interviews/x-9245662.html",),
}


@pytest.mark.parametrize("sid", sorted(INTERVIEW_URLS))
def test_registry_interview_sections(sid: str) -> None:
    """Task 8g: each source's interview section is a candidate in the pool's genres."""
    crawl = {s.id: s for s in load_sources(REGISTRY)}[sid].crawl
    assert crawl is not None
    rules = UrlRules(crawl)
    for url in INTERVIEW_URLS[sid]:
        assert rules.classify(url) == (True, True), url
        path = crawl.rule_target(url)
        assert next(r.genre for r in crawl.genre_rules if re.search(r.pattern, path)) == Genre.INTERVIEW  # fmt: skip


@pytest.mark.parametrize(
    ("sid", "sections", "genre"),
    [
        ("gb-conservativehome", ["Highlights", "Interviews", "ToryDiary"], Genre.INTERVIEW),
        ("gb-conservativehome", ["Highlights", "ToryDiary"], Genre.OPINION),
        ("gb-left-foot-forward", ["Interviews", "Left Foot Forward"], Genre.INTERVIEW),
        ("gb-left-foot-forward", ["General Election", "News"], NOT_SAMPLED),
    ],
)
def test_registry_interview_categories(sid: str, sections: list[str], genre: object) -> None:
    """Task 8g: WordPress sources whose interview category is in the JSON-LD articleSection."""
    src = {s.id: s for s in load_sources(REGISTRY)}[sid]
    assert src.crawl is not None
    adapter = GenericAdapter(src, src.crawl)
    url = "https://example.org/2024/04/23/a-post/"
    assert adapter.genre(url, {"articleSection": sections}, soup("<html></html>")) == genre


def test_registry_rules_for_old_greek_url_shapes() -> None:
    from semval.sampling.discovery.sitemaps import _path_date

    sources = {s.id: s for s in load_sources(REGISTRY)}
    tovima, tanea_rules = UrlRules(sources["gr-tovima-website"].crawl), UrlRules(sources["gr-tanea-website"].crawl)  # fmt: skip
    assert tovima.classify(OLD_TOVIMA) == (True, None) and tovima.from_page(OLD_TOVIMA)
    assert tovima.classify("http://www.tovima.gr/print_article.php?e=B&f=15254") == (False, False)
    assert tovima.classify("https://www.tovima.gr/2025/03/04/opinions/x/") == (True, True)
    assert tanea_rules.classify(OLD_TANEA) == (True, True)
    assert tanea_rules.classify("http://www.tanea.gr/default.asp?pid=2&artId=1&ct=13") == (True, True)  # fmt: skip
    assert tanea_rules.classify("http://www.tanea.gr/default.asp?pid=2&artid=1&ct=2")[0] is False
    assert tanea_rules.classify("http://www.tanea.gr/default.asp?pid=96&ct=13&artid=1")[0] is False
    assert tanea_rules.classify("https://www.tanea.gr/2026/11/17/opinions/x/") == (True, True)

    enet = sources["gr-eleftherotypia"]
    assert is_open(enet) and enet.access in USABLE_ACCESS
    assert enet.crawl.archive_only and enet.crawl.opaque_urls
    rules = UrlRules(enet.crawl)
    for url in (OLD_ENET, NEW_ENET, "http://www.enet.gr/online/online_text/c=110,id=35104676"):
        assert rules.classify(url)[0], url
    for url in ("http://www.enet.gr/?i=news.el.politikh&id=1",
                "http://archive.enet.gr/online/online_text/c=110"):  # fmt: skip
        assert not rules.classify(url)[0], url
    regex = re.compile(enet.crawl.url_date_regex)
    assert _path_date(enet.crawl.rule_target(OLD_ENET), regex) == date(2008, 7, 19)


def test_old_shapes_with_or_without_www_and_port() -> None:
    tovima_adapter, tanea_adapter = ADAPTERS["gr-tovima-website"], ADAPTERS["gr-tanea-website"]
    tv, tn = page("tovima_old_article.html"), page("tanea_old_article.html")
    for host in ("tovima.gr", "tovima.gr:80", "www.tovima.gr:80", "tovima.dolnet.gr:80"):
        url = OLD_TOVIMA.replace("www.tovima.gr", host)
        assert tovima_adapter.parse(url, tv).genre == Genre.OPINION, url
    for host in ("tanea.gr", "tanea.gr:80", "www.tanea.gr:80"):
        url = OLD_TANEA.replace("www.tanea.gr", host)
        assert tanea.genre_of(url) == Genre.OPINION, url
        assert tanea_adapter.parse(url, tn).date == date(2010, 2, 6), url
    # new-site URLs as archives give them (http, no www) keep their section genre too
    assert tovima.genre_of("http://tovima.gr/print/opinions/x/") == Genre.OPINION
    assert tanea.genre_of("http://tanea.gr:80/2010/02/06/opinions/x/") == Genre.OPINION


def test_tanea_old_genre_agrees_with_the_registry_rules_on_escaped_ampersands() -> None:
    rules = UrlRules({s.id: s for s in load_sources(REGISTRY)}["gr-tanea-website"].crawl)
    for url in (
        OLD_TANEA.replace("&", "&amp;"),
        "http://www.tanea.gr/default.asp?pid=2&amp;ct=13&amp;artId=7",
    ):
        assert tanea.genre_of(url) == Genre.OPINION, url
        assert rules.classify(url) == (True, True), url
    for url in ("http://www.tanea.gr/default.asp?pid=2&amp;ct=2&amp;artid=7",
                "http://www.tanea.gr/default.asp?pid=96&amp;ct=13&amp;artid=7"):  # fmt: skip
        assert tanea.genre_of(url) == NOT_SAMPLED, url
        assert rules.classify(url)[0] is False, url


def test_eleftherotypia_new_site_category_is_the_articles_own() -> None:
    adapter = ADAPTERS["gr-eleftherotypia"]
    html = page("eleftherotypia_new_article.html")
    assert html.index("c=epistoles") < html.index("Στην κατηγορία")  # a menu comes first
    assert adapter.parse(NEW_ENET, html).genre == Genre.OPINION  # not the menu's "Επιστολές"
    no_label = html.replace("Στην κατηγορία", "Σχετικά")
    assert adapter.parse(NEW_ENET, no_label).genre == NOT_SAMPLED  # never the first menu link
