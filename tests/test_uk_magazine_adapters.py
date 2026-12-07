"""The UK magazine and culture sources (Task 8e): the hand-written adapters against synthetic
fixture pages with crawl configs written here, and the registry rows (whose genre rules must be
the ones tested here). No network."""

from datetime import date

import pytest

from conftest import make_source
from semval.sampling.adapters import CONFIGURED, GenericAdapter, adapters_for
from semval.sampling.adapters.ekklesia import Ekklesia
from semval.sampling.adapters.lwlies import LittleWhiteLies
from semval.sampling.adapters.newhumanist import NewHumanist, article_types
from semval.sampling.adapters.premier import PremierChristianity, rfc822_date
from semval.sampling.adapters.whitereview import WhiteReview, body_text
from semval.sampling.article import NOT_SAMPLED, Genre, ParseError
from semval.sampling.crawl_config import CrawlConfig, GenreRule
from semval.sampling.depth import UrlRules
from semval.sampling.fetch import paywall_marked
from semval.sampling.parsing import soup
from semval.sources import USABLE_ACCESS, Source, is_open, load_sources
from test_adapters import REGISTRY, page


def source(sid: str, url: str) -> Source:
    return Source(**make_source(id=sid, country="GB", url=url, languages=["en"]))


def rules(*pairs: tuple[str, Genre | str]) -> list[GenreRule]:
    return [GenreRule(pattern=p, genre=g) for p, g in pairs]  # type: ignore[arg-type]


# -- New Humanist -----------------------------------------------------------------------------

