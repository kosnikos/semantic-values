"""Rizospastis (rizospastis.gr, KKE organ): the daily commentary page, one issue at a time.

Every issue since 1997 is browsable by date. Its commentary page "Από μέρα σε μέρα"
(``columnPage.do?publDate=D/M/YYYY&columnId=161``) holds the day's short comments, the
editorial ("Η άποψή μας") and the signed column ("Επωνύμως"), each with a permalink
``story.do?id=N``. A day with no issue (Mondays) answers with no stories. The permalink
carries no date or section, so the genre is read from the story page's page and column labels
(its ``pageTitle`` and the ``<title>`` segments after the headline). robots.txt allows
``columnPage.do`` and ``story.do`` (it disallows search, text-only and plain-story pages).
"""

import re
import unicodedata
from collections.abc import Iterator
from datetime import date
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from semval.sampling.article import NOT_SAMPLED, Genre, NotSampled, ParsedArticle, ParseError
from semval.sampling.fetch import PoliteFetcher
from semval.sampling.listing import dated_spread
from semval.sampling.parsing import clean, paragraphs, soup, text_of

BASE = "https://www.rizospastis.gr"
COMMENTARY_COLUMN = 161  # "Από μέρα σε μέρα", the same id from 2005 to 2011 at least
N_DAYS = 10
PERMALINK = "Μόνιμος σύνδεσμος δημοσιεύματος"  # aria-label of a story's permalink anchor
_STORY = re.compile(r"^story\.do\?id=\d+$")


def _key(text: str) -> str:
    """Upper case without accents or diaeresis: "Η άποψή μας" -> "Η ΑΠΟΨΗ ΜΑΣ"."""
    decomposed = unicodedata.normalize("NFD", clean(text))
    return "".join(c for c in decomposed if not unicodedata.combining(c)).upper()


COMMENTARY_PAGE = _key("Από μέρα σε μέρα")
# Labels, most specific first: a column on the commentary page, then the page itself.
_LABELS = (
    (_key("Η άποψή μας"), Genre.EDITORIAL),
    (_key("Επωνύμως"), Genre.COLUMNS),
    (COMMENTARY_PAGE, Genre.OPINION),
)
_MONTHS = {
    _key(name): n
    for n, names in enumerate(
        (
            ("Γενάρη", "Ιανουαρίου"),
            ("Φλεβάρη", "Φεβρουαρίου"),
            ("Μάρτη", "Μαρτίου"),
            ("Απρίλη", "Απριλίου"),
            ("Μάη", "Μαΐου"),
            ("Ιούνη", "Ιουνίου"),
            ("Ιούλη", "Ιουλίου"),
            ("Αυγούστου", "Αύγουστου"),
            ("Σεπτέμβρη", "Σεπτεμβρίου"),
            ("Οκτώβρη", "Οκτωβρίου"),
            ("Νοέμβρη", "Νοεμβρίου"),
            ("Δεκέμβρη", "Δεκεμβρίου"),
        ),
        start=1,
    )
    for name in names
}
_GREEK_DATE = re.compile(r"(\d{1,2})\s+(\S+)\s+(\d{4})")


def greek_date(text: str | None) -> date | None:
    """The date in a header such as "Σάββατο 15 Μάρτη 2008", or None."""
    m = _GREEK_DATE.search(text or "")
    month = _MONTHS.get(_key(m.group(2))) if m else None
    if m is None or month is None:
        return None
    try:
        return date(int(m.group(3)), month, int(m.group(1)))
    except ValueError:
        return None


def day_url(day: date) -> str:
    return f"{BASE}/columnPage.do?publDate={day.day}/{day.month}/{day.year}&columnId={COMMENTARY_COLUMN}"


def _title_segments(page: BeautifulSoup) -> list[str]:
    """The ``<title>`` segments: "headline | column | page | ΡΙΖΟΣΠΑΣΤΗΣ"."""
    title = page.find("title")
    return [clean(s) for s in (title.get_text() if title else "").split("|") if s.strip()]


def _title_labels(page: BeautifulSoup) -> list[str]:
    return [_key(s) for s in _title_segments(page)]


def day_items(page: BeautifulSoup) -> list[str]:
    """The story permalinks on a commentary page (none on any other page)."""
    if COMMENTARY_PAGE not in _title_labels(page):
        return []
    urls: list[str] = []
    for link in page.find_all("a", href=True, attrs={"aria-label": PERMALINK}):
        href = str(link["href"]).strip()
        url = urljoin(f"{BASE}/", href)
        if _STORY.match(href) and url not in urls:
            urls.append(url)
    return urls


def genre_of(page: BeautifulSoup) -> Genre | NotSampled:
    """From the page label and the column labels after the headline; news pages: other."""
    labels = _title_labels(page)[1:]
    page_title = text_of(page, "div.pageTitle")
    if page_title:
        labels.append(_key(page_title))
    for label, genre in _LABELS:
        if label in labels:
            return genre
    return NOT_SAMPLED


class Rizospastis:
    """Also a ``DatedListing``: ``semval depth --methods listing`` reads its day listings."""

    source_id = "gr-rizospastis-website"
    day_url = staticmethod(day_url)
    day_items = staticmethod(day_items)

    def list_candidates(self, fetcher: PoliteFetcher, since: date, until: date) -> Iterator[str]:
        return dated_spread(fetcher, day_url, day_items, since, until, N_DAYS)

    def parse(self, url: str, html: str) -> ParsedArticle:
        page = soup(html)
        body = page.select_one("div.story_body")
        if body is None:
            raise ParseError(f"no story body: {url}")
        headline = page.select_one("div.title1, div.title2, div.title3, div.title4")
        return ParsedArticle(
            title=clean(headline.get_text(" ")) if headline else (_title_segments(page) or [""])[0],
            date=greek_date(text_of(page, "span.headerText")),
            genre=genre_of(page),
            text=paragraphs(body, "p", drop="div.image, table, script, style"),
        )
