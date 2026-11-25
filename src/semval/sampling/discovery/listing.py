"""Listing discovery (depth): article URLs from a source's day listing pages. Source-agnostic.

A source whose adapter is a ``DatedListing`` (``day_url``, ``day_items``) has one listing page
per day. For each year of the window (the current year up to ``until``), ``days_per_year``
days are read, evenly spread (``spaced_dates``); every day when the year's window is that short.
Each page is fetched once through the source's ``PoliteFetcher``, so the HTTP cache makes
reruns free; a 404 or 410 means no listing that day (a count of 0), and is remembered so a rerun
does not ask again. Listing pages are not articles: they are never recorded in the URL index.

Each article URL on a page is dated by its listing day (date kind ``listing``) and carries the
weight ``days in the year's window / days read``, so counts scale to the whole year (an
estimate whenever fewer days were read than the window has). URLs failing the config's
``include`` or matching its ``exclude`` are dropped, as for sitemap URLs.

Three failed day pages in a row (anything but a page or a 404/410: an HTTP error, robots.txt,
a challenge) stop the source's listing for this run with status ``error``; what was read until
then is still given.
"""

import logging
import re
from collections.abc import Iterator
from datetime import date
from typing import Literal
from urllib.parse import urlsplit

from semval.sampling.crawl_config import CrawlConfig
from semval.sampling.discovery import DiscoveredUrl
from semval.sampling.fetch import FetchOutcome, PoliteFetcher
from semval.sampling.index import DiscoveryMethod
from semval.sampling.listing import DatedListing, spaced_dates
from semval.sampling.parsing import soup
from semval.sampling.urls import canonical_url
from semval.sources import Source

__all__ = [
    "DEFAULT_DAYS_PER_YEAR",
    "MAX_FAILURES_IN_A_ROW",
    "ListingDiscovery",
    "ListingStatus",
    "listing_days",
]

log = logging.getLogger(__name__)

DEFAULT_DAYS_PER_YEAR = 24
MAX_FAILURES_IN_A_ROW = 3
NO_LISTING = frozenset({404, 410})  # no listing page that day: a count of 0

# ok; n/a = the source's adapter has no day listing; error = stopped after failed pages.
ListingStatus = Literal["ok", "n/a", "error"]


def listing_days(since: date, until: date, per_year: int) -> list[tuple[int, int, list[date]]]:
    """Per year of the window: ``(year, days in its window, the days to read)``, newest first
    within a year."""
    out = []
    for year in range(since.year, until.year + 1):
        start, end = max(since, date(year, 1, 1)), min(until, date(year, 12, 31))
        window = (end - start).days + 1
        days = list(dict.fromkeys(spaced_dates(start, end, min(per_year, window))))
        out.append((year, window, days))
    return out


class ListingDiscovery:
    """A ``Discovery`` over a ``DatedListing``. After ``discover``: ``status``, ``days_read``
    (pages answered, 404s included), ``urls_found`` (distinct) and ``requests``."""

    method = DiscoveryMethod.LISTING

    def __init__(self, listing: DatedListing, *, days_per_year: int = DEFAULT_DAYS_PER_YEAR):
        if days_per_year < 1:
            raise ValueError("days_per_year must be at least 1")
        self.listing = listing
        self.days_per_year = days_per_year
        self.status: ListingStatus = "ok"
        self.days_read = 0
        self.urls_found = 0
        self.requests = 0

    def discover(
        self,
        source: Source,
        config: CrawlConfig,
        fetcher: PoliteFetcher,
        since: date,
        until: date,
    ) -> Iterator[DiscoveredUrl]:
        self.status, self.days_read, self.urls_found = "ok", 0, 0
        include = [re.compile(p) for p in config.include]
        exclude = [re.compile(p) for p in config.exclude]
        before = fetcher.requests
        seen: set[str] = set()
        failures = 0
        try:
            for year, window, days in listing_days(since, until, self.days_per_year):
                found: list[tuple[str, date]] = []
                answered = 0
                for day in days:
                    urls = self._day(fetcher, day)
                    if urls is None:
                        failures += 1
                        if failures >= MAX_FAILURES_IN_A_ROW:
                            self.status = "error"
                            log.warning("%s: listing stopped after %d failed day pages",
                                        source.id, failures)  # fmt: skip
                            break
                        continue
                    failures = 0
                    answered += 1
                    found += [(u, day) for u in urls if _kept(u, include, exclude)]
                self.days_read += answered
                weight = window / answered if answered else 1.0
                for url, day in found:
                    canonical = canonical_url(url)
                    if canonical not in seen:
                        seen.add(canonical)
                        yield DiscoveredUrl(url, day, "listing", self.method, weight)
                log.info("%s: listing %d: %d of %d days read, %d URLs so far",
                         source.id, year, answered, window, len(seen))  # fmt: skip
                if self.status == "error":
                    break
        finally:
            self.urls_found = len(seen)
            self.requests = fetcher.requests - before

    def _day(self, fetcher: PoliteFetcher, day: date) -> list[str] | None:
        """The URLs on ``day``'s listing page; [] if there is none; None if it failed."""
        url = self.listing.day_url(day)
        if fetcher.cached_negative(url) in NO_LISTING:
            return []
        result = fetcher.get(url)
        if result.outcome is FetchOutcome.OK and result.html is not None:
            return self.listing.day_items(soup(result.html))
        if result.outcome is FetchOutcome.HTTP_ERROR and result.status in NO_LISTING:
            fetcher.cache_negative(url, result.status)
            return []
        log.info("listing %s gave %s %s", url, result.outcome, result.status)
        return None


def _kept(url: str, include: list[re.Pattern[str]], exclude: list[re.Pattern[str]]) -> bool:
    path = urlsplit(url).path
    if include and not any(p.search(path) for p in include):
        return False
    return not any(p.search(path) for p in exclude)
