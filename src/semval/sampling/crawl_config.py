"""Per-source crawl settings for generic discovery (sitemaps, include/exclude, dates, genres)."""

import re

from pydantic import BaseModel, ConfigDict, HttpUrl, field_validator, model_validator

from semval.sampling.article import Genre, NotSampled

__all__ = ["CrawlConfig", "GenreRule", "SitemapRange"]

_NUMBERED = "{n}"
# A literal URL path prefix: starts with "/", no wildcard, query or fragment characters.
_PREFIX = re.compile(r"^/[^*?#\s]*$")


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
    # Literal URL path prefixes (``/opinion/``) whose captures archive indexes (Wayback, Common
    # Crawl) are asked for; discovery by archive runs only for sources that have them.
    archive_prefixes: list[str] = []

    @field_validator("archive_prefixes")
    @classmethod
    def _literal_prefixes(cls, prefixes: list[str]) -> list[str]:
        for prefix in prefixes:
            if not _PREFIX.match(prefix):
                raise ValueError(f"archive prefix must be a literal path from /: {prefix!r}")
        return prefixes
