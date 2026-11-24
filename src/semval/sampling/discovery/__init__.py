"""URL discovery: how candidate article URLs are found for a source. Source-agnostic."""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from typing import Literal, Protocol

from semval.sampling.crawl_config import CrawlConfig
from semval.sampling.fetch import PoliteFetcher
from semval.sampling.index import DiscoveryMethod
from semval.sources import Source

__all__ = ["DateKind", "DiscoveredUrl", "Discovery"]

# published = the page's own publication date; url_path = a date in the URL;
# modified = a last-modified date (not the article's year); none = no date known.
DateKind = Literal["published", "modified", "url_path", "none"]


@dataclass(frozen=True)
class DiscoveredUrl:
    url: str
    date: date | None
    date_kind: DateKind
    method: DiscoveryMethod


class Discovery(Protocol):
    def discover(
        self,
        source: Source,
        config: CrawlConfig,
        fetcher: PoliteFetcher,
        since: date,
        until: date,
    ) -> Iterator[DiscoveredUrl]: ...
