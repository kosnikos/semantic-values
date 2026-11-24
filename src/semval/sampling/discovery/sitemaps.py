"""Sitemap discovery: candidate article URLs from sitemap files. Source-agnostic.

Start points are ``config.sitemaps`` or else the ``Sitemap:`` lines of robots.txt. Sitemap
indexes are walked recursively, skipping child sitemaps that cannot hold URLs of the window.
Documents are streamed (``iterparse``), so a 50k-URL sitemap is never held as a list. Every
document goes through the PoliteFetcher: robots rules, per-host delay and the HTTP cache apply.
"""

import io
import logging
import re
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from datetime import date
from urllib.parse import urlsplit

from semval.sampling.crawl_config import CrawlConfig
from semval.sampling.discovery import DateKind, DiscoveredUrl
from semval.sampling.fetch import FetchOutcome, PoliteFetcher
from semval.sampling.index import DiscoveryMethod
from semval.sources import Source

__all__ = ["SitemapDiscovery"]

log = logging.getLogger(__name__)

MAX_DEPTH = 5  # sitemap index nesting; real sites use one or two levels

# /2024/03/05/, /2024-03-05, /20240305/ (month and day are 01-12 and 01-31).
_PATH_DATE = re.compile(
    r"(?<!\d)(?P<year>(?:19|20)\d\d)(?:/|-)(?P<month>0[1-9]|1[0-2])(?:/|-)(?P<day>0[1-9]|[12]\d|3[01])(?!\d)"
)
# A year, optionally followed by a month, in a sitemap's path: sitemap-2009-03.xml, /2009/03/.
_NAME_PERIOD = re.compile(
    r"(?<!\d)(?P<year>(?:19|20)\d\d)(?:[-_/.]?(?P<month>0[1-9]|1[0-2]))?(?!\d)"
)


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


class SitemapDiscovery:
    def __init__(self, *, refresh: bool = False) -> None:
        """``refresh`` re-fetches sitemap documents (never articles), bypassing the cache read."""
        self.refresh = refresh

    def discover(
        self,
        source: Source,
        config: CrawlConfig,
        fetcher: PoliteFetcher,
        since: date,
        until: date,
    ) -> Iterator[DiscoveredUrl]:
        starts = [str(u) for u in config.sitemaps] or fetcher.robots_sitemaps(str(source.url))
        if not starts:
            log.info("no sitemaps for %s", source.id)
        include = [re.compile(p) for p in config.include]
        exclude = [re.compile(p) for p in config.exclude]
        date_regex = re.compile(config.url_date_regex) if config.url_date_regex else None
        seen: set[str] = set()
        for start in starts:
            yield from self._walk(
                start, 0, seen, fetcher, since, until, include, exclude, date_regex
            )

    def _walk(
        self,
        url: str,
        depth: int,
        seen: set[str],
        fetcher: PoliteFetcher,
        since: date,
        until: date,
        include: list[re.Pattern[str]],
        exclude: list[re.Pattern[str]],
        date_regex: re.Pattern[str] | None,
    ) -> Iterator[DiscoveredUrl]:
        if url in seen or depth > MAX_DEPTH:
            return
        seen.add(url)
        result = fetcher.get(url, use_cache=not self.refresh)
        if result.outcome is not FetchOutcome.OK or result.html is None:
            log.info("sitemap %s not read: %s", url, result.outcome)
            return
        try:
            for kind, fields in _iter_entries(result.html):
                loc = fields.get("loc")
                if not loc:
                    continue
                if kind == "sitemap":
                    if self._child_in_window(loc, fields.get("lastmod"), since, until):
                        yield from self._walk(
                            loc,
                            depth + 1,
                            seen,
                            fetcher,
                            since,
                            until,
                            include,
                            exclude,
                            date_regex,
                        )
                else:
                    found = self._url_entry(loc, fields, since, until, include, exclude, date_regex)
                    if found is not None:
                        yield found
        except ET.ParseError as err:
            log.warning("malformed sitemap %s skipped: %s", url, err)

    @staticmethod
    def _child_in_window(loc: str, lastmod: str | None, since: date, until: date) -> bool:
        modified = _parse_date(lastmod)
        if modified is not None and modified < since:
            return False  # not modified since the window began: no later articles in it
        match = _NAME_PERIOD.search(urlsplit(loc).path)
        if match is None:
            return True
        year = int(match["year"])
        if match["month"] is None:
            return since.year <= year <= until.year
        return (since.year, since.month) <= (year, int(match["month"])) <= (until.year, until.month)

    @staticmethod
    def _url_entry(
        loc: str,
        fields: dict[str, str],
        since: date,
        until: date,
        include: list[re.Pattern[str]],
        exclude: list[re.Pattern[str]],
        date_regex: re.Pattern[str] | None,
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
            day, kind = _parse_date(fields.get("lastmod")), "modified"
        if day is None:
            kind = "none"
        if (
            kind in ("published", "url_path")
            and day is not None
            and not _in_window(day, since, until)
        ):
            return None
        return DiscoveredUrl(loc, day, kind, DiscoveryMethod.SITEMAP)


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
            if {"year", "month", "day"} <= groups.keys():
                return date(int(groups["year"]), int(groups["month"]), int(groups["day"]))
            ymd = [int(g) for g in match.groups()]
            return date(*ymd) if len(ymd) == 3 else None
        except (ValueError, TypeError):
            continue
    return None


# /20240305/ with no separators.
_COMPACT_DATE = re.compile(
    r"/(?P<year>(?:19|20)\d\d)(?P<month>0[1-9]|1[0-2])(?P<day>0[1-9]|[12]\d|3[01])(?:/|$)"
)
