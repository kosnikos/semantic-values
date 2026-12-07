"""Protagon (protagon.gr): sitemap discovery from ``crawl:``, its own page parse.

The Yoast post sitemaps list every post, with a ``lastmod`` (a modification date, so depth
dates each child sitemap by one of its articles). The pages carry no article-type JSON-LD,
no ``article:published_time`` and no ``<time>``, so the generic parse finds no date: the page
shows it in the header (``span.generalight``, "16 Νοεμβρίου 2026, 13:15"), and the Yoast
``WebPage`` object has it as ``datePublished`` (in UTC, so a late-evening post can fall on the
next day: the header's local date is taken first). The genre comes from the URL path by the
source's ``genre_rules`` (opinion under ``/apopseis/``; readers' texts under ``/anagnwstes/``;
the daily cartoon ``/apopseis/DD-MM-YYYY-id`` and ``/apopseis/sketch/`` are not sampled).
"""

from typing import Any

from semval.sampling.adapters.generic import GenericAdapter
from semval.sampling.article import ParsedArticle, ParseError
from semval.sampling.jsonld import find_typed
from semval.sampling.parsing import greek_date, iso_date, paragraphs, soup, text_of

# Scripts, ad slots and the two closing "follow Protagon on Google" lines.
_NOT_BODY = (
    "script, style, figure, iframe, div.nomobile, div.center-dfp, div.post-bottom-ads,"
    ' p:has(a[href*="news.google.com"]), p:has(a[href*="google.com/preferences"])'
)


def _webpage(html: str) -> dict[str, Any]:
    return find_typed(html, {"WebPage"}) or {}


class Protagon(GenericAdapter):
    """``GenericAdapter`` discovery (the source's ``crawl:`` sitemaps); dates from the page
    header, genres from the URL path."""

    source_id = "gr-protagon"

    def parse(self, url: str, html: str) -> ParsedArticle:
        page = soup(html)
        day = greek_date(text_of(page, "article span.generalight")) or iso_date(
            _webpage(html).get("datePublished")
        )
        if day is None:
            raise ParseError(f"no publication date found: {url}")
        return ParsedArticle(
            title=text_of(page, "article h1") or text_of(page, "h1") or "",
            date=day,
            genre=self.genre(url, {}, page),  # the crawl: genre_rules on the URL path
            text=paragraphs(page.select_one("article div.content_space"), "p", drop=_NOT_BODY),
        )
