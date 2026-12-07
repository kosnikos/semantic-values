"""A config-driven adapter for any source with a ``crawl:`` block. Source-agnostic.

Candidates come from sitemaps (``SitemapDiscovery``). A page is read from its JSON-LD article
object first, then from ``og:``/``article:`` meta tags; the body is JSON-LD ``articleBody`` when
it is long enough, otherwise trafilatura's main-text extraction.
"""

import re
from collections.abc import Iterable, Iterator
from datetime import date
from typing import Any, Protocol
from urllib.parse import urlsplit

from bs4 import BeautifulSoup, Tag

from semval.sampling.article import (
    MIN_TEXT_CHARS,
    NOT_SAMPLED,
    Genre,
    NotSampled,
    ParsedArticle,
    ParseError,
)
from semval.sampling.crawl_config import CrawlConfig
from semval.sampling.discovery import DiscoveredUrl
from semval.sampling.discovery.sitemaps import SitemapDiscovery
from semval.sampling.fetch import PoliteFetcher
from semval.sampling.jsonld import find_typed
from semval.sampling.parsing import clean, iso_date, meta, soup, text_of
from semval.sources import Source

__all__ = ["ARTICLE_TYPES", "DelayRaiser", "GenericAdapter", "apply_politeness"]

ARTICLE_TYPES = frozenset({"NewsArticle", "Article", "OpinionNewsArticle", "Report"})
OPINION_TYPE = "OpinionNewsArticle"
_DATE_META = ("article:published_time", "og:published_time", "og:article:published_time")
_SECTION_META = ("article:section", "og:article:section")


def _types(obj: dict[str, Any]) -> set[str]:
    kind = obj.get("@type")
    return {str(k) for k in kind} if isinstance(kind, list) else {str(kind)}


def _strings(value: object) -> list[str]:
    """A JSON-LD value that may be a string or a list of strings, as a list."""
    items = value if isinstance(value, list) else [value]
    return [clean(v) for v in items if isinstance(v, str) and v.strip()]


def _page_date(art: dict[str, Any], page: BeautifulSoup) -> date | None:
    found = iso_date(art.get("datePublished"))
    for prop in _DATE_META:
        if found is None:
            found = iso_date(meta(page, prop))
    if found is None:
        container = page.find("article")
        time = container.find("time", attrs={"datetime": True}) if container else None
        if isinstance(time, Tag):
            found = iso_date(str(time["datetime"]))
    return found


# Page furniture whose dates are not the piece's own: site header and menus, sidebars, footers,
# related-content and card blocks (other pieces' or events' dates).
_FURNITURE = ("header", "nav", "aside", "footer")
_FURNITURE_CLASS = re.compile(r"related|card|sidebar|widget|teaser|recommend", re.IGNORECASE)


def _in_furniture(el: Tag) -> bool:
    for parent in el.parents:
        if parent.name in _FURNITURE:
            return True
        classes = parent.get("class") if isinstance(parent, Tag) else None
        if classes and any(_FURNITURE_CLASS.search(c) for c in classes):
            return True
    return False


def _publication_time(page: BeautifulSoup, selector: str | None) -> Tag | None:
    """The ``<time datetime>`` that dates the piece: inside (or being) the element
    ``selector`` names, else the first one outside page furniture."""
    if selector:
        holder = page.select_one(selector)
        if not isinstance(holder, Tag):
            return None
        if holder.name == "time" and holder.has_attr("datetime"):
            return holder
        stamp = holder.find("time", attrs={"datetime": True})
        return stamp if isinstance(stamp, Tag) else None
    for stamp in page.find_all("time", attrs={"datetime": True}):
        if isinstance(stamp, Tag) and not _in_furniture(stamp):
            return stamp
    return None


def _title(art: dict[str, Any], page: BeautifulSoup) -> str:
    for candidate in (art.get("headline"), art.get("name"), meta(page, "og:title")):
        if isinstance(candidate, str) and candidate.strip():
            return clean(candidate)
    return text_of(page, "h1") or text_of(page, "title") or ""


