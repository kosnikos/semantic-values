"""Paged-listing discovery (depth): article URLs from a source's paginated section listing.
Source-agnostic.

A source whose adapter is a ``PagedListing`` (``page_url``, ``page_items``) has one listing
that runs newest first: page 1 holds the newest items, the last page the oldest. Its page index
is close to monotonic in date, so not every page is read:

1. **The end.** Pages 1, 2, 4, 8, ... are read until one is empty (or missing, or a copy of page
   1: a site that ignores a page number past the end) or wholly older than the window; the last
   page with items is then found by bisection between the last full and the first empty page.
   A listing that is still in the window at ``MAX_PAGE`` is cut there.
2. **The years.** A page's date is the median of its items' dates (robust to a few pinned or
   evergreen items). For each year of the window, the pages holding it (those whose date falls
   in the year's part of the window) are found by binary search on page dates; the bounds are
   monotonic, so each search starts where the last one ended.
3. **The sample.** ``pages_per_year`` pages of each year's range are read, evenly spread (every
   page when the range is that short). Every item on them carries the weight ``pages in the
   year's range / pages read``, so counts scale to the whole range (an estimate whenever fewer
   pages were read than the range holds). Items are dated by the date in their URL path when
   they have one (date kind ``url_path``), else by the date the listing shows (date kind
   ``listing``); an item dated outside the window is dropped. An item with no date at all is
   given undated (weight 1, so not scaled) and counted in ``undated``. URLs failing the config's
   ``include`` or matching its ``exclude`` are dropped, as for sitemap URLs.

Pages are fetched once through the source's ``PoliteFetcher`` (the HTTP cache makes reruns
free); a 404 or 410 is the end of the listing, remembered so a rerun does not ask again.
Listing pages are not articles: they are never recorded in the URL index.

Three failed pages in a row (anything but a page or a 404/410: an HTTP error, robots.txt, a
challenge) stop the source's listing for this run with status ``error``; what was read until
then is still given. A year cut short is not scaled (its URLs count once each, weight 1) and is
named in ``cut_year``: its count is a floor, not an estimate of the year.
"""

import logging
import re
from collections.abc import Iterator
from datetime import date, timedelta
from urllib.parse import urlsplit

from semval.sampling.crawl_config import CrawlConfig
from semval.sampling.discovery import DateKind, DiscoveredUrl
from semval.sampling.discovery.listing import (
    MAX_FAILURES_IN_A_ROW,
    NO_LISTING,
    ListingStatus,
    _kept,
)
from semval.sampling.discovery.sitemaps import _path_date
from semval.sampling.fetch import FetchOutcome, PoliteFetcher
from semval.sampling.index import DiscoveryMethod
from semval.sampling.listing import MAX_PAGE, Item, PagedListing
from semval.sampling.parsing import soup
from semval.sampling.urls import canonical_url
from semval.sources import Source

__all__ = ["DEFAULT_PAGES_PER_YEAR", "PagedDiscovery", "spread_pages", "year_windows"]

log = logging.getLogger(__name__)

DEFAULT_PAGES_PER_YEAR = 12
_NEIGHBOURS = 3  # pages tried after an undated or failed one, to date a point of the search


class _Stop(Exception):
    """Three failed pages in a row: the listing stops for this run."""


def year_windows(since: date, until: date) -> list[tuple[int, date, date]]:
    """Per year of the window, oldest first: ``(year, first day, last day)`` within it."""
    return [
        (y, max(since, date(y, 1, 1)), min(until, date(y, 12, 31)))
        for y in range(since.year, until.year + 1)
    ]


