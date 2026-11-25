"""Little White Lies (lwlies.com): sitemap discovery from ``crawl:``, a page-date fallback.

Pieces sit under their section (``/interviews/``, ``/in-conversation/``, ``/first-person/``,
``/long-read/``, ``/reviews/``, ...), so the source's ``genre_rules`` take the URL path. The
page's JSON-LD describes the piece as a ``WebSite`` object (headline, author,
``datePublished``) rather than an article type, and there is no ``article:published_time`` or
``<time>``, so the generic parse finds no date; the ``WebSite`` ``datePublished`` is taken
as a fallback. Pages behind the site's Steady paywall carry its cut marker and are skipped by
the fetcher as not free.
"""

from datetime import date
from typing import Any

from bs4 import BeautifulSoup

from semval.sampling.adapters.generic import GenericAdapter
from semval.sampling.jsonld import find_typed
from semval.sampling.parsing import iso_date


class LittleWhiteLies(GenericAdapter):
    """``GenericAdapter`` discovery and parse; a page with no article date takes the
    ``datePublished`` of its JSON-LD ``WebSite`` object (the piece itself)."""

    source_id = "gb-little-white-lies"

    def page_date(self, html: str, art: dict[str, Any], page: BeautifulSoup) -> date | None:
        piece = find_typed(html, {"WebSite"}) or {}
        return super().page_date(html, art, page) or iso_date(piece.get("datePublished"))
