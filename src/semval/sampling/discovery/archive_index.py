"""What the archive-index discoveries (Wayback, Common Crawl) share. Source-agnostic.

Archive discovery asks an archive's capture index for every capture under each of the source's
``archive_prefixes`` (literal URL path prefixes), within the window. A capture's timestamp is
when the archive saw the page, not when it was published: a URL dated by its path keeps that
date (``url_path``); any other gets the date of its earliest capture (``first_capture``), an
upper bound on publication and an estimate. Captures are collapsed by canonical URL, keeping
the earliest. Captures with a query string (paging, share and tracking variants; kept when the
source's rules match the query, ``match_query``, for old sites whose article URLs are query
strings), the prefix's own index page, and URLs failing the source's ``include``/``exclude``
are dropped. A prefix may name its own host (an old host of the site).
"""

import logging
import re
from collections import Counter
from collections.abc import Iterable, Iterator
from datetime import date
from urllib.parse import urlsplit

from semval.sampling.archive import (
    ArchiveClient,
    ArchiveStatus,
    ArchiveUnavailable,
    capture_date,
)
from semval.sampling.crawl_config import CrawlConfig
from semval.sampling.discovery import DateKind, DiscoveredUrl
from semval.sampling.discovery.sitemaps import _path_date
from semval.sampling.fetch import FetchOutcome, PoliteFetcher
from semval.sampling.index import DiscoveryMethod, date_kind_rank
from semval.sampling.urls import canonical_url
from semval.sources import Source

__all__ = ["ArchiveIndexDiscovery"]

log = logging.getLogger(__name__)

Capture = tuple[str, str]  # (original URL, CDX timestamp)


class _Collected:
    """The best capture per canonical URL of one source."""

    def __init__(self, config: CrawlConfig, method: DiscoveryMethod, since: date, until: date):
        self.config = config
        self.method = method
        self.since, self.until = since, until
        self.include = [re.compile(p) for p in config.include]
        self.exclude = [re.compile(p) for p in config.exclude]
        self.date_regex = re.compile(config.url_date_regex) if config.url_date_regex else None
        self.best: dict[str, DiscoveredUrl] = {}

    def offer(self, prefix: str, original: str, timestamp: str) -> None:
        parts = urlsplit(original)
        if parts.query and not self.config.match_query:
            return
        path = self.config.rule_target(original)
        if path.rstrip("/") == prefix.rstrip("/"):
            return
        if self.include and not any(p.search(path) for p in self.include):
            return
        if any(p.search(path) for p in self.exclude):
            return
        kind: DateKind = "url_path"
        day = _path_date(path, self.date_regex)
        if day is None:
            kind, day = "first_capture", capture_date(timestamp)
        # A first capture before the window means a publication before it too.
        if day is None or not self.since <= day <= self.until:
            return
        canonical = canonical_url(original)
        held = self.best.get(canonical)
        if held is None or _better(kind, day, held):
            self.best[canonical] = DiscoveredUrl(original, day, kind, self.method)


def _better(kind: DateKind, day: date, held: DiscoveredUrl) -> bool:
    new, old = date_kind_rank(kind), date_kind_rank(held.date_kind)
    if new != old:
        return new < old
    return held.date is not None and day < held.date


class ArchiveIndexDiscovery:
    """A ``Discovery`` over an archive's capture index; subclasses list the captures.

    One instance serves one run: once the archive host refuses (robots.txt, a challenge, or
    overload past the back-off), later sources are not asked, and their ``status`` says why.
    A query the index answered with an error other than "no captures" (such as a 400 or 403)
    makes the source's status ``error``; the URLs the other queries found are still given.
    After each ``discover``: ``status``, ``requests`` (made by it), ``urls_found``, ``failed``
    (queries that gave such an error) and ``detail`` (why it was not ok, in a few words).
    """

    method: DiscoveryMethod

    def __init__(self, *, refresh: bool = False) -> None:
        """``refresh`` re-asks the archive instead of reading answers from the HTTP cache."""
        self.refresh = refresh
        self.status: ArchiveStatus = "n/a"
        self.requests = 0
        self.urls_found = 0
        self.failed = 0
        self.detail: str | None = None
        self._failed_statuses: Counter[int | None] = Counter()
        self._stopped: ArchiveStatus | None = None
        self._stopped_detail: str | None = None

    def discover(
        self,
        source: Source,
        config: CrawlConfig,
        fetcher: PoliteFetcher,
        since: date,
        until: date,
    ) -> Iterator[DiscoveredUrl]:
        self.requests = self.urls_found = self.failed = 0
        self.detail = None
        self._failed_statuses.clear()
        if not config.archive_prefixes:
            self.status = "n/a"
            return
        if self._stopped is not None:
            self.status, self.detail = self._stopped, self._stopped_detail
            log.info("%s: %s not asked (%s earlier in this run)", source.id, self.method,
                     self._stopped)  # fmt: skip
            return
        client = ArchiveClient(fetcher, refresh=self.refresh)
        host = urlsplit(str(source.url)).netloc
        collected = _Collected(config, self.method, since, until)
        before = fetcher.requests
        self.status = "ok"
        try:
            for pattern, prefix in config.archive_patterns(host):
                for original, timestamp in self._captures(client, pattern, since, until):
                    collected.offer(prefix, original, timestamp)
        except ArchiveUnavailable as err:
            self.status = self._stopped = err.status
            self.detail = self._stopped_detail = err.detail
            log.warning("%s: %s stopped: %s", source.id, self.method, err)
        finally:
            self.requests = fetcher.requests - before
        if self.status == "ok" and self.failed:
            self.status = "error"
            codes = sorted(self._failed_statuses, key=lambda c: c or 0)
            answers = ", ".join(f"HTTP {c}" if c else "no answer" for c in codes)
            self.detail = f"{answers} on {self.failed} queries"
            log.warning("%s: %s: %d queries failed", source.id, self.method, self.failed)
        found = sorted(collected.best.values(), key=lambda d: d.url)
        self.urls_found = len(found)
        log.info(
            "%s: %s found %d URLs with %d requests (%s)",
            source.id, self.method, len(found), self.requests, self.status,
        )  # fmt: skip
        yield from found

    def _captures(
        self, client: ArchiveClient, pattern: str, since: date, until: date
    ) -> Iterable[Capture]:
        """Every capture of URLs starting with ``pattern`` (host and prefix) in the window."""
        raise NotImplementedError

    def _body(self, client: ArchiveClient, url: str) -> str | None:
        """The answer to ``url``; None when there is none (404: no captures, or an error, which
        is counted in ``failed``).

        Raises ``ArchiveUnavailable`` when the host refuses (robots.txt, challenge, overload).
        """
        result = client.get(url)
        if result.outcome is FetchOutcome.OK and result.html is not None:
            return result.html
        if client.stopped is not None:
            raise ArchiveUnavailable(client.stopped, url, client.reason)
        if result.status not in (404, 410):
            self.failed += 1
            self._failed_statuses[result.status] += 1
            log.warning("archive %s gave %s %s; skipped", url, result.outcome, result.status)
        return None
