"""Ta Nea (tanea.gr): the "Απόψεις" opinion category, the columns and the interviews.

Interviews have their own section in the URL: ``/YYYY/MM/DD/interviews/`` (site) and
``/print/YYYY/MM/DD/interviews/`` (print edition), "Συνεντεύξεις" (Task 8g).

On the pages of about 2011-2018 the paragraphs of ``div.post__body`` are bare ``<div>``s
(no attributes), with empty ``<p>``s and an ad slot between; the later and earlier pages use
``<p>`` (Task 8l).

Before its WordPress site (about 2011) Ta Nea served articles as
``/default.asp?pid=<view>&ct=<section>&artid=<id>`` (parameters in any order, ``artId`` or
``artid``), now only in the Wayback Machine. Section 13 is "Γνώμες" (opinion): its links on the
section page of 2010-02 are ``pid=10&la=1&ct=13&artid=...``. The old page gives the date as
"ΔΗΜΟΣΙΕΥΘΗΚΕ: 6 Φεβρουαρίου 2010", the title in ``span.relTitle`` and the text in
``div#main_text`` with ``<br>`` breaks (desk research on a capture, Task 8f).
"""

import re
from collections.abc import Iterator
from datetime import date

from bs4 import BeautifulSoup

from semval.sampling.article import NOT_SAMPLED, Genre, NotSampled, ParsedArticle
from semval.sampling.fetch import PoliteFetcher
from semval.sampling.jsonld import find_typed, objects
from semval.sampling.listing import Item, paged_spread
from semval.sampling.parsing import (
    br_paragraphs,
    clean,
    div_or_p_paragraphs,
    greek_date,
    iso_date,
    soup,
    text_of,
    url_date,
)

BASE = "https://www.tanea.gr"
LISTING = f"{BASE}/category/opinions/"
N_PAGES = 8
_SECTION = re.compile(
    r"^https?://(?:www\.)?tanea\.gr(?::\d+)?/(?:print/)?\d{4}/\d{2}/\d{2}/(opinions|stiles|interviews)/"
)
_GENRES = {"opinions": Genre.OPINION, "stiles": Genre.COLUMNS, "interviews": Genre.INTERVIEW}
# The old site's article views (pid 2: article, 10: section article) on /default.asp.
_OLD_ARTICLE = re.compile(r"^https?://(?:www\.)?tanea\.gr(?::\d+)?/default\.asp\?", re.IGNORECASE)
_OLD_PARAM = re.compile(r"\b(pid|ct|artid)=(\d+)", re.IGNORECASE)
_OLD_VIEWS = frozenset({"2", "10"})
_OLD_GENRES = {"13": Genre.OPINION}  # ct=13: "Γνώμες"
# the byline paragraph the old text starts with ("Του Ονόματος Επωνύμου")
PARAGRAPH_BREAK = "\n\n"
_BYLINE = re.compile(r"^(?:Του|Της|Των)\s")
# dropped from the text; the ad slots only on the 2011-2018 pages, so that the texts already
# held of the other years (whose ad label sits inside a <p>) stay as they were
_DROP = "script, style"
_BLOCK_DROP = ".advert-slot, script, style"


def genre_of(url: str) -> Genre | NotSampled:
    m = _SECTION.match(url)
    if m:
        return _GENRES[m.group(1)]
    if _OLD_ARTICLE.match(url):
        query = url.split("?", 1)[1].replace("&amp;", "&")  # as the registry's \b rules
        params = {k.lower(): v for k, v in _OLD_PARAM.findall(query)}
        if params.get("pid") in _OLD_VIEWS and "artid" in params:
            return _OLD_GENRES.get(params.get("ct", ""), NOT_SAMPLED)
    return NOT_SAMPLED


def page_items(page: BeautifulSoup) -> list[Item]:
    """Items of the listing's JSON-LD ItemList (the main list, not the side boxes)."""
    items = []
    for obj in objects(str(page)):
        url = obj.get("url")
        if obj.get("@type") == "ListItem" and isinstance(url, str) and genre_of(url) in set(Genre):
            items.append((url, url_date(url)))
    return items


def page_url(n: int) -> str:
    return LISTING if n == 1 else f"{LISTING}page/{n}/"


class TaNea:
    source_id = "gr-tanea-website"

    def list_candidates(self, fetcher: PoliteFetcher, since: date, until: date) -> Iterator[str]:
        return paged_spread(fetcher, page_url, page_items, since, until, N_PAGES)

    def parse(self, url: str, html: str) -> ParsedArticle:
        if _OLD_ARTICLE.match(url):
            return parse_old(url, html)
        page = soup(html)
        art = find_typed(html, {"OpinionNewsArticle", "NewsArticle", "Article"}) or {}
        return ParsedArticle(
            title=clean(str(art.get("headline") or text_of(page, "h1") or "")),
            date=iso_date(art.get("datePublished")) or url_date(url),
            genre=genre_of(url),
            text=div_or_p_paragraphs(
                page.select_one("div.post__body"), drop=_DROP, block_drop=_BLOCK_DROP
            ),
        )


def parse_old(url: str, html: str) -> ParsedArticle:
    """A page of the old site (``/default.asp``), from its Wayback capture."""
    page = soup(html)
    title = text_of(page, "#main_text span.relTitle") or text_of(page, "h2.generic-h2") or ""
    text = br_paragraphs(page.select_one("div#main_text"), drop="span.relTitle, a, img, script")
    first, _, rest = text.partition(PARAGRAPH_BREAK)
    if rest and _BYLINE.match(first) and len(first) < 80:
        text = rest
    return ParsedArticle(
        title=clean(title),
        date=greek_date(text_of(page, "h6.generic-h6")),  # "ΔΗΜΟΣΙΕΥΘΗΚΕ: 6 Φεβρουαρίου 2010"
        genre=genre_of(url),
        text=text,
    )
