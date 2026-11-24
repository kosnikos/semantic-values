"""Sitemap discovery: candidate article URLs from sitemap files. Source-agnostic.

Start points are ``config.sitemaps`` or else the ``Sitemap:`` lines of robots.txt. Sitemap
indexes are walked recursively. A sitemap (a start point or an index child) is skipped when it
matches ``config.sitemap_exclude`` or cannot hold URLs of the window: its lastmod is before the
window, or its name or query string (``sitemap-2009-03.xml``, ``?yyyy=2009&mm=03``) dates it
outside the window. URLs whose entry and path carry no date take the period their sitemap
(or the nearest dated index above it) is named for, as date kind ``sitemap``.

With ``max_per_year``, sibling sitemaps dated finer than a year by name or query string are
sampled: at most that many per series and year, evenly spread. Each URL found then carries the
weight (siblings / sampled) to scale counts by. A child dated only by its lastmod is walked in
full: lastmod is when the file last changed (often today for every child), not its period.

Documents are streamed (``iterparse``), so a 50k-URL sitemap is never held as a list. Every
document goes through the PoliteFetcher: robots rules, per-host delay and the HTTP cache apply.
"""

import io
import logging
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from typing import Literal
from urllib.parse import parse_qsl, urlsplit

from semval.sampling.crawl_config import CrawlConfig, SitemapRange
from semval.sampling.discovery import DateKind, DiscoveredUrl
from semval.sampling.fetch import FetchOutcome, PoliteFetcher
from semval.sampling.index import DiscoveryMethod
from semval.sources import Source

__all__ = ["SitemapDiscovery"]

log = logging.getLogger(__name__)

MAX_DEPTH = 5  # sitemap index nesting; real sites use one or two levels
MAX_OPEN_RANGE_MISSES = 3  # an open numbered range stops after this many misses in a row
ReadOutcome = Literal["ok", "gone", "failed"]

# /2024/03/05/, /2024-03-05, /20240305/ (month and day are 01-12 and 01-31).
_PATH_DATE = re.compile(
    r"(?<!\d)(?P<year>(?:19|20)\d\d)(?:/|-)(?P<month>0[1-9]|1[0-2])(?:/|-)(?P<day>0[1-9]|[12]\d|3[01])(?!\d)"
)
# A year, optionally with a month and a day, in a sitemap's name: sitemap-2009-03.xml,
# /2009/03/, /sitemap/2009/3/, /news/200903.xml, sitemap-articles-2009-03-05.xml.
# The year must start the string or follow a separator, so the number of post-sitemap2010.xml
# (the 2010th file of a numbered series) is not read as a year.
_NAME_PERIOD = re.compile(
    r"(?<![^-_/.=])(?P<year>(?:19|20)\d\d)"
    r"(?:[-_/.]?(?P<month>1[0-2]|0?[1-9])(?:[-_/.]?(?P<day>[12]\d|3[01]|0?[1-9]))?)?(?!\d)"
)
# Query-string keys that date a sitemap: ?yyyy=2009&mm=03&dd=05, ?year=2009, ?date=2009-03-01.
_QUERY_YEAR = ("yyyy", "year", "y")
_QUERY_MONTH = ("mm", "month", "m")
_QUERY_DAY = ("dd", "day", "d")
_QUERY_DATE = ("date",)
_QUERY_KEYS = frozenset(_QUERY_YEAR + _QUERY_MONTH + _QUERY_DAY + _QUERY_DATE)


@dataclass(frozen=True)
class _Period:
    """The period a sitemap's name or query string gives it."""

    year: int
    month: int | None
    day: int | None
    series: str  # the sitemap URL with its date taken out: siblings of one series share it


def _dated_urls(spec: SitemapRange, since: date, until: date) -> list[str]:
    """``spec``'s URLs for each month (or year) of the window."""
    monthly = "{mm}" in spec.template or "{m}" in spec.template
    out: list[str] = []
    year, month = since.year, since.month if monthly else 1
    while (year, month) <= (until.year, until.month if monthly else 1):
        url = spec.template.replace("{yyyy}", f"{year:04d}")
        url = url.replace("{mm}", f"{month:02d}").replace("{m}", str(month))
        out.append(url)
        if monthly and month < 12:
            month += 1
        else:
            year, month = year + 1, 1
    return out


def _period_start(period: _Period) -> date:
    """The first day of ``period`` (its day, if it names a valid one)."""
    try:
        return date(period.year, period.month or 1, period.day or 1)
    except ValueError:  # 2009-02-30 and the like
        return date(period.year, period.month or 1, 1)


