"""Listing discovery (depth): article URLs from a source's day listing pages. Source-agnostic.

A source whose adapter is a ``DatedListing`` (``day_url``, ``day_items``) has one listing page
per day. For each year of the window (the current year up to ``until``), ``days_per_year``
days are read, evenly spread (``spaced_dates``); every day when the year's window is that short.
Each page is fetched once through the source's ``PoliteFetcher``, so the HTTP cache makes
reruns free; a 404 or 410 means no listing that day (a count of 0), and is remembered so a rerun
does not ask again. Listing pages are not articles: they are never recorded in the URL index.

Each article URL on a page is dated by the date in its URL path when it has one (date kind
``url_path``, as for sitemap and archive URLs; dropped if outside the window), else by its
listing day (date kind ``listing``). It carries the weight ``days in the year's window / days
read``, so counts scale to the whole year (an estimate whenever fewer days were read than the
window has). URLs failing the config's ``include`` or matching its ``exclude`` are dropped, as
for sitemap URLs.

A page whose items carry path dates, none within ``NEAR_DAYS`` of the day asked for, is another
day's listing (a site may redirect an empty day to a nearby one): it counts as no listing (0).
A page whose items carry no path date at all cannot be checked and is taken as it is.

Three failed day pages in a row (anything but a page or a 404/410: an HTTP error, robots.txt,
a challenge) stop the source's listing for this run with status ``error``; what was read until
then is still given. The year it stopped in is not scaled (its URLs count once each, weight 1)
and is named in ``cut_year``: its count is a floor, not an estimate of the year.
"""

import logging
import re
from collections.abc import Iterator
from datetime import date
from typing import Literal
from urllib.parse import urlsplit

from semval.sampling.crawl_config import CrawlConfig
from semval.sampling.discovery import DateKind, DiscoveredUrl
from semval.sampling.discovery.sitemaps import _path_date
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
NEAR_DAYS = 1  # a listing page's path-dated items must include one this close to its day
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
    (pages answered, 404s included), ``urls_found`` (distinct), ``requests`` and ``cut_year``
    (the year the listing stopped in with ``error``, counted unscaled; None if none)."""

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
        self.cut_year: int | None = None

    def discover(
        self,
        source: Source,
        config: CrawlConfig,
        fetcher: PoliteFetcher,
        since: date,
        until: date,
    ) -> Iterator[DiscoveredUrl]:
        self.status, self.days_read, self.urls_found, self.cut_year = "ok", 0, 0, None
        include = [re.compile(p) for p in config.include]
        exclude = [re.compile(p) for p in config.exclude]
        date_regex = re.compile(config.url_date_regex) if config.url_date_regex else None
        before = fetcher.requests
        seen: set[str] = set()
        failures = 0
        try:
            for year, window, days in listing_days(since, until, self.days_per_year):
                found: list[tuple[str, date, DateKind]] = []
                answered = 0
                for day in days:
                    urls = self._day(fetcher, day, date_regex)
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
                    for url in urls:
                        if not _kept(url, include, exclude):
                            continue
                        own = _path_date(urlsplit(url).path, date_regex)
                        if own is None:
                            found.append((url, day, "listing"))
                        elif since <= own <= until:
                            found.append((url, own, "url_path"))
                self.days_read += answered
                if self.status == "error" and answered:
                    self.cut_year = year  # a few days are no basis for the year: not scaled
                weight = window / answered if answered and self.cut_year is None else 1.0
                for url, day, kind in found:
                    canonical = canonical_url(url)
                    if canonical not in seen:
                        seen.add(canonical)
                        yield DiscoveredUrl(url, day, kind, self.method, weight)
                log.info("%s: listing %d: %d of %d days read, %d URLs so far",
                         source.id, year, answered, window, len(seen))  # fmt: skip
                if self.status == "error":
                    break
        finally:
            self.urls_found = len(seen)
            self.requests = fetcher.requests - before

    def _day(
        self, fetcher: PoliteFetcher, day: date, date_regex: re.Pattern[str] | None
    ) -> list[str] | None:
        """The URLs on ``day``'s listing page; [] if there is none (or the page is another
        day's); None if it failed."""
        url = self.listing.day_url(day)
        if fetcher.cached_negative(url) in NO_LISTING:
            return []
        result = fetcher.get(url)
        if result.outcome is FetchOutcome.OK and result.html is not None:
            items = self.listing.day_items(soup(result.html))
            dates = [d for u in items if (d := _path_date(urlsplit(u).path, date_regex))]
            if dates and all(abs((d - day).days) > NEAR_DAYS for d in dates):
                log.info("listing %s holds no URL dated near %s: another day's page", url, day)
                return []
            return items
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
