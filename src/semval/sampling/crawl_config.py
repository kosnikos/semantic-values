"""Per-source crawl settings for generic discovery (sitemaps, include/exclude, dates, genres)."""

from pydantic import BaseModel, ConfigDict, HttpUrl

from semval.sampling.article import Genre, NotSampled

__all__ = ["CrawlConfig", "GenreRule"]


class GenreRule(BaseModel):
    """A URL-path regex that decides a page's genre (``"other"`` means not sampled)."""

    model_config = ConfigDict(extra="forbid")

    pattern: str
    genre: Genre | NotSampled


class CrawlConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sitemaps: list[HttpUrl] = []
    # regexes, re.search on child sitemap URLs: matching sitemaps (tags, authors) are not fetched
    sitemap_exclude: list[str] = []
    include: list[str] = []  # regexes, re.search on the URL path
    exclude: list[str] = []  # regexes, re.search on the URL path
    url_date_regex: str | None = None
    genre_rules: list[GenreRule] = []
    opaque_urls: bool = False
    language: str | None = None
    min_delay_s: float | None = None
