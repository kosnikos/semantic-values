"""Archive hosts: the Internet Archive's Wayback Machine and the Common Crawl URL index.

Source-agnostic. Every request goes through a ``PoliteFetcher``, so the archive host's own
robots.txt, the per-host delay (at least 5 s), one request in flight per host and the HTTP
cache apply as for any site. On top of that, ``ArchiveClient`` backs off when the host is
overloaded: a 429 or 503 (or another 5xx, or no response) is retried after 30 s, then 60 s,
doubling up to 10 min; if the host still refuses after the 10-minute wait, the client stops
for the rest of the run (``ArchiveUnavailable("transient")``), so a later run resumes. A
robots.txt that disallows the path, or a bot challenge, also stops the client: never
circumvented. A robots.txt that cannot be read now (429, 5xx, no response) stops it as
``transient``: nothing beyond the robots.txt request is asked while its rules are unknown.

Definite negative answers (404/410: no captures; 400: a query the index rejects) are cached
like pages (``PoliteFetcher.cache_negative``), so a rerun does not ask again; overloaded and
other transient answers never are.

A plain 429/503 is an HTTP error for ``PoliteFetcher``; one whose body carries challenge
markers is a challenge, and is never retried.
"""

import json
import logging
from collections.abc import Iterator
from datetime import date
from typing import Literal
from urllib.parse import urlencode

from semval.sampling.fetch import BlockReason, FetchOutcome, FetchResult, PoliteFetcher

__all__ = [
    "ArchiveClient",
    "ArchiveStatus",
    "ArchiveUnavailable",
    "capture_date",
    "parse_lookup",
    "snapshot_url",
    "wayback_lookup_url",
]

log = logging.getLogger(__name__)

WAYBACK_CDX = "https://web.archive.org/cdx/search/cdx"
WAYBACK_WEB = "https://web.archive.org/web/"
BACKOFF_START_S = 30.0
BACKOFF_MAX_S = 600.0
NEGATIVE_STATUSES = frozenset({400, 404, 410})  # definite answers: cached, never retried

# What an archive method gave for one source: ok; n/a = the source has no archive_prefixes;
# robots = the archive host's robots.txt disallows us; challenge = the archive host challenged
# us; transient = the host stayed overloaded (or unreachable) through the back-off; error = a
# bug or a malformed answer.
ArchiveStatus = Literal["ok", "n/a", "robots", "challenge", "transient", "error"]


class ArchiveUnavailable(Exception):
    """The archive host cannot be asked any more in this run."""

    def __init__(self, status: ArchiveStatus, url: str, detail: str | None = None) -> None:
        super().__init__(f"{status}: {url}" + (f" ({detail})" if detail else ""))
        self.status: ArchiveStatus = status
        self.url = url
        self.detail = detail  # why, in a few words (for the report)


def _backoff_waits() -> Iterator[float]:
    """30, 60, 120, 240, 480, then 600 s (the cap); then no more."""
    wait = BACKOFF_START_S
    while wait < BACKOFF_MAX_S:
        yield wait
        wait *= 2
    yield BACKOFF_MAX_S


def _overloaded(result: FetchResult) -> bool:
    status = result.status
    return result.outcome is FetchOutcome.HTTP_ERROR and (
        not status or status == 429 or status >= 500
    )


class ArchiveClient:
    """GETs on archive hosts through one PoliteFetcher, with back-off; stops when refused."""

    def __init__(self, fetcher: PoliteFetcher, *, refresh: bool = False) -> None:
        self.fetcher = fetcher
        self.refresh = refresh
        self.stopped: ArchiveStatus | None = None
        self.reason: str | None = None  # why it stopped, in a few words

    def get(self, url: str) -> FetchResult:
        """The result for ``url`` (from the cache when there, unless ``refresh``).

        Raises ``ArchiveUnavailable`` once the client is stopped: the back-off ran out (this
        call), or an earlier call met robots.txt or a challenge. A robots or challenge result
        is returned once (so a caller can record it), and stops the client.
        """
        if self.stopped is not None:
            raise ArchiveUnavailable(self.stopped, url, self.reason)
        if not self.refresh and (negative := self.fetcher.cached_negative(url)) is not None:
            return FetchResult(FetchOutcome.HTTP_ERROR, negative, None)
        waits = _backoff_waits()
        while True:
            result = self.fetcher.get(url, use_cache=not self.refresh)
            if result.outcome is FetchOutcome.ROBOTS_DISALLOWED:
                unreachable = result.reason is BlockReason.ROBOTS_UNREACHABLE
                self.stopped = "transient" if unreachable else "robots"
                self.reason = "robots.txt unreadable" if unreachable else "robots.txt disallows"
                log.warning("archive %s: %s; stopped for this run", url, self.stopped)
                return result
            if result.outcome is FetchOutcome.CHALLENGE:
                self.stopped = "challenge"
                self.reason = "bot challenge"
                log.warning("archive %s: bot challenge; stopped for this run", url)
                return result
            if not _overloaded(result):
                if result.outcome is FetchOutcome.HTTP_ERROR and result.status in NEGATIVE_STATUSES:
                    self.fetcher.cache_negative(url, result.status)
                return result
            wait = next(waits, None)
            if wait is None:
                self.stopped = "transient"
                answer = f"HTTP {result.status}" if result.status else "no response"
                self.reason = f"{answer} through the back-off"
                log.warning("archive %s: still %s after back-off; stopped", url, result.status)
                raise ArchiveUnavailable("transient", url, self.reason)
            log.warning("archive %s gave %s; waiting %.0f s", url, result.status, wait)
            self.fetcher.clock.sleep(wait)


def capture_date(timestamp: str) -> date | None:
    """The date of a CDX timestamp (``20190115123456``), or None."""
    try:
        return date(int(timestamp[:4]), int(timestamp[4:6]), int(timestamp[6:8]))
    except (ValueError, TypeError):
        return None


def wayback_lookup_url(url: str) -> str:
    """The CDX query for the earliest status-200 capture of exactly ``url``."""
    params = [("url", url), ("output", "json"), ("fl", "timestamp,original"),
              ("filter", "statuscode:200"), ("limit", "1")]  # fmt: skip
    return f"{WAYBACK_CDX}?{urlencode(params, safe='/:')}"


def parse_lookup(body: str) -> tuple[str, str] | None:
    """``(timestamp, original)`` of a ``wayback_lookup_url`` answer, or None if no capture."""
    try:
        rows = json.loads(body) if body.strip() else []
    except json.JSONDecodeError:
        log.warning("malformed CDX lookup answer")
        return None
    for row in rows[1:]:  # the first row is the header
        if len(row) >= 2:
            return str(row[0]), str(row[1])
    return None


def snapshot_url(timestamp: str, original: str) -> str:
    """The raw capture (``id_``: the page as archived, without the Wayback toolbar)."""
    return f"{WAYBACK_WEB}{timestamp}id_/{original}"
