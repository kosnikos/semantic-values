"""in.gr (Alter Ego Media): the opinion and interview section listings, newest first.

The sitemap index is 404 and the news sitemap lists no opinion, so discovery reads two
section listings (same WordPress theme as To Vima): ``/apopsi/`` (opinion pieces under
``/YYYY/MM/DD/apopsi/`` and the paper's editorials under ``/YYYY/MM/DD/editorial/``; it
reaches back to 2005, the 2005-2017 pages being few) and ``/interviews/``. Page ``n`` is
``/page/n/``; a page past the end is 404. Each row is a schema.org ``ListItem`` whose
``<meta itemprop="url">`` gives the URL; the date is in the URL path.

Since about mid-2026 the interviews listing also holds interviews filed under news sections
(``/YYYY/MM/DD/life/culture-live/``); their URLs carry no genre, and those sections carry news,
so only the ``/interviews/`` path is sampled. The genre comes from the URL path by the
source's ``genre_rules``; the page's JSON-LD ``NewsArticle`` gives the date (else the URL's)
and title, ``div.inner-main-article`` the text. robots.txt allows the listings and articles
(WordPress defaults, no Crawl-delay).
"""

import re
from collections.abc import Iterator
from datetime import date
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from semval.sampling.adapters.generic import GenericAdapter
from semval.sampling.article import NOT_SAMPLED, Genre, NotSampled, ParsedArticle, ParseError
from semval.sampling.fetch import PoliteFetcher
from semval.sampling.jsonld import find_typed
from semval.sampling.listing import Item, PagedListing, paged_spread, round_robin
from semval.sampling.parsing import clean, iso_date, paragraphs, soup, text_of, url_date

BASE = "https://www.in.gr"
SECTIONS = ("/apopsi/", "/interviews/")
N_PAGES = 8
_HOST = re.compile(r"^(?:www\.)?in\.gr(?::\d+)?$")
_DROP = ".google-widget, .parent__div, .ingr_adunit, script, style"


def page_items(page: BeautifulSoup) -> list[Item]:
    """The listing's ``ListItem`` rows with an article URL (a dated path), each once, with
    the date in its path; the page's own ``ListItem`` is left out. Every section's URL."""
    items: list[Item] = []
    seen: set[str] = set()
    for row in page.select('[itemprop="itemListElement"]'):
        loc = row.select_one('meta[itemprop="url"]')
        url = str(loc.get("content", "")).strip() if loc else ""
        day = url_date(url)
        if day is not None and url not in seen:
            seen.add(url)
            items.append((url, day))
    return items


class Section:
    """One section listing of in.gr, a ``PagedListing``."""

    def __init__(self, path: str) -> None:
        self.path = path

    def page_url(self, n: int) -> str:
        return f"{BASE}{self.path}" if n <= 1 else f"{BASE}{self.path}page/{n}/"

    page_items = staticmethod(page_items)


class InGr(GenericAdapter):
    """Built from the source's ``crawl:`` (its ``genre_rules`` give the genre from the URL
    path). Also ``PagedSections``: ``semval depth --methods paged`` reads each section
    listing."""

    source_id = "gr-in-gr"

    def paged_listings(self) -> list[PagedListing]:
        return [Section(path) for path in SECTIONS]

    def genre_of(self, url: str) -> Genre | NotSampled:
        """The first ``genre_rules`` match on the URL path (on in.gr), else other."""
        parts = urlsplit(url)
        if not _HOST.match(parts.netloc):
            return NOT_SAMPLED
        for pattern, genre in self._rules:
            if pattern.search(parts.path):
                return genre
        return NOT_SAMPLED

    def list_candidates(self, fetcher: PoliteFetcher, since: date, until: date) -> Iterator[str]:
        spreads = (
            paged_spread(fetcher, s.page_url, s.page_items, since, until, N_PAGES)
            for s in self.paged_listings()
        )
        return (u for u in round_robin(spreads) if self.genre_of(u) in set(Genre))

    def parse(self, url: str, html: str) -> ParsedArticle:
        page = soup(html)
        art = find_typed(html, {"NewsArticle", "Article", "OpinionNewsArticle"}) or {}
        day = iso_date(art.get("datePublished")) or url_date(url)
        if day is None:
            raise ParseError(f"no publication date found: {url}")
        body = page.select_one("div.main-content div.inner-main-article")
        return ParsedArticle(
            title=clean(str(art.get("headline") or text_of(page, "h1") or "")),
            date=day,
            genre=self.genre_of(url),
            text=paragraphs(body, "p, blockquote:not(:has(p))", drop=_DROP),
        )