def _body(art: dict[str, Any], html: str) -> str:
    body = art.get("articleBody")
    body = body.strip() if isinstance(body, str) else ""
    if len(body) >= MIN_TEXT_CHARS:
        return body
    import trafilatura  # imported here: about 1 s to import, only needed for this fallback

    extracted = trafilatura.extract(
        html, include_comments=False, include_tables=False, favor_precision=True
    )
    # A short articleBody beats nothing: the sampler then counts the page as too short.
    return (extracted or "").strip() or body


class GenericAdapter:
    """A ``SourceAdapter`` for ``source``, driven entirely by its ``CrawlConfig``."""

    def __init__(self, source: Source, config: CrawlConfig) -> None:
        self.source = source
        self.config = config
        self.source_id = source.id
        self._rules = [(re.compile(r.pattern), r.genre) for r in config.genre_rules]

    def discover(self, fetcher: PoliteFetcher, since: date, until: date) -> Iterator[DiscoveredUrl]:
        """Candidate URLs with their dates, date kinds and discovery method."""
        return SitemapDiscovery().discover(self.source, self.config, fetcher, since, until)

    def list_candidates(self, fetcher: PoliteFetcher, since: date, until: date) -> Iterator[str]:
        return (found.url for found in self.discover(fetcher, since, until))

    def genre(self, url: str, art: dict[str, Any], page: BeautifulSoup) -> Genre | NotSampled:
        """OpinionNewsArticle, else the first rule matching the path or a section, else other."""
        if OPINION_TYPE in _types(art):
            return Genre.OPINION
        sections = _strings(art.get("articleSection"))
        sections += [s for prop in _SECTION_META if (s := meta(page, prop))]
        path = urlsplit(url).path
        for pattern, genre in self._rules:
            if pattern.search(path) or any(pattern.search(s) for s in sections):
                return genre
        return NOT_SAMPLED

    def page_date(self, html: str, art: dict[str, Any], page: BeautifulSoup) -> date | None:
        """The publication date: the JSON-LD article's, else the date meta tags, else the
        ``<time>`` in the page's ``<article>``, else the source's ``date_fallbacks`` in order.
        A source's adapter may add fallbacks."""
        found = _page_date(art, page)
        for fallback in self.config.date_fallbacks:
            if found is not None:
                break
            if fallback == "webpage":
                found = iso_date((find_typed(html, {"WebPage"}) or {}).get("datePublished"))
            else:
                stamp = _publication_time(page, self.config.time_selector)
                found = iso_date(str(stamp["datetime"])) if stamp is not None else None
        return found

    def parse(self, url: str, html: str) -> ParsedArticle:
        page = soup(html)
        art = find_typed(html, set(ARTICLE_TYPES)) or {}
        day = self.page_date(html, art, page)
        if day is None:
            raise ParseError(f"no publication date found: {url}")
        text = _body(art, html)
        if not text:
            raise ParseError(f"article body is empty: {url}")
        return ParsedArticle(
            title=_title(art, page), date=day, genre=self.genre(url, art, page), text=text
        )


class DelayRaiser(Protocol):
    """What ``apply_politeness`` needs of a fetcher (``PoliteFetcher`` has it)."""

    def raise_host_delay(self, host_url: str, seconds: float) -> None: ...


def _hosts(source: Source, config: CrawlConfig) -> list[str]:
    """``scheme://host`` of the source's home URL and of each sitemap, deduplicated, in order."""
    out: list[str] = []
    templates = [r.template for r in config.sitemap_ranges]
    for url in [str(source.url), *(str(u) for u in config.sitemaps), *templates]:
        parts = urlsplit(url)
        host = f"{parts.scheme}://{parts.netloc}"
        if host not in out:
            out.append(host)
    return out


def apply_politeness(fetcher: DelayRaiser, sources: Iterable[Source]) -> None:
    """Apply each source's ``crawl.min_delay_s`` to its home and sitemap hosts (spec §5, R6)."""
    for src in sources:
        if src.crawl is not None and src.crawl.min_delay_s is not None:
            for host in _hosts(src, src.crawl):
                fetcher.raise_host_delay(host, src.crawl.min_delay_s)