def _int(text: str | None) -> int | None:
    return int(text) if text and text.isdigit() else None


def _named_period(loc: str) -> _Period | None:
    """The year (and month, day) a sitemap's path or query string names, or None."""
    parts = urlsplit(loc)
    match = _NAME_PERIOD.search(parts.path)
    if match is not None:
        path = parts.path[: match.start()] + "{}" + parts.path[match.end() :]
        series = f"{parts.netloc}{path}?{parts.query}"
        return _Period(int(match["year"]), _int(match["month"]), _int(match["day"]), series)
    pairs = parse_qsl(parts.query, keep_blank_values=True)
    values = {k.lower(): v for k, v in pairs}
    series = f"{parts.netloc}{parts.path}?" + "&".join(
        f"{k}={v}" for k, v in pairs if k.lower() not in _QUERY_KEYS
    )
    year = _int(next((values[k] for k in _QUERY_YEAR if k in values), None))
    if year is not None and 1900 <= year <= 2099:
        month = _int(next((values[k] for k in _QUERY_MONTH if k in values), None))
        day = _int(next((values[k] for k in _QUERY_DAY if k in values), None))
        return _Period(year, month, day, series)
    match = _NAME_PERIOD.search(next((values[k] for k in _QUERY_DATE if k in values), ""))
    if match is not None:
        return _Period(int(match["year"]), _int(match["month"]), _int(match["day"]), series)
    return None


_SITEMAP_NS = ("http://www.sitemaps.org/schemas/sitemap/0.9", "")
_NEWS_NS = "http://www.google.com/schemas/sitemap-news/0.9"


def _namespace(tag: str) -> str:
    return tag[1:].split("}", 1)[0] if tag.startswith("{") else ""


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _parse_date(text: str | None) -> date | None:
    if not text:
        return None
    try:
        return date.fromisoformat(text.strip()[:10])
    except ValueError:
        return None


def _iter_entries(body: str) -> Iterator[tuple[str, dict[str, str]]]:
    """Yield ``(kind, fields)`` per ``<url>`` / ``<sitemap>`` element; clears each as it goes."""
    if "<!DOCTYPE" in body.upper() or "<!ENTITY" in body.upper():
        raise ET.ParseError("DOCTYPE and entity declarations are not accepted in sitemaps")
    for _, elem in ET.iterparse(io.BytesIO(body.encode("utf-8")), events=("end",)):
        kind = _local(elem.tag)
        if kind not in ("url", "sitemap"):
            continue
        fields: dict[str, str] = {}
        for child in elem:  # direct children only: image/video extensions also have loc
            name = _local(child.tag)
            if name in ("loc", "lastmod") and _namespace(child.tag) in _SITEMAP_NS:
                if child.text and name not in fields:
                    fields[name] = child.text.strip()
            elif name == "news" and _namespace(child.tag) == _NEWS_NS:
                for sub in child:
                    is_date = _local(sub.tag) == "publication_date"
                    if is_date and _namespace(sub.tag) == _NEWS_NS and sub.text:
                        fields.setdefault("publication_date", sub.text.strip())
        elem.clear()
        yield kind, fields


def _in_window(day: date, since: date, until: date) -> bool:
    return since <= day <= until


@dataclass(frozen=True)
class _Walk:
    """What one ``discover`` call walks with."""

    source_id: str
    fetcher: PoliteFetcher
    since: date
    until: date
    include: list[re.Pattern[str]]
    exclude: list[re.Pattern[str]]
    sitemap_exclude: list[re.Pattern[str]]
    date_regex: re.Pattern[str] | None


