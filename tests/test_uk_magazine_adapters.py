"""The UK magazine adapters (Task 8e) against synthetic fixture pages, with crawl configs
written here (the registry rows are checked in ``test_uk_magazine_sources``). No network."""

from datetime import date

import pytest

from conftest import make_source
from semval.sampling.adapters import CONFIGURED, GenericAdapter
from semval.sampling.adapters.ekklesia import Ekklesia
from semval.sampling.adapters.lwlies import LittleWhiteLies
from semval.sampling.adapters.newhumanist import NewHumanist, article_types
from semval.sampling.adapters.premier import PremierChristianity, rfc822_date
from semval.sampling.article import NOT_SAMPLED, Genre, ParseError
from semval.sampling.crawl_config import CrawlConfig, GenreRule
from semval.sampling.fetch import paywall_marked
from semval.sampling.parsing import soup
from semval.sources import Source
from test_adapters import page


def source(sid: str, url: str) -> Source:
    return Source(**make_source(id=sid, country="GB", url=url, languages=["en"]))


def rules(*pairs: tuple[str, Genre | str]) -> list[GenreRule]:
    return [GenreRule(pattern=p, genre=g) for p, g in pairs]  # type: ignore[arg-type]


# -- New Humanist -----------------------------------------------------------------------------

NH_RULES = rules(
    (r"^article_type-(book|film|art-review|tv-review|theatre-review|podcast)$", NOT_SAMPLED),
    (r"^/articles/(book|film|tv|theatre|art)-review-", NOT_SAMPLED),
    (r"^article_type-qanda$", Genre.INTERVIEW),
    (r"^/(articles|\d{4}/\d\d/\d\d)/", Genre.OPINION),
)


def new_humanist() -> NewHumanist:
    config = CrawlConfig(genre_rules=NH_RULES, opaque_urls=True)
    return NewHumanist(source("gb-new-humanist", "https://newhumanist.org.uk/"), config)


def typed(article_type: str | None) -> str:
    """The fixture page with the piece's article_type class set (or none)."""
    extra = f" article_type-{article_type}" if article_type else ""
    return page("newhumanist_article.html").replace("subject-culture", f"subject-culture{extra}")


def test_new_humanist_is_configured() -> None:
    assert CONFIGURED["gb-new-humanist"] is NewHumanist
    assert isinstance(new_humanist(), GenericAdapter)


def test_new_humanist_parse() -> None:
    url = "https://newhumanist.org.uk/articles/an-invented-essay/"
    art = new_humanist().parse(url, page("newhumanist_article.html"))
    assert art.title == "An invented essay"
    assert art.date == date(2007, 5, 31)
    assert art.genre == Genre.OPINION  # no type: a feature or essay
    assert "Invented paragraph number 1" in art.text
    assert "Invented paragraph number 8" in art.text
    assert "All content invented" not in art.text  # the footer


def test_new_humanist_genre_from_the_article_type() -> None:
    nh = new_humanist()
    url = "https://newhumanist.org.uk/articles/an-invented-piece/"
    cases = {
        None: Genre.OPINION,
        "opinion": Genre.OPINION,
        "qanda": Genre.INTERVIEW,
        "book": NOT_SAMPLED,
        "film": NOT_SAMPLED,
        "theatre-review": NOT_SAMPLED,
        "podcast": NOT_SAMPLED,
    }
    for kind, genre in cases.items():
        assert nh.parse(url, typed(kind)).genre == genre, kind
    assert article_types(soup(typed("qanda"))) == ["article_type-qanda"]
    blog = "https://newhumanist.org.uk/2013/04/04/an-invented-post/"
    assert nh.parse(blog, typed(None)).genre == Genre.OPINION
    old_review = "https://newhumanist.org.uk/articles/book-review-an-invented-book/"
    assert nh.parse(old_review, typed(None)).genre == NOT_SAMPLED  # untyped, named a review
    assert nh.parse("https://newhumanist.org.uk/about/", typed(None)).genre == NOT_SAMPLED


# -- Ekklesia ---------------------------------------------------------------------------------

EK_RULES = rules(
    (r"^/blog/", Genre.OPINION),
    (r"^(Ekklesia )?[Cc]ommentar(y|ies)$", Genre.OPINION),
)


def ekklesia() -> Ekklesia:
    config = CrawlConfig(genre_rules=EK_RULES)
    return Ekklesia(source("gb-ekklesia", "https://www.ekklesia.co.uk/"), config)


def test_ekklesia_is_configured() -> None:
    assert CONFIGURED["gb-ekklesia"] is Ekklesia
    assert isinstance(ekklesia(), GenericAdapter)


def test_ekklesia_blog_dated_by_the_webpage_object() -> None:
    url = "https://www.ekklesia.co.uk/blog/an-invented-commentary/"
    html = page("ekklesia_blog.html")
    art = ekklesia().parse(url, html)
    assert art.title == "An invented commentary"
    assert art.date == date(2012, 12, 3)  # WebPage datePublished, not dateModified
    assert art.genre == Genre.OPINION
    assert "Invented paragraph number 1" in art.text
    assert "Invented site footer" not in art.text
    # an article date wins over the WebPage one; with neither, a parse error
    meta = '<meta property="article:published_time" content="2021-05-12T05:08:07+00:00">'
    assert ekklesia().parse(url, html.replace("<head>", "<head>" + meta)).date == date(2021, 5, 12)
    with pytest.raises(ParseError):
        ekklesia().parse(url, html.replace('"datePublished"', '"dateX"'))


