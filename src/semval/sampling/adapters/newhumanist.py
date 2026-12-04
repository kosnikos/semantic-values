"""New Humanist (newhumanist.org.uk): sitemap discovery from ``crawl:``, genre from the page.

Magazine pieces sit at ``/articles/<slug>/`` (from 2007) and blog posts at
``/YYYY/MM/DD/<slug>/`` (from 2013), so the URL does not tell an essay from a review. The page
names the piece's type in the class list of its ``<article class="article-single ...">``
(WordPress ``article_type-<term>``: ``opinion``, ``qanda``, ``book``, ``film``, ...); a piece
with no type is a feature or essay. Those classes are read as the page's sections, so the
source's ``genre_rules`` decide the genre (reviews and podcasts are not sampled). Date, title
and text come from the generic parse (``article:published_time``, ``og:title``, main text).

The print back catalogue was loaded into the site on 2007-05-31, and every piece loaded then
(606 of the 2,794 ``/articles/`` entries) carries that day as its published time; the page
shows no other date (no issue date or link). That day is therefore not taken as a
publication date: such a page has no date and does not parse (``ParseError``, recorded as a
parse error), so a 1998 essay never enters the pool as 2007. A piece really published that
day would be lost too; there is no way to tell the two apart from the page.
"""

from datetime import date
from typing import Any

from bs4 import BeautifulSoup

from semval.sampling.adapters.generic import GenericAdapter
from semval.sampling.article import Genre, NotSampled

TYPE_PREFIX = "article_type-"
# The day the print back catalogue was loaded: a load date, not a publication date.
LOAD_DATE = date(2007, 5, 31)


def article_types(page: BeautifulSoup) -> list[str]:
    """The ``article_type-<term>`` classes of the page's article element."""
    article = page.select_one("article.article-single")
    classes = article.get("class") if article is not None else None
    return [c for c in classes or [] if isinstance(c, str) and c.startswith(TYPE_PREFIX)]


class NewHumanist(GenericAdapter):
    """``GenericAdapter`` discovery and parse; the article-type classes are the sections the
    ``genre_rules`` are matched against (with the URL path); the load date is no date."""

    source_id = "gb-new-humanist"

    def page_date(self, html: str, art: dict[str, Any], page: BeautifulSoup) -> date | None:
        """The generic page date, unless it is the back-catalogue load date (then None)."""
        day = super().page_date(html, art, page)
        return None if day == LOAD_DATE else day

    def genre(self, url: str, art: dict[str, Any], page: BeautifulSoup) -> Genre | NotSampled:
        return super().genre(url, {**art, "articleSection": article_types(page)}, page)