def spread_pages(first: int, last: int, k: int) -> list[int]:
    """``k`` page numbers evenly spread over ``first..last`` (both ends included); all of them
    when the range holds no more than ``k``."""
    n = last - first + 1
    if n <= 0:
        return []
    if n <= k:
        return list(range(first, last + 1))
    if k == 1:
        return [first + (n - 1) // 2]
    return list(dict.fromkeys(first + round(i * (n - 1) / (k - 1)) for i in range(k)))


def _median(items: list[Item]) -> date | None:
    dates = sorted(d for _, d in items if d is not None)
    return dates[len(dates) // 2] if dates else None


class PagedDiscovery:
    """A ``Discovery`` over a ``PagedListing``. After ``discover``: ``status``, ``pages_read``
    (pages answered, searches included), ``last_page`` (the listing's last page with items, as
    far as it was looked for), ``urls_found`` (distinct, dated or not), ``undated`` (distinct
    URLs with no date at all), ``requests`` and ``cut_year`` (the year the listing stopped in
    with ``error``, counted unscaled; None if none)."""

    method = DiscoveryMethod.PAGED

    def __init__(self, listing: PagedListing, *, pages_per_year: int = DEFAULT_PAGES_PER_YEAR):
        if pages_per_year < 1:
            raise ValueError("pages_per_year must be at least 1")
        self.listing = listing
        self.pages_per_year = pages_per_year
        self._reset()

    def _reset(self) -> None:
        self.status: ListingStatus = "ok"
        self.pages_read = 0
        self.last_page = 0
        self.urls_found = 0
        self.undated = 0
        self.requests = 0
        self.cut_year: int | None = None
        self._pages: dict[int, list[Item] | None] = {}
        self._failures = 0

    # -- pages

    def _page(self, fetcher: PoliteFetcher, n: int) -> list[Item] | None:
        """Items of page ``n``: [] past the end (404, empty, a copy of page 1), None if it
        failed. Three failures in a row raise ``_Stop``."""
        if n in self._pages:
            return self._pages[n]
        url = self.listing.page_url(n)
        items: list[Item] | None
        if fetcher.cached_negative(url) in NO_LISTING:
            items = []
        else:
            result = fetcher.get(url)
            if result.outcome is FetchOutcome.OK and result.html is not None:
                items = self.listing.page_items(soup(result.html))
                if n > 1 and items and items == self._page(fetcher, 1):
                    items = []  # the page number was ignored: past the end
            elif result.outcome is FetchOutcome.HTTP_ERROR and result.status in NO_LISTING:
                fetcher.cache_negative(url, result.status)
                items = []
            else:
                log.info("paged listing %s gave %s %s", url, result.outcome, result.status)
                items = None
        self._pages[n] = items
        if items is None:
            self._failures += 1
            if self._failures >= MAX_FAILURES_IN_A_ROW:
                raise _Stop
        else:
            self._failures = 0
            self.pages_read += 1
        return items

    def _answered(self, fetcher: PoliteFetcher, n: int) -> tuple[int, list[Item]]:
        """The first page from ``n`` on that answered (a failed page's next stands in for it;
        three failures in a row raise ``_Stop``), and its items."""
        while (items := self._page(fetcher, n)) is None:
            n += 1
        return n, items

    def _date(self, fetcher: PoliteFetcher, n: int, last: int) -> date | None:
        """The date of page ``n`` for the search: its median item date, else that of the next
        page that has one (up to ``_NEIGHBOURS`` on, within ``last``)."""
        for m in range(n, min(n + _NEIGHBOURS, last) + 1):
            day = _median(self._page(fetcher, m) or [])
            if day is not None:
                return day
        return None

    def _end(self, fetcher: PoliteFetcher, since: date) -> int:
        """The last page worth reading: the listing's last page with items, or the first page
        wholly older than ``since`` if that comes first. 0 if page 1 is empty."""
        probe, last_full, first_empty = 1, 0, 0
        while probe <= MAX_PAGE:
            n, items = self._answered(fetcher, probe)
            if not items:
                first_empty = n
                break
            last_full = n
            newest = max((d for _, d in items if d is not None), default=None)
            if newest is not None and newest < since:
                return n  # older than the window: no need to find the true end
            probe = n * 2
        if not first_empty:
            log.info("paged listing still going at page %d: cut there", last_full)
            return last_full
        lo, hi = last_full, first_empty
        while hi - lo > 1:
            n, items = self._answered(fetcher, (lo + hi) // 2)
            if items and n < hi:
                lo = n
            else:
                hi = (lo + hi) // 2  # empty (or only failed pages before the end)
        return lo

    def _first_older(self, fetcher: PoliteFetcher, t: date, lo: int, last: int) -> int:
        """The first page in ``lo..last`` whose date is before ``t`` (``last + 1`` if none):
        binary search, pages being newest first."""
        hi = last + 1
        while lo < hi:
            mid = (lo + hi) // 2
            day = self._date(fetcher, mid, last)
            if day is not None and day < t:
                hi = mid
            else:  # not older, or no date near it: look further on
                lo = mid + 1
        return lo

    # -- discovery

    def discover(
        self,
        source: Source,
        config: CrawlConfig,
        fetcher: PoliteFetcher,
        since: date,
        until: date,
    ) -> Iterator[DiscoveredUrl]:
        self._reset()
        include = [re.compile(p) for p in config.include]
        exclude = [re.compile(p) for p in config.exclude]
        date_regex = re.compile(config.url_date_regex) if config.url_date_regex else None
        before = fetcher.requests
        seen: set[str] = set()
        undated: set[str] = set()
        try:
            last = self.last_page = self._end(fetcher, since)
            if not last:
                return
            # page ranges per year, newest year first: the bounds move monotonically on
            ranges: list[tuple[int, int, int]] = []
            start = self._first_older(fetcher, until + timedelta(days=1), 1, last)
            for y, first_day, _ in reversed(year_windows(since, until)):
                end = self._first_older(fetcher, first_day, start, last)
                ranges.append((y, start, end - 1))
                start = end
            for year, first, end in reversed(ranges):
                wanted = spread_pages(first, end, self.pages_per_year)
                found: list[tuple[str, date | None, DateKind]] = []
                answered = 0
                try:
                    for n in wanted:
                        items = self._page(fetcher, n)
                        if items is None:
                            continue
                        answered += 1
                        found += _dated(items, include, exclude, date_regex, since, until)
                except _Stop:
                    self.status = "error"
                    if answered:
                        self.cut_year = year  # a few pages are no basis for the year
                weight = (end - first + 1) / answered if answered and self.cut_year is None else 1.0
                for url, day, kind in found:
                    canonical = canonical_url(url)
                    if canonical in seen:
                        continue
                    seen.add(canonical)
                    if day is None:
                        undated.add(canonical)
                        yield DiscoveredUrl(url, None, "none", self.method)
                    else:
                        yield DiscoveredUrl(url, day, kind, self.method, weight)
                log.info("%s: paged %d: pages %d-%d, %d of %d read, %d URLs so far",
                         source.id, year, first, end, answered, len(wanted), len(seen))  # fmt: skip
                if self.status == "error":
                    break
        except _Stop:
            self.status = "error"
        finally:
            if self.status == "error":
                log.warning("%s: paged listing stopped after %d failed pages in a row",
                            source.id, MAX_FAILURES_IN_A_ROW)  # fmt: skip
            self.urls_found, self.undated = len(seen), len(undated)
            self.requests = fetcher.requests - before


def _dated(
    items: list[Item],
    include: list[re.Pattern[str]],
    exclude: list[re.Pattern[str]],
    date_regex: re.Pattern[str] | None,
    since: date,
    until: date,
) -> Iterator[tuple[str, date | None, DateKind]]:
    """The kept items with their best date (URL path, else the listing's), within the window."""
    for url, shown in items:
        if not _kept(url, include, exclude):
            continue
        own = _path_date(urlsplit(url).path, date_regex)
        day, kind = (own, "url_path") if own is not None else (shown, "listing")
        if day is None:
            yield url, None, "none"
        elif since <= day <= until:
            yield url, day, kind
