"""New Humanist (newhumanist.org.uk): sitemap discovery from ``crawl:``, genre from the page.

Magazine pieces sit at ``/articles/<slug>/`` (from 2007) and blog posts at
``/YYYY/MM/DD/<slug>/`` (from 2013), so the URL does not tell an essay from a review. The page
names the piece's type in the class list of its ``<article class="article-single ...">``
(WordPress ``article_type-<term>``: ``opinion``, ``qanda``, ``book``, ``film``, ...); a piece
with no type is a feature or essay. Those classes are read as the page's sections, so the
source's ``genre_rules`` decide the genre (reviews and podcasts are not sampled). Date, title
and text come from the generic parse (``article:published_time``, ``og:title``, main text).
"""

from typing import Any

from bs4 import BeautifulSoup

from semval.sampling.adapters.generic import GenericAdapter
from semval.sampling.article import Genre, NotSampled

TYPE_PREFIX = "article_type-"


def article_types(page: BeautifulSoup) -> list[str]:
    """The ``article_type-<term>`` classes of the page's article element."""
    article = page.select_one("article.article-single")
    classes = article.get("class") if article is not None else None
    return [c for c in classes or [] if isinstance(c, str) and c.startswith(TYPE_PREFIX)]


class NewHumanist(GenericAdapter):
    """``GenericAdapter`` discovery and parse; the article-type classes are the sections the
    ``genre_rules`` are matched against (with the URL path)."""

    source_id = "gb-new-humanist"

    def genre(self, url: str, art: dict[str, Any], page: BeautifulSoup) -> Genre | NotSampled:
        return super().genre(url, {**art, "articleSection": article_types(page)}, page)
