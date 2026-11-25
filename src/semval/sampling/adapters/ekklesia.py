"""Ekklesia (ekklesia.co.uk): sitemap discovery from ``crawl:``, a page-date fallback.

The think tank's commentaries (2006-2021) sit at ``/blog/<slug>/``; since the January 2021
relaunch, posts are ``/YYYY/MM/DD/<slug>/`` with a category (Commentary, Briefing, Stories,
Update) as JSON-LD ``articleSection``. The source's ``genre_rules`` take the path and section.
The ``/blog/`` pages carry no article-type JSON-LD, no ``article:published_time`` and no
``<time>``, so the generic parse finds no date; the Yoast ``WebPage`` object has it as
``datePublished``, taken as a fallback.
"""

from datetime import date
from typing import Any

from bs4 import BeautifulSoup

from semval.sampling.adapters.generic import GenericAdapter
from semval.sampling.jsonld import find_typed
from semval.sampling.parsing import iso_date


class Ekklesia(GenericAdapter):
    """``GenericAdapter`` discovery and parse; a page with no article date takes the Yoast
    ``WebPage`` ``datePublished``."""

    source_id = "gb-ekklesia"

    def page_date(self, html: str, art: dict[str, Any], page: BeautifulSoup) -> date | None:
        webpage = find_typed(html, {"WebPage"}) or {}
        return super().page_date(html, art, page) or iso_date(webpage.get("datePublished"))
