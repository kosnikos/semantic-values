"""LiFO (lifo.gr): the opinion and interview section listings, newest first, page by page.

The Drupal sitemap is undated and holds about one opinion URL in 5,000, so discovery reads the
section listings instead: ``/apopseis`` (Απόψεις: the columns under ``/stiles/``, blogs, guest
editors, ideas and letters; it reaches back to 2008) and ``/prosopa/synenteyjeis``
(interviews). Page ``n`` is ``?page=n-1``; a page past the end lists no article. Each listing
card (an ``<article>`` with a ``<time>``) gives the URL and its publication date.

The URL path gives the genre by the source's ``genre_rules`` (columns, letters, opinion,
interview; the daily reading list ``/stiles/ti-diavazoume-simera`` and anything outside these
sections is not sampled); the page's JSON-LD ``NewsArticle`` gives the date and title,
``div.article__body`` the text. robots.txt allows the listings and articles (Drupal
defaults, no Crawl-delay).
"""

from collections.abc import Iterator
from datetime import date
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from semval.sampling.adapters.generic import GenericAdapter
from semval.sampling.article import NOT_SAMPLED, Genre, NotSampled, ParsedArticle, ParseError
from semval.sampling.fetch import PoliteFetcher
from semval.sampling.jsonld import find_typed
from semval.sampling.listing import Item, PagedListing, paged_spread, round_robin
from semval.sampling.parsing import clean, iso_date, paragraphs, soup, text_of

BASE = "https://www.lifo.gr"
SECTIONS = ("/apopseis", "/prosopa/synenteyjeis")
N_PAGES = 8
_NOT_BODY = "aside, figure, script, style, .article__related"


def page_items(page: BeautifulSoup) -> list[Item]:
    """The listing's cards (an ``<article>`` holding a ``<time>``): the "most read" and other
    side boxes have no date and are left out. Every card's URL, whatever its section."""
    items: list[Item] = []
    seen: set[str] = set()
    for card in page.find_all("article"):
        stamp = card.find("time", attrs={"datetime": True})
        link = card.find("a", href=True)
        if stamp is None or link is None:
            continue
        url = urljoin(f"{BASE}/", str(link["href"]).strip()).split("#")[0]
        if url not in seen:
            seen.add(url)
            items.append((url, iso_date(str(stamp["datetime"]))))
    return items


class Section:
    """One section listing of LiFO, a ``PagedListing``."""

    def __init__(self, path: str) -> None:
        self.path = path

    def page_url(self, n: int) -> str:
        return f"{BASE}{self.path}" if n <= 1 else f"{BASE}{self.path}?page={n - 1}"

    page_items = staticmethod(page_items)


class LiFO(GenericAdapter):
    """Built from the source's ``crawl:`` (its ``genre_rules`` give the genre from the URL
    path). Also ``PagedSections``: ``semval depth --methods paged`` reads each section
    listing."""

    source_id = "gr-lifo"

    def paged_listings(self) -> list[PagedListing]:
        return [Section(path) for path in SECTIONS]

    def genre_of(self, url: str) -> Genre | NotSampled:
        """The first ``genre_rules`` match on the URL path (on lifo.gr), else other."""
        parts = urlsplit(url)
        if parts.netloc not in ("www.lifo.gr", "lifo.gr"):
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
        day = iso_date(art.get("datePublished"))
        if day is None:
            raise ParseError(f"no publication date found: {url}")
        return ParsedArticle(
            title=clean(str(art.get("headline") or text_of(page, "h1") or "")),
            date=day,
            genre=self.genre_of(url),
            text=paragraphs(
                page.select_one("div.article__body"),
                "p, blockquote:not(:has(p))",
                drop=_NOT_BODY,
            ),
        )
