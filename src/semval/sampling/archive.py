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

One client may serve every worker of a run (pool collect, depth's sampled pages): it is
thread-safe, and one call at a time holds it through its requests and back-off waits, so the
host sees one back-off ladder per run, not one per worker, and a stop (robots, challenge,
back-off run out, ``stop``) holds for every worker at once.

Definite negative answers (404/410: no captures; 400: a query the index rejects) are cached
like pages (``PoliteFetcher.cache_negative``), so a rerun does not ask again; overloaded and
other transient answers never are.

A plain 429/503 is an HTTP error for ``PoliteFetcher``; one whose body carries challenge
markers is a challenge, and is never retried. A 401/403 (such as the CDX API's "requires
authorization") is never cached, so a later run with the owner's keys asks again.

Authentication (``ArchiveAuth``): with the Internet Archive keys in the environment
(``IA_S3_ACCESS`` and ``IA_S3_SECRET``), CDX queries on web.archive.org carry
``Authorization: LOW <access>:<secret>``. Snapshot pages, robots.txt and every other host get
no credentials. The keys live only in the header handed to the transport: the cache is keyed
by the URL alone, and the keys are never logged or written.

A capture can be a page the site served in place of the article: an error page, a parked
domain, a cookie wall. ``unusable_capture`` names such a page so it is never taken as text.
"""

import json
import logging
import os
import re
import threading
from collections.abc import Iterator, Mapping
from datetime import date
from typing import Literal
from urllib.parse import urlencode, urlsplit

from bs4 import BeautifulSoup

from semval.config import IA_S3_ACCESS_ENV, IA_S3_SECRET_ENV
from semval.sampling.fetch import BlockReason, FetchOutcome, FetchResult, PoliteFetcher

__all__ = [
    "ArchiveAuth",
    "ArchiveClient",
    "ArchiveStatus",
    "ArchiveUnavailable",
    "capture_date",
    "parse_lookup",
    "snapshot_url",
    "unusable_capture",
    "wayback_lookup_url",
]

log = logging.getLogger(__name__)

WAYBACK_HOST = "web.archive.org"
WAYBACK_CDX = f"https://{WAYBACK_HOST}/cdx/search/cdx"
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


_KEY = re.compile(r"[\x21-\x7e]+")  # printable ASCII, no space: safe in a header


class ArchiveAuth:
    """The owner's Internet Archive keys, sent only on Wayback CDX queries (a ``RequestAuth``).

    Never shown: ``repr`` and ``str`` hide both values, and nothing here logs them.
    """

    __slots__ = ("_access", "_secret")

    def __init__(self, access: str, secret: str) -> None:
        if not access or not secret:
            raise ValueError("both Internet Archive keys are needed")
        if not (_KEY.fullmatch(access) and _KEY.fullmatch(secret)):
            # never echo the value: a CR/LF in a header would make http.client print it
            raise ValueError("Internet Archive keys must not hold whitespace or control characters")
        self._access = access
        self._secret = secret

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "ArchiveAuth | None":
        """The keys from ``IA_S3_ACCESS`` and ``IA_S3_SECRET``, or None unless both are set."""
        env = os.environ if environ is None else environ
        access = env.get(IA_S3_ACCESS_ENV, "").strip()
        secret = env.get(IA_S3_SECRET_ENV, "").strip()
        return cls(access, secret) if access and secret else None

    def headers_for(self, url: str) -> dict[str, str]:
        """The Authorization header for a CDX query on web.archive.org; none for any other URL
        (snapshot pages, robots.txt, other hosts)."""
        parts = urlsplit(url)
        if (
            parts.scheme == "https"
            and parts.netloc == WAYBACK_HOST
            and parts.path.startswith("/cdx/")
        ):
            return {"Authorization": f"LOW {self._access}:{self._secret}"}
        return {}

    def __repr__(self) -> str:
        return "ArchiveAuth(access=<hidden>, secret=<hidden>)"

    __str__ = __repr__

    def __reduce__(self) -> object:  # no pickling: the keys must not be written anywhere
        raise TypeError("ArchiveAuth is not serialisable")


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
    """GETs on archive hosts through one PoliteFetcher, with back-off; stops when refused.

    Thread-safe: workers sharing one client take turns (see the module docstring).
    """

    def __init__(self, fetcher: PoliteFetcher, *, refresh: bool = False) -> None:
        self.fetcher = fetcher
        self.refresh = refresh
        self.stopped: ArchiveStatus | None = None
        self.reason: str | None = None  # why it stopped, in a few words
        self._lock = threading.RLock()  # held by one call through its requests and waits
        self._mine = threading.local()  # requests made by the calling thread

    @property
    def thread_requests(self) -> int:
        """Requests this client made for the calling thread (its worker's share)."""
        return getattr(self._mine, "requests", 0)

    def stop(self, status: ArchiveStatus, reason: str) -> None:
        """Ask nothing more in this run, for any worker (the first reason is kept)."""
        with self._lock:
            if self.stopped is None:
                self.stopped, self.reason = status, reason

    def get(self, url: str) -> FetchResult:
        """The result for ``url`` (from the cache when there, unless ``refresh``).

        Raises ``ArchiveUnavailable`` once the client is stopped: the back-off ran out (this
        call), or an earlier call met robots.txt or a challenge. A robots or challenge result
        is returned once (so a caller can record it), and stops the client.
        """
        with self._lock:
            before = self.fetcher.requests
            try:
                return self._get(url)
            finally:
                self._mine.requests = self.thread_requests + self.fetcher.requests - before

    def _get(self, url: str) -> FetchResult:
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


# A capture that is not the article: the site's error page, a parked or for-sale domain, or a
# cookie wall in front of the text. Matched on the page title (errors) or its visible text.
# A rejected capture is never retried, so only unmistakable forms count: a title part (split at
# " | ", " - ", ": ") that is wholly an error ("404 Not Found", "Error 500", "Σφάλμα 404",
# "Η σελίδα δεν βρέθηκε"), never a title that merely starts with a number.
_CODE = r"(?:40[0134]|410|50[0234])"
_ERROR_PART = re.compile(
    rf"(?:(?:http )?error\s*)?{_CODE}\s*(?:error|not found|forbidden|gone|bad request|"
    r"internal server error|bad gateway|service unavailable|gateway time-?out)|"
    rf"(?:error|σφάλμα)\s*{_CODE}|(?:page|file|document) not found|not found|"
    r"service unavailable|internal server error|(?:η )?σελίδα δεν βρέθηκε|"
    r"(?:η )?σελίδα δεν υπάρχει",
    re.IGNORECASE,
)
_TITLE_PARTS = re.compile(r"\s+[|\-–—:]\s+|\s*\|\s*")
_PARKED = re.compile(
    r"this domain (?:name )?(?:is|may be) for sale|buy this domain|domain is parked|"
    r"parked (?:free|domain)|sedoparking|parkingcrew|hugedomains|domain parking",
    re.IGNORECASE,
)
# the wording of a consent banner, not a mere mention of cookies or consent
_COOKIE_WALL = re.compile(
    r"accept (?:all )?cookies|we use cookies|this (?:web)?site uses cookies|"
    r"cookie (?:settings|preferences|consent)|manage (?:your )?(?:cookie|consent|privacy) "
    r"(?:settings|preferences|choices)|consent to (?:the use of )?cookies|"
    r"αποδοχή (?:όλων|cookies)|αποδέχομαι (?:όλα|τα cookies)|χρησιμοποιούμε cookies|"
    r"χρησιμοποιεί cookies",
    re.IGNORECASE,
)
COOKIE_WALL_MAX_CHARS = 1500  # a cookie notice with this little text around it is a wall


def unusable_capture(html: str) -> str | None:
    """Why an archived capture is not an article page (error page, parked domain, cookie wall),
    or None if it may be one. The adapter still judges the rest (a near-empty placeholder
    fails its minimum text length)."""
    page = BeautifulSoup(html, "html.parser")
    for el in page(["script", "style", "noscript"]):
        el.decompose()
    title = page.title.get_text(" ", strip=True) if page.title else ""
    text = " ".join(page.get_text(" ").split())
    if title and any(_ERROR_PART.fullmatch(part.strip()) for part in _TITLE_PARTS.split(title)):
        return "error page"
    if _PARKED.search(title) or _PARKED.search(text):
        return "parked domain"
    if len(text) < COOKIE_WALL_MAX_CHARS and _COOKIE_WALL.search(text):
        return "cookie wall"
    return None
