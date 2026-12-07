"""Per-source crawl settings for generic discovery (sitemaps, include/exclude, dates, genres)."""

import re
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator

from semval.sampling.article import Genre, NotSampled

__all__ = ["CrawlConfig", "DateFallback", "GenreRule", "SitemapRange"]

_NUMBERED = "{n}"
# A literal URL path prefix: starts with "/", no wildcard, query or fragment characters;
# optionally after a host of its own ("archive.example.org/online/"). A "?" (a query prefix)
# is allowed only when the source's rules match the query too (``match_query``).
_PREFIX = re.compile(r"^(?:[a-z0-9-]+(?:\.[a-z0-9-]+)+)?/[^*?#\s]*(?:\?[^*#\s]*)?$")


# Where a page's date may be read when the article object, the date meta tags and the
# ``<time>`` of its ``<article>`` give none: the JSON-LD ``WebPage`` ``datePublished`` (Yoast
# emits it on posts that have no article object), or the page's ``<time datetime>`` (the one
# ``time_selector`` names, else the first outside page furniture).
DateFallback = Literal["webpage", "time"]


class GenreRule(BaseModel):
    """A URL-path regex that decides a page's genre (``"other"`` means not sampled)."""

    model_config = ConfigDict(extra="forbid")

    pattern: str
    genre: Genre | NotSampled


class SitemapRange(BaseModel):
    """Sitemap URLs made from a template, for series a site serves but does not list.

    ``{n}``: numbered files from ``start`` to ``end``; with no ``end``, up to the first one
    that cannot be read (404). ``{yyyy}`` with ``{mm}`` (zero-padded) or ``{m}``: one URL per
    month of the discovery window (per year if the template has no month).
    """

    model_config = ConfigDict(extra="forbid")

    template: str
    start: int = 1
    end: int | None = None

    @model_validator(mode="after")
    def _placeholder(self) -> "SitemapRange":
        numbered = _NUMBERED in self.template
        dated = "{yyyy}" in self.template
        if numbered == dated:
            raise ValueError(f"template needs {{n}} or {{yyyy}} (not both): {self.template!r}")
        if self.end is not None and self.end < self.start:
            raise ValueError("end must be >= start")
        return self

    @property
    def numbered(self) -> bool:
        return _NUMBERED in self.template


class CrawlConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sitemaps: list[HttpUrl] = []
    # regexes, re.search on child sitemap URLs: matching sitemaps (tags, authors) are not fetched
    sitemap_exclude: list[str] = []
    sitemap_ranges: list[SitemapRange] = []  # generated start sitemaps (walked after sitemaps)
    include: list[str] = []  # regexes, re.search on the URL path
    exclude: list[str] = []  # regexes, re.search on the URL path
    url_date_regex: str | None = None
    genre_rules: list[GenreRule] = []
    opaque_urls: bool = False
    language: str | None = None
    min_delay_s: float | None = None
    # This source's own ceiling on its share of a country-year's planned pool, in (0, 1]; the
    # plan applies min(its global max_source_share, this). Unlike the global cap it also holds
    # in thin years under cap_exempt_thin.
    max_pool_share: float | None = Field(default=None, gt=0, le=1)
    # Literal URL path prefixes (``/opinion/``) whose captures archive indexes (Wayback, Common
    # Crawl) are asked for; discovery by archive runs only for sources that have them. A
    # prefix may name its own host (``archive.example.org/online/``) for a site's old hosts;
    # without one it is on the host of the source's URL.
    archive_prefixes: list[str] = []
    # The site is gone: its articles exist only as archive captures. Discovery is by the
    # archives alone (no sitemap, listing or robots.txt request to the dead host), and pages
    # are fetched only from their Wayback captures.
    archive_only: bool = False
    # include, exclude, url_date_regex, genre_rules and genre_from_page match the URL path
    # plus its query (``/default.asp?pid=2&ct=13``) instead of the path alone, and archive
    # discovery keeps captures with a query string. For old sites whose article URLs are
    # query strings.
    match_query: bool = False
    # regexes (like genre_rules): URLs that pass include and whose genre the URL cannot tell
    # (an old URL shape with no section in it). They are candidates whose genre the fetched
    # page decides, as for an opaque_urls source, while the source's other URLs keep their
    # genre_rules.
    genre_from_page: list[str] = []
    # Extra places to read the publication date from, in order, for a page the generic parse
    # finds no date on (see ``DateFallback``). Only for sources whose pages were checked to
    # carry the publication date there.
    date_fallbacks: list[DateFallback] = []
    # CSS selector for the element holding the publication ``<time datetime>`` (the element
    # itself or a ``<time>`` inside it), for the ``time`` fallback. Without it, the first
    # ``<time datetime>`` outside page furniture (header, nav, aside, footer, related or
    # card blocks) is taken.
    time_selector: str | None = None

    @field_validator("archive_prefixes")
    @classmethod
    def _literal_prefixes(cls, prefixes: list[str]) -> list[str]:
        for prefix in prefixes:
            if not _PREFIX.match(prefix):
                raise ValueError(f"archive prefix must be a literal path from /: {prefix!r}")
        return prefixes

    @model_validator(mode="after")
    def _archive_settings(self) -> "CrawlConfig":
        if not self.match_query:
            for prefix in self.archive_prefixes:
                if "?" in prefix:
                    raise ValueError(f"archive prefix with a query needs match_query: {prefix!r}")
        if self.archive_only and not self.archive_prefixes:
            raise ValueError("archive_only needs archive_prefixes")
        return self

    def rule_target(self, url: str) -> str:
        """What the URL regexes match: the path, plus ``?query`` if ``match_query``."""
        parts = urlsplit(url)
        if self.match_query and parts.query:
            return f"{parts.path}?{parts.query}"
        return parts.path

    def archive_patterns(self, default_host: str) -> list[tuple[str, str]]:
        """``(host + prefix, prefix)`` per archive prefix: the pattern an archive index is asked
        for, and the prefix as a path (with any query) on that host."""
        out = []
        for prefix in self.archive_prefixes:
            if prefix.startswith("/"):
                out.append((default_host + prefix, prefix))
            else:
                _host, _, path = prefix.partition("/")
                out.append((prefix, "/" + path))
        return out
