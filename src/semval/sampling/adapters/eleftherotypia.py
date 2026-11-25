"""Eleftherotypia (enet.gr): an archive-only source, its pages read from Wayback captures.

The paper closed in 2014 and enet.gr now serves a placeholder, so its articles exist only in
the Wayback Machine (``crawl.archive_only``): no listing here, candidates come from archive
discovery. Two layouts, both seen on captures (desk research, Task 8f):

- 2001 to 2009-03-30, ``/online/online_text/c=<section>,dt=<dd.mm.yyyy>,id=<ids>`` on
  archive.enet.gr (and on www.enet.gr while it was the live site, without ``dt``). Sections
  (``c=``) are broad (110 politics, 111 world, 112 Greece, 113 arts, 114 economy, 115 sport),
  so the genre comes from the page: its rubric (``div#sz12b`` above the title), or the left
  menu's "ΣΤΗΛΕΣ" (columns) list when the page is marked current there. Title
  ``div#sz20b``, text ``div#sz12nc`` after it with ``<br>`` breaks; the date is in the URL or
  the "Φύλλο ... 19 - 07 - 2008" line.
- 2009-04 to 2014, ``/?i=news.el.article&id=<n>`` (``rel=canonical``): title
  ``h2.page-title``, date in ``.source-container small`` ("Παρασκευή 21 Νοεμβρίου 2014"),
  text in ``#post-content``, the category under "Στην κατηγορία". No opinion page of this
  layout was seen, so its genre is read from the category's name by the same words as the
  old rubrics; unmatched categories (news) are not sampled.
"""

import re
from collections.abc import Iterator
from datetime import date

from bs4 import BeautifulSoup, Tag

from semval.sampling.article import NOT_SAMPLED, Genre, NotSampled, ParsedArticle, ParseError
from semval.sampling.fetch import PoliteFetcher
from semval.sampling.parsing import (
    br_paragraphs,
    clean,
    greek_date,
    greek_key,
    soup,
    text_of,
)

_OLD_ARTICLE = re.compile(r"/online/online_text/c=\d+")
_OLD_URL_DATE = re.compile(r"dt=(\d{2})\.(\d{2})\.(\d{4})")
_ISSUE_DATE = re.compile(r"(\d{1,2})\s*-\s*(\d{1,2})\s*-\s*(\d{4})")
# Words in a rubric or category name (greek_key: capitals, no accents), first match wins.
_RUBRIC_GENRES: tuple[tuple[str, Genre], ...] = (
    ("ΕΠΙΣΤΟΛ", Genre.LETTERS),
    ("ΣΥΝΕΝΤΕΥΞ", Genre.INTERVIEW),
    ("ΚΥΡΙΟ ΑΡΘΡΟ", Genre.EDITORIAL),
    ("ΑΠΟΨ", Genre.OPINION),
    ("ΓΝΩΜ", Genre.OPINION),
    ("ΑΡΘΡΟΓΡΑΦΙΑ", Genre.OPINION),
    ("ΣΧΟΛΙ", Genre.OPINION),
    ("ΣΤΗΛ", Genre.COLUMNS),
)
_OLD_SITE_NOTICE = "ΠΑΛΑΙΟ SITE"  # the archive host's banner, also a div#sz12b


def rubric_genre(name: str) -> Genre | NotSampled:
    """The genre a rubric or category name says ("Απόψεις" -> opinion), else not sampled."""
    key = greek_key(name)
    for word, genre in _RUBRIC_GENRES:
        if word in key:
            return genre
    return NOT_SAMPLED


def _listed_as_column(page: BeautifulSoup) -> bool:
    """Is the page the current item (``a.ynd``) of the left menu's "ΣΤΗΛΕΣ" list?"""
    for table in page.find_all("table"):
        heading = table.find("th")
        if heading is None or greek_key(heading.get_text(" ")) != "ΣΤΗΛΕΣ":
            continue
        if table.select_one("a.ynd") is not None:
            return True
    return False


def _old_rubric(page: BeautifulSoup) -> str:
    for el in page.select("div#sz12b"):
        text = clean(el.get_text(" "))
        if text and _OLD_SITE_NOTICE not in greek_key(text):
            return text
    return ""


def _old_date(url: str, page: BeautifulSoup) -> date | None:
    m = _OLD_URL_DATE.search(url) or _ISSUE_DATE.search(page.get_text(" "))
    if m is None:
        return None
    try:
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None


def parse_old(url: str, html: str) -> ParsedArticle:
    """A page of the 2001-2009 site (``/online/online_text/...``)."""
    page = soup(html)
    title_el = page.select_one("div#sz20b")
    if title_el is None:
        raise ParseError(f"no article title (an index page?): {url}")
    body = title_el.find_next("div", id="sz12nc")
    genre = rubric_genre(_old_rubric(page))
    if genre == NOT_SAMPLED and _listed_as_column(page):
        genre = Genre.COLUMNS
    return ParsedArticle(
        title=clean(title_el.get_text(" ")),
        date=_old_date(url, page),
        genre=genre,
        text=br_paragraphs(body if isinstance(body, Tag) else None, drop="table, script, style"),
    )


def _leaf_blocks(container: Tag | None) -> str:
    """The text of the ``p``/``div`` blocks that hold no other block, one paragraph each."""
    if container is None:
        raise ParseError("article body not found")
    for el in container.select(".post-meta, .multimediaMIDDLE, .caption, script, style"):
        el.decompose()
    parts = [
        clean(el.get_text(" "))
        for el in container.find_all(["p", "div"])
        if el.find(["p", "div"]) is None
    ]
    text = "\n\n".join(p for p in parts if p)
    if not text:
        raise ParseError("article body is empty")
    return text


def _own_category(page: BeautifulSoup) -> Tag | None:
    """The article's own category link: in the ``dd`` after the ``dt`` "Στην κατηγορία" (not
    a category menu elsewhere on the page), or None."""
    for dt in page.find_all("dt"):
        if greek_key(dt.get_text(" ")) != "ΣΤΗΝ ΚΑΤΗΓΟΡΙΑ":
            continue
        dd = dt.find_next_sibling(["dd", "dt"])
        if dd is None or dd.name != "dd":
            return None
        link = dd.select_one('a[href*="news.el.categories"]')
        return link if isinstance(link, Tag) else None
    return None


def parse_new(url: str, html: str) -> ParsedArticle:
    """A page of the 2009-2014 site (``/?i=news.el.article&id=...``)."""
    page = soup(html)
    category = _own_category(page)
    return ParsedArticle(
        title=text_of(page, "h2.page-title") or "",
        date=greek_date(text_of(page, ".source-container small")),
        genre=rubric_genre(category.get_text(" ")) if category is not None else NOT_SAMPLED,
        text=_leaf_blocks(page.select_one("#post-content")),
    )


class Eleftherotypia:
    source_id = "gr-eleftherotypia"

    def list_candidates(self, fetcher: PoliteFetcher, since: date, until: date) -> Iterator[str]:
        """None: the site is gone; candidates come from archive discovery (Wayback)."""
        return iter(())

    def parse(self, url: str, html: str) -> ParsedArticle:
        if _OLD_ARTICLE.search(url):
            return parse_old(url, html)
        return parse_new(url, html)


__all__ = ["Eleftherotypia", "parse_new", "parse_old", "rubric_genre"]