NH_RULES = rules(
    (r"^article_type-(book|film|art-review|tv-review|theatre-review|podcast)$", NOT_SAMPLED),
    (r"^/articles/(book|film|tv|theatre|art)-review-", NOT_SAMPLED),
    (r"^article_type-qanda$", Genre.INTERVIEW),
    (r"^/(articles|20\d\d/\d\d/\d\d)/", Genre.OPINION),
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
    assert art.date == date(2009, 3, 12)
    assert art.genre == Genre.OPINION  # no type: a feature or essay
    assert "Invented paragraph number 1" in art.text
    assert "Invented paragraph number 8" in art.text
    assert "All content invented" not in art.text  # the footer


def test_new_humanist_load_date_is_no_date() -> None:
    """Back-catalogue pieces carry 2007-05-31 (the load date): undated, so they do not parse."""
    url = "https://newhumanist.org.uk/articles/an-invented-essay/"
    html = page("newhumanist_article.html")
    loaded = html.replace("2009-03-12T10:00:00+00:00", "2007-05-31T12:03:03+01:00")
    with pytest.raises(ParseError):
        new_humanist().parse(url, loaded)
    other_day = html.replace("2009-03-12T10:00:00+00:00", "2007-06-01T09:00:00+01:00")
    assert new_humanist().parse(url, other_day).date == date(2007, 6, 1)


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


# -- The White Review (Task 8i) -----------------------------------------------------------------

WR_RULES = rules(
    (
        (
            r"^/feature/(books-of-the-year|white-review-anthology"
            r"|[^/]*-prize-(\d{4}|announced|shortlist|winner))"
        ),
        NOT_SAMPLED,
    ),
    (r"^/feature/(interview|an-interview|in-conversation|[^/]*roundtable)", Genre.INTERVIEW),
    (r"^/feature/([^/]*-)?editorial", Genre.EDITORIAL),
    (r"^/feature/", Genre.OPINION),
)


def white_review() -> WhiteReview:
    config = CrawlConfig(genre_rules=WR_RULES, date_fallbacks=["webpage"])
    return WhiteReview(source("gb-the-white-review", "https://www.thewhitereview.org/"), config)


def test_white_review_is_configured() -> None:
    assert CONFIGURED["gb-the-white-review"] is WhiteReview
    assert isinstance(white_review(), GenericAdapter)


def test_white_review_interview_keeps_questions_and_answers() -> None:
    url = "https://www.thewhitereview.org/feature/interview-with-an-invented-writer/"
    html = page("whitereview_interview.html")
    art = white_review().parse(url, html)
    assert art.date == date(2015, 2, 5)  # the WebPage datePublished, not dateModified
    assert art.genre == Genre.INTERVIEW
    assert art.title == "Interview with an Invented Writer - The White Review"
    parts = art.text.split("\n\n")
    assert parts[:7] == [
        "An invented standfirst.",
        (
            "Invented introduction paragraph about the invented writer and the invented books,"
            " written for this synthetic page only."
        ),
        "An invented subhead",
        "An invented quotation without a paragraph.",
        "Invented list item one.",
        "Invented list item two.",
        "The invented interviewer asks about invented books number 1?",
    ]
    assert parts[7].endswith("Invented answer number 1.")
    assert parts[15].endswith("Invented answer number 5.")
    assert parts[16] == "An invented closing question?"
    assert "first line." in parts[17] and parts[17].endswith("second line.")  # <br> answer
    assert len(parts) == 18
    assert parts[9].endswith("Invented answer number 2.1")  # a footnote marker stays
    labels = ("THE WHITE REVIEW", "AN INVENTED WRITER", "IW")  # speaker labels and initials
    for left_out in ("Issue No. 3", "print-only", "contributor note", "footer", "WR", *labels):
        assert left_out not in art.text, left_out
    with pytest.raises(ParseError):  # no WebPage date
        white_review().parse(url, html.replace('"datePublished"', '"dateX"'))


def test_white_review_parses_a_page_of_interview_blocks_only() -> None:
    """No introduction: the generic extractor is not run, so the blocks alone make the text."""
    url = "https://www.thewhitereview.org/feature/interview-with-an-invented-writer/"
    html = page("whitereview_interview.html")
    start = html.index('<div class="col-sm-8 col-lg-7 article-content">')
    end = html.index('<div class="col-xs-12 col-sm-12 article-content">')
    blocks_only = html[:start] + html[end:]
    assert "Invented introduction" not in blocks_only
    art = white_review().parse(url, blocks_only)
    assert art.date == date(2015, 2, 5) and art.genre == Genre.INTERVIEW
    assert art.text.startswith("The invented interviewer asks about invented books number 1?")
    with pytest.raises(ParseError, match="body"):
        white_review().parse(url, blocks_only.replace("article-content", "other-content"))


def test_white_review_body_text_without_blocks_is_empty() -> None:
    assert body_text("<html><body><p>Not in a block.</p></body></html>") == ""


def test_white_review_genre_from_the_slug() -> None:
    html = page("whitereview_interview.html")
    base = "https://www.thewhitereview.org/feature/"
    cases = {
        "interview-with-x/": Genre.INTERVIEW,
        "on-work-roundtable/": Genre.INTERVIEW,
        "roundtable-on-meat/": Genre.INTERVIEW,
        "editorial-issue-33/": Genre.EDITORIAL,
        "the-white-review-no-10-editorial/": Genre.EDITORIAL,
        "editorial/": Genre.EDITORIAL,
        "books-of-the-year-2021/": NOT_SAMPLED,
        "white-review-short-story-prize-2017-shortlist/": NOT_SAMPLED,
        "the-2014-white-review-short-story-prize-announced/": NOT_SAMPLED,
        "white-review-poets-prize-2019-shortlist/": NOT_SAMPLED,
        "on-the-prize-of-attention/": Genre.OPINION,
        "against-prizes/": Genre.OPINION,
        "an-interview-with-x/": Genre.INTERVIEW,
        "in-conversation-x-and-y/": Genre.INTERVIEW,
        "an-invented-essay/": Genre.OPINION,
    }
    for slug, genre in cases.items():
        assert white_review().parse(base + slug, html).genre == genre, slug
    assert white_review().parse("https://www.thewhitereview.org/fiction/x/", html).genre == (
        NOT_SAMPLED
    )


# -- Registry rows ----------------------------------------------------------------------------

CONFIGURED_ROWS = {
    "gb-the-quietus": 2008,
    "gb-line-of-best-fit": 2007,
    "gb-new-humanist": 2007,
    "gb-ekklesia": 2006,
    "gb-premier-christianity": 2008,
    "gb-little-white-lies": 2013,
    "gb-the-white-review": 2011,  # Task 8i
    "gb-the-voice": 2019,
    "gb-loud-and-quiet": 2016,
    "gb-studio-international": 2014,
}
UNCONFIGURED_ROWS = (
    "gb-pinknews", "gb-clash", "gb-huck", "gb-dazed", "gb-stylist", "gb-cosmopolitan-uk",
    "gb-gq-uk", "gb-grazia", "gb-the-skinny", "gb-lrb", "gb-the-arts-desk", "gb-londonist",
    "gb-the-ecologist",
    # Task 8i
    "gb-chemistry-world", "gb-red-pepper", "gb-3am-magazine", "gb-physics-world",
    "gb-varsity", "gb-christian-today", "gb-louder-than-war",
)  # fmt: skip
EXCLUDED_ROWS = ("gb-the-oldie", "gb-wales-arts-review", "gb-gigwise", "gb-musicomh")
DATE_FALLBACKS = {
    "gb-the-white-review": ["webpage"],
    "gb-loud-and-quiet": ["webpage"],
    "gb-studio-international": ["time"],
}
TIME_SELECTORS = {"gb-studio-international": "div.simain-published-date"}


def registry() -> dict[str, Source]:
    return {s.id: s for s in load_sources(REGISTRY)}


def test_registry_rows() -> None:
    rows = registry()
    for sid, year in CONFIGURED_ROWS.items():
        src = rows[sid]
        assert src.country == "GB" and is_open(src) and src.access in USABLE_ACCESS, sid
        assert src.crawl is not None and src.crawl.min_delay_s == 5, sid
        assert src.year_start == year, sid
    for sid in UNCONFIGURED_ROWS:
        assert rows[sid].crawl is None, sid
    for sid in EXCLUDED_ROWS:
        assert rows[sid].access == "restricted" and rows[sid].crawl is None, sid
    for sid, fallbacks in DATE_FALLBACKS.items():
        crawl = rows[sid].crawl
        assert crawl is not None and crawl.date_fallbacks == fallbacks, sid
        assert crawl.time_selector == TIME_SELECTORS.get(sid), sid


@pytest.mark.parametrize(
    ("sid", "tested"),
    [
        ("gb-new-humanist", NH_RULES),
        ("gb-ekklesia", EK_RULES),
        ("gb-premier-christianity", PC_RULES),
        ("gb-little-white-lies", LW_RULES),
        ("gb-the-white-review", WR_RULES),
    ],
)
def test_registry_genre_rules_are_the_tested_ones(sid: str, tested: list[GenreRule]) -> None:
    crawl = registry()[sid].crawl
    assert crawl is not None
    assert [(r.pattern, r.genre) for r in crawl.genre_rules] == [
        (r.pattern, r.genre) for r in tested
    ]


def test_generic_sources_genres_from_the_path() -> None:
    rows = registry()
    cases = {
        "gb-the-quietus": {
            "https://thequietus.com/opinion-and-essays/black-sky-thinking/x/": True,
            "https://thequietus.com/interviews/bakers-dozen/x/": True,
            "https://thequietus.com/interviews/x/": True,
            "https://thequietus.com/opinion-and-essays/anniversary/x/": False,
            "https://thequietus.com/quietus-reviews/x/": False,
            "https://thequietus.com/subscriber-area/low-culture-essay/x/": False,
            "https://thequietus.com/news/x/": False,
        },
        "gb-line-of-best-fit": {
            "https://www.thelineofbestfit.com/features/interviews/x": True,
            "https://www.thelineofbestfit.com/features/opinion/x": True,
            "https://www.thelineofbestfit.com/reviews/albums/x": False,
            "https://www.thelineofbestfit.com/features/articles/x": False,
            "https://www.thelineofbestfit.com/news/x": False,
        },
        "gb-the-voice": {
            "https://www.voice-online.co.uk/opinion/comment/2019/06/13/x/": True,
            "https://www.voice-online.co.uk/opinion/2019/09/02/x/": True,
            "https://www.voice-online.co.uk/black-british-voices/opinion-black-british-voices/2023/01/02/x/": True,
            "https://www.voice-online.co.uk/black-british-voices/interviews/2023/01/02/x/": True,
            "https://www.voice-online.co.uk/lifestyle/interview/2022/03/04/x/": True,
            "https://www.voice-online.co.uk/entertainment/film/2019/10/02/interview-x/": True,
            "https://www.voice-online.co.uk/entertainment/2026/09/15/interview-x/": True,
            "https://www.voice-online.co.uk/news/uk-news/2019/09/16/x-interviewed-by-police/": False,
            "https://www.voice-online.co.uk/entertainment/film/2019/10/02/x-interview/": False,
            "https://www.voice-online.co.uk/news/uk-news/2026/09/15/x/": False,
            "https://www.voice-online.co.uk/sponsored-2/2026/09/15/x/": False,
        },
        "gb-loud-and-quiet": {
            "https://www.loudandquiet.com/interview/x/": True,
            "https://www.loudandquiet.com/interviews/": False,
            "https://www.loudandquiet.com/reviews/x/": False,
            "https://www.loudandquiet.com/members-lounge/x/": False,
        },
        "gb-studio-international": {
            "https://www.studiointernational.com/x-interview-y-z/": True,
            "https://www.studiointernational.com/x-y-video-interview/": True,
            "https://www.studiointernational.com/x-y-review-gallery-london/": False,
            "https://www.studiointernational.com/x-y/": False,
            "https://www.studiointernational.com/contributors/": False,
        },
    }
    for sid, urls in cases.items():
        crawl = rows[sid].crawl
        assert crawl is not None
        url_rules = UrlRules(crawl)
        for url, opinion in urls.items():
            assert url_rules.classify(url)[1] is opinion, url
    assert adapters_for([rows["gb-the-quietus"]])["gb-the-quietus"].__class__ is GenericAdapter


def test_regional_greek_papers_capped_at_five_percent() -> None:
    rows = {s.id: s for s in load_sources(REGISTRY)}
    for sid in ("gr-haniotika-nea", "gr-eleftheria-larissa"):
        crawl = rows[sid].crawl
        assert crawl is not None and crawl.max_pool_share == 0.05, sid
        assert "2026-11-26" in (rows[sid].notes or ""), sid


def test_tabloid_and_telegraph_rows() -> None:  # Task 8k
    rows = registry()
    mirror = rows["gb-mirror"]
    assert mirror.access == "partial_paywall" and mirror.pool_partial_paywall and is_open(mirror)
    assert mirror.crawl is not None and mirror.crawl.min_delay_s == 10
    rules = UrlRules(mirror.crawl)  # columns under news paths: the page decides
    base = "https://www.mirror.co.uk"
    assert rules.from_page(f"{base}/news/uk-news/voice-mirror-x-22122859")
    assert rules.from_page(f"{base}/news/politics/brian-reade-x-22144619")
    assert rules.classify(f"{base}/opinion/x-37472922") == (True, True)
    assert rules.classify(f"{base}/news/uk-news/x-22122859")[0] is False
    assert not rules.from_page(f"{base}/3am/celebrity-news/polly-hudsons-view-311280")
    mail = rows["gb-daily-mail"]  # 403 bot challenge again on 2026-11-26
    assert mail.crawl is None and not mail.pool_partial_paywall
    assert rows["gb-telegraph"].crawl is None and rows["gb-telegraph"].access == "paywall"