class SitemapDiscovery:
    def __init__(self, *, refresh: bool = False, max_per_year: int | None = None) -> None:
        """``refresh`` re-fetches sitemap documents (never articles), bypassing the cache read.

        ``max_per_year`` caps the sitemaps fetched per series and year among siblings dated
        finer than a year by name or query string (see the module docstring); None walks all.
        """
        if max_per_year is not None and max_per_year < 1:
            raise ValueError("max_per_year must be at least 1")
        self.refresh = refresh
        self.max_per_year = max_per_year
        self.sitemaps_read = 0  # sitemap documents read by the last discover()
        self.urls_found = 0  # URL entries yielded by the last discover()

    def discover(
        self,
        source: Source,
        config: CrawlConfig,
        fetcher: PoliteFetcher,
        since: date,
        until: date,
    ) -> Iterator[DiscoveredUrl]:
        self.sitemaps_read = self.urls_found = 0
        starts = [str(u) for u in config.sitemaps]
        if not starts and not config.sitemap_ranges:
            starts = fetcher.robots_sitemaps(str(source.url))
        if not starts and not config.sitemap_ranges:
            log.info("no sitemaps for %s", source.id)
        walk = _Walk(
            source_id=source.id,
            fetcher=fetcher,
            since=since,
            until=until,
            include=[re.compile(p) for p in config.include],
            exclude=[re.compile(p) for p in config.exclude],
            sitemap_exclude=[re.compile(p) for p in config.sitemap_exclude],
            date_regex=re.compile(config.url_date_regex) if config.url_date_regex else None,
        )
        seen: set[str] = set()
        self._read: dict[str, ReadOutcome] = {}
        for start, weight in self._select(walk, [(u, None) for u in starts]):
            yield from self._walk(walk, start, 0, weight, None, seen)
        for spec in config.sitemap_ranges:
            if spec.numbered:
                yield from self._numbered(walk, spec, seen)
            else:
                months = [(u, None) for u in _dated_urls(spec, since, until)]
                for start, weight in self._select(walk, months):
                    yield from self._walk(walk, start, 0, weight, None, seen)

    def _numbered(
        self, walk: "_Walk", spec: SitemapRange, seen: set[str]
    ) -> Iterator[DiscoveredUrl]:
        """Walk ``spec``'s numbered sitemaps, lazily.

        Without ``end``, the series ends at the first number that is gone (404/410), or after
        ``MAX_OPEN_RANGE_MISSES`` numbers in a row that were filtered out or failed otherwise
        (5xx, challenge, robots): those are skipped and logged, not taken as the end.
        """
        n, misses = spec.start, 0
        while spec.end is None or n <= spec.end:
            url = spec.template.replace("{n}", str(n))
            n += 1
            if url in seen:  # listed by the site's own index too: walked already
                misses = 0
                continue
            if self._select(walk, [(url, None)]):
                yield from self._walk(walk, url, 0, 1.0, None, seen)
                outcome = self._read.get(url, "failed")
            else:
                outcome = "filtered"  # by sitemap_exclude or the window
            if outcome == "ok":
                misses = 0
                continue
            if spec.end is not None:
                continue
            if outcome == "gone":
                log.info("%s: numbered sitemaps end before %s", walk.source_id, url)
                return
            misses += 1
            log.info("%s: numbered sitemap %s %s, skipped", walk.source_id, url, outcome)
            if misses >= MAX_OPEN_RANGE_MISSES:
                log.info(
                    "%s: numbered sitemaps stop at %s: %d misses in a row",
                    walk.source_id, url, misses,
                )  # fmt: skip
                return

    def _walk(
        self,
        walk: _Walk,
        url: str,
        depth: int,
        weight: float,
        period: date | None,
        seen: set[str],
    ) -> Iterator[DiscoveredUrl]:
        """Walk one sitemap; ``period`` is the date an index above it is named for."""
        if url in seen or depth > MAX_DEPTH:
            return
        seen.add(url)
        named = _named_period(url)
        period = _period_start(named) if named is not None else period
        result = walk.fetcher.get(url, use_cache=not self.refresh)
        if result.outcome is FetchOutcome.OK and result.html is not None:
            self._read[url] = "ok"
        elif result.outcome is FetchOutcome.HTTP_ERROR and result.status in (404, 410):
            self._read[url] = "gone"
        else:
            self._read[url] = "failed"
        if self._read[url] != "ok":
            log.info("sitemap %s not read: %s", url, result.outcome)
            return
        self.sitemaps_read += 1
        children: list[tuple[str, str | None]] = []
        try:
            for kind, fields in _iter_entries(result.html):
                loc = fields.get("loc")
                if not loc:
                    continue
                if kind == "sitemap":
                    children.append((loc, fields.get("lastmod")))
                    continue
                found = self._url_entry(
                    loc, fields, walk.since, walk.until, walk.include, walk.exclude,
                    walk.date_regex, weight, period, url,
                )  # fmt: skip
                if found is not None:
                    self.urls_found += 1
                    yield found
        except ET.ParseError as err:
            log.warning("malformed sitemap %s skipped: %s", url, err)
        log.info(
            "%s: sitemap %d read, %d URLs so far: %s",
            walk.source_id, self.sitemaps_read, self.urls_found, url,
        )  # fmt: skip
        for child, child_weight in self._select(walk, children):
            yield from self._walk(walk, child, depth + 1, weight * child_weight, period, seen)

    def _select(
        self, walk: _Walk, children: list[tuple[str, str | None]]
    ) -> list[tuple[str, float]]:
        """The sitemaps of ``children`` to walk, in their order, each with its weight."""
        kept = [
            (i, loc)
            for i, (loc, lastmod) in enumerate(children)
            if not any(p.search(loc) for p in walk.sitemap_exclude)
            and self._child_in_window(loc, lastmod, walk.since, walk.until)
        ]
        weights = dict.fromkeys((i for i, _ in kept), 1.0)
        if self.max_per_year is not None:
            groups: dict[tuple[str, int], list[tuple[int, int, int]]] = defaultdict(list)
            for i, loc in kept:
                period = _named_period(loc)
                if period is not None and period.month is not None:  # finer than a year
                    groups[(period.series, period.year)].append((period.month, period.day or 0, i))
            for (series, year), members in groups.items():
                n, k = len(members), self.max_per_year
                if n <= k:
                    continue
                members.sort()
                chosen = {members[(2 * j + 1) * n // (2 * k)][2] for j in range(k)}
                log.info(
                    "%s: %d sitemaps %s in %d, fetching %d", walk.source_id, n, series, year, k
                )
                for *_, i in members:
                    if i in chosen:
                        weights[i] = n / k
                    else:
                        del weights[i]
        return [(loc, weights[i]) for i, loc in kept if i in weights]

    @staticmethod
    def _child_in_window(loc: str, lastmod: str | None, since: date, until: date) -> bool:
        modified = _parse_date(lastmod)
        if modified is not None and modified < since:
            return False  # not modified since the window began: no later articles in it
        period = _named_period(loc)
        if period is None:
            return True
        if period.month is None:
            return since.year <= period.year <= until.year
        return (since.year, since.month) <= (period.year, period.month) <= (until.year, until.month)

    @staticmethod
    def _url_entry(
        loc: str,
        fields: dict[str, str],
        since: date,
        until: date,
        include: list[re.Pattern[str]],
        exclude: list[re.Pattern[str]],
        date_regex: re.Pattern[str] | None,
        weight: float = 1.0,
        period: date | None = None,
        sitemap: str | None = None,
    ) -> DiscoveredUrl | None:
        path = urlsplit(loc).path
        if include and not any(p.search(path) for p in include):
            return None
        if any(p.search(path) for p in exclude):
            return None
        day: date | None
        kind: DateKind
        day, kind = _parse_date(fields.get("publication_date")), "published"
        if day is None:
            day, kind = _path_date(path, date_regex), "url_path"
        if day is None:
            day, kind = period, "sitemap"
        if day is None:
            day, kind = _parse_date(fields.get("lastmod")), "modified"
        if day is None:
            kind = "none"
        if (
            kind in ("published", "url_path", "sitemap")
            and day is not None
            and not _in_window(day, since, until)
        ):
            return None
        return DiscoveredUrl(loc, day, kind, DiscoveryMethod.SITEMAP, weight, sitemap)


def _path_date(path: str, custom: re.Pattern[str] | None) -> date | None:
    """A date in the URL path: the source's own regex first, then the common forms."""
    for pattern in (custom, _PATH_DATE, _COMPACT_DATE):
        if pattern is None:
            continue
        match = pattern.search(path)
        if match is None:
            continue
        groups = match.groupdict()
        try:
            if {"year", "month"} <= groups.keys():  # a regex without a day: the 1st
                day = int(groups["day"]) if groups.get("day") else 1
                return date(int(groups["year"]), _month(groups["month"]), day)
            ymd = [int(g) for g in match.groups()]
            return date(*ymd) if len(ymd) == 3 else None
        except (ValueError, TypeError):
            continue
    return None


_MONTH_NAMES = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")


def _month(text: str) -> int:
    """A month number from digits or an English name (``03``, ``mar``, ``March``)."""
    if text.isdigit():
        return int(text)
    name = text[:3].lower()
    if name not in _MONTH_NAMES:
        raise ValueError(f"not a month: {text!r}")
    return _MONTH_NAMES.index(name) + 1


# /20240305/ with no separators.
_COMPACT_DATE = re.compile(
    r"/(?P<year>(?:19|20)\d\d)(?P<month>0[1-9]|1[0-2])(?P<day>0[1-9]|[12]\d|3[01])(?:/|$)"
)
