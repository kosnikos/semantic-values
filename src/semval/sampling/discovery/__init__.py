"""URL discovery: how candidate article URLs are found for a source. Source-agnostic."""

from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date
from typing import Literal, Protocol

from semval.sampling.crawl_config import CrawlConfig
from semval.sampling.fetch import PoliteFetcher
from semval.sampling.index import DiscoveryMethod
from semval.sources import Source

__all__ = ["DateKind", "DiscoveredUrl", "Discovery"]

# published = the page's own publication date; url_path = a date in the URL;
# listing = (listing discovery) the day of the dated listing page the URL was on: a
#   publication date, below url_path (the URL's own date) and above sitemap;
# sitemap = the period the listing sitemap is named for (sitemap-2009-03.xml, ?yyyy=2009):
#   archive sitemaps are split by publication period, so this is a publication date to the
#   precision the name gives (the first of the month or year when it names no day);
# sampled_child = (depth only) the date of one article fetched from an otherwise undated child
#   sitemap, given to all its undated URLs: an estimate;
# first_capture = (archive discovery) the earliest capture of the URL in Wayback or Common
#   Crawl: an upper bound on publication, usually within days for news; an estimate;
# modified = a last-modified date (not the article's year); none = no date known.
# Best first: published, url_path, listing, sitemap, sampled_child, first_capture
# (index.DATE_KIND_ORDER).
DateKind = Literal[
    "published", "url_path", "listing", "sitemap", "sampled_child", "first_capture",
    "modified", "none",
]  # fmt: skip


@dataclass(frozen=True)
class DiscoveredUrl:
    url: str
    date: date | None
    date_kind: DateKind
    method: DiscoveryMethod
    # How many URLs this one stands for: above 1 when its sitemap was one of a sample of
    # its siblings (``SitemapDiscovery(max_per_year=...)``), so counts can be scaled up.
    weight: float = 1.0
    sitemap: str | None = field(default=None, compare=False)  # the sitemap that listed it


class Discovery(Protocol):
    def discover(
        self,
        source: Source,
        config: CrawlConfig,
        fetcher: PoliteFetcher,
        since: date,
        until: date,
    ) -> Iterator[DiscoveredUrl]: ...