def test_ekklesia_genre_from_path_or_section() -> None:
    ek = ekklesia()
    html = page("ekklesia_blog.html")
    post = "https://www.ekklesia.co.uk/2022/03/04/an-invented-post/"
    section = '"@type": "Article", "articleSection": ["{}"], "datePublished": "2022-03-04"'

    def with_section(name: str) -> str:
        return html.replace('"@type": "WebPage", ', "").replace(
            '"@id"', section.format(name) + ', "@id"', 1
        )

    assert ek.parse(post, with_section("Commentary")).genre == Genre.OPINION
    assert ek.parse(post, with_section("Ekklesia Commentary")).genre == Genre.OPINION
    assert ek.parse(post, with_section("Briefing")).genre == NOT_SAMPLED
    assert ek.parse(post, with_section("Stories")).genre == NOT_SAMPLED


# -- Premier Christianity ---------------------------------------------------------------------

PC_RULES = rules(
    (r"^/opinion/", Genre.OPINION),
    (r"^/columnists/", Genre.COLUMNS),
    (r"^/interviews/", Genre.INTERVIEW),
    (r"^/magazine-editorial/", Genre.EDITORIAL),
)


def premier() -> PremierChristianity:
    config = CrawlConfig(genre_rules=PC_RULES)
    return PremierChristianity(
        source("gb-premier-christianity", "https://www.premierchristianity.com/"), config
    )


def test_premier_is_configured() -> None:
    assert CONFIGURED["gb-premier-christianity"] is PremierChristianity
    assert isinstance(premier(), GenericAdapter)


def test_premier_parse() -> None:
    url = "https://www.premierchristianity.com/opinion/an-invented-opinion-piece/19377.article"
    html = page("premier_story.html")
    art = premier().parse(url, html)
    assert art.title == "An invented opinion piece"
    assert art.date == date(2025, 5, 15)
    assert art.genre == Genre.OPINION
    assert art.text.split("\n\n") == [
        "First invented paragraph of the piece.",
        "An invented scripture quotation.",
        "Second invented paragraph.",
        "A quoted invented paragraph.",
        "Third invented paragraph.",
    ]  # caption, empty paragraph, subheading, script and related stories left out
    with pytest.raises(ParseError):
        premier().parse(url, html.replace('name="pubdate"', 'name="other"'))


def test_premier_genre_from_the_path() -> None:
    html = page("premier_story.html")
    base = "https://www.premierchristianity.com"
    cases = {
        "/opinion/x/1.article": Genre.OPINION,
        "/columnists/x/2.article": Genre.COLUMNS,
        "/interviews/x/3.article": Genre.INTERVIEW,
        "/magazine-editorial/x/4.article": Genre.EDITORIAL,
        "/reviews/x/5.article": NOT_SAMPLED,
        "/home/x/6.article": NOT_SAMPLED,  # pre-2021 stories: no section
        "/news-analysis/x/7.article": NOT_SAMPLED,
    }
    for path, genre in cases.items():
        assert premier().parse(base + path, html).genre == genre, path


def test_rfc822_date() -> None:
    assert rfc822_date("Wed, 15 Aug 2012 00:00 GMT") == date(2012, 8, 15)
    assert rfc822_date("Thu, 15 May 2025 10:19:05 GMT") == date(2025, 5, 15)
    assert rfc822_date("not a date") is None
    assert rfc822_date(None) is None


# -- Little White Lies ------------------------------------------------------------------------

LW_RULES = rules(
    (r"^/(interviews|in-conversation)/", Genre.INTERVIEW),
    (r"^/(first-person|long-read)/", Genre.OPINION),
)


def lwlies() -> LittleWhiteLies:
    config = CrawlConfig(genre_rules=LW_RULES)
    return LittleWhiteLies(source("gb-little-white-lies", "https://www.lwlies.com/"), config)


def test_lwlies_is_configured() -> None:
    assert CONFIGURED["gb-little-white-lies"] is LittleWhiteLies
    assert isinstance(lwlies(), GenericAdapter)


def test_lwlies_parse_takes_the_website_object_date() -> None:
    url = "https://www.lwlies.com/interviews/an-invented-director"
    html = page("lwlies_interview.html")
    art = lwlies().parse(url, html)
    assert art.title == "An invented director: on waiting for the weather"
    assert art.date == date(2014, 9, 26)  # datePublished, not dateModified
    assert art.genre == Genre.INTERVIEW
    assert "Invented answer number 1" in art.text
    assert "Invented site footer" not in art.text
    assert not paywall_marked(html)  # the plugin's script alone is no cut marker
    with pytest.raises(ParseError):
        lwlies().parse(url, html.replace('"datePublished"', '"dateX"'))


def test_lwlies_genre_from_the_path() -> None:
    html = page("lwlies_interview.html")
    cases = {
        "/interviews/x": Genre.INTERVIEW,
        "/in-conversation/x": Genre.INTERVIEW,
        "/first-person/x": Genre.OPINION,
        "/long-read/x": Genre.OPINION,
        "/reviews/x": NOT_SAMPLED,  # single-film reviews are not in the pool
        "/cannes-film-festival/x": NOT_SAMPLED,
        "/podcast/x": NOT_SAMPLED,
    }
    for path, genre in cases.items():
        assert lwlies().parse("https://www.lwlies.com" + path, html).genre == genre, path
