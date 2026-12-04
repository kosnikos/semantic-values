"""To Vima (tovima.gr): the "Γνώμες" opinion category and its columns.

Before the November 2008 relaunch the site served the print edition as
``/print_article.php?e=B&f=<issue>&m=<page>&aa=<n>`` (also on tovima.dolnet.gr), now only in
the Wayback Machine. Those URLs carry no section: the page's ``<title>`` does ("Το ΒΗΜΑ
onLine - ΓΝΩΜΕΣ"), and its issue line gives the date ("Κυριακή 6 Ιανουαρίου 2008 - Αρ.
Φύλλου 15254"). Layout seen on a capture of 2008-01-06 (desk research, Task 8f).

On the pages of about 2011-2018 the paragraphs are bare ``<div>``s, alone or mixed with
``<p>``s, as on Ta Nea (same publisher; Task 8l).
"""

import re
from collections.abc import Iterator
from datetime import date

from bs4 import BeautifulSoup

from semval.sampling.article import NOT_SAMPLED, Genre, NotSampled, OutOfScope, ParsedArticle
from semval.sampling.fetch import PoliteFetcher
from semval.sampling.jsonld import find_typed
from semval.sampling.listing import Item, paged_spread
from semval.sampling.parsing import (
    clean,
    div_or_p_paragraphs,
    dmy_date,
    greek_date,
    greek_key,
    iso_date,
    paragraphs,
    soup,
    text_of,
    url_date,
)

BASE = "https://www.tovima.gr"
LISTING = f"{BASE}/category/opinions/"
N_PAGES = 8
_SECTION = re.compile(
    r"^https?://(?:www\.)?tovima\.gr(?::\d+)?/(?:\d{4}/\d{2}/\d{2}/|print/)(opinions|stiles)/"
)
_GENRES = {"opinions": Genre.OPINION, "stiles": Genre.COLUMNS}
_DROP = ".whsk_parent__div, .google-preferred-source, script, style"
# The pre-relaunch archive was bulk-imported on these days: its URLs and pages carry the
# import date, not the publication date (registry notes, Task 8c).
IMPORT_DAYS = frozenset({date(2008, 11, 24), date(2008, 11, 25)})
_IMPORT_PATH = re.compile(r"/2008/11/2[45]/")
# The pre-2008 print-edition article view, on www.tovima.gr or tovima.dolnet.gr.
_OLD_ARTICLE = re.compile(
    r"^https?://(?:(?:www\.)?tovima\.gr|tovima\.dolnet\.gr)(?::\d+)?/print_article\.php\?"
)
# The old pages' sections (the <title> after "Το ΒΗΜΑ onLine - "), by greek_key.
_OLD_SECTIONS = {"ΓΝΩΜΕΣ": Genre.OPINION, "ΚΥΡΙΟ ΑΡΘΡΟ": Genre.EDITORIAL}


def genre_of(url: str) -> Genre | NotSampled:
    m = _SECTION.match(url)
    return _GENRES[m.group(1)] if m else NOT_SAMPLED


def page_items(page: BeautifulSoup) -> list[Item]:
    """The listing's schema.org ItemList rows: URL and the date shown on the row."""
    items = []
    for row in page.select('[itemprop="itemListElement"]'):
        loc = row.select_one('meta[itemprop="url"]')
        url = str(loc.get("content", "")) if loc else ""
        if genre_of(url) not in set(Genre):
            continue
        stamp = row.select_one("time")
        items.append((url, dmy_date(stamp.get_text()) if stamp else url_date(url)))
    return items


def page_url(n: int) -> str:
    return LISTING if n == 1 else f"{LISTING}page/{n}/"


class ToVima:
    source_id = "gr-tovima-website"

    def list_candidates(self, fetcher: PoliteFetcher, since: date, until: date) -> Iterator[str]:
        return paged_spread(fetcher, page_url, page_items, since, until, N_PAGES)

    def parse(self, url: str, html: str) -> ParsedArticle:
        if _OLD_ARTICLE.match(url):
            return parse_old(url, html)
        page = soup(html)
        art = find_typed(html, {"NewsArticle", "OpinionNewsArticle", "Article"}) or {}
        day = iso_date(art.get("datePublished")) or url_date(url)
        if _IMPORT_PATH.search(url) or day in IMPORT_DAYS:
            raise OutOfScope(f"bulk-imported archive page, real date unknown: {url}")
        return ParsedArticle(
            title=clean(str(art.get("headline") or text_of(page, "h1") or "")),
            date=day,
            genre=genre_of(url),
            text=div_or_p_paragraphs(page.select_one("div.post-body.main-content"), drop=_DROP),
        )


def _old_section(page: BeautifulSoup) -> str:
    """The section an old page names in its title ("Το ΒΗΜΑ onLine - ΓΝΩΜΕΣ" -> "ΓΝΩΜΕΣ")."""
    title = clean(page.title.get_text(" ")) if page.title else ""
    _, sep, section = title.rpartition(" - ")
    return greek_key(section) if sep else ""


def parse_old(url: str, html: str) -> ParsedArticle:
    """A pre-2008 print-edition page (``/print_article.php``), from its Wayback capture."""
    page = soup(html)
    body = page.select_one("span.article")
    genre: Genre | NotSampled = _OLD_SECTIONS.get(_old_section(page), NOT_SAMPLED)
    vignette = body.select_one('img[src*="/vignettes/opinion"]') if body is not None else None
    if genre == NOT_SAMPLED and vignette is not None:  # the opinion pages' heading image
        genre = Genre.OPINION
    title = clean(body.h1.get_text(" ")) if body is not None and body.h1 else ""
    return ParsedArticle(
        title=title,
        date=greek_date(text_of(page, "td.fyllo")),  # the issue line
        genre=genre,
        text=paragraphs(body, drop="h1, h5, img, script, style"),
    )
