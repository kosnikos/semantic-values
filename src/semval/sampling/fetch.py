"""A polite HTTP fetcher: robots.txt, Crawl-delay, honest user-agent, on-disk cache (atomic).

Source-agnostic. Rules (parent spec section 3, tagging spec section 5.5): obey robots.txt for
our own user-agent, wait at least ``MIN_DELAY_FLOOR_S`` (or the host's Crawl-delay, if
longer) between requests to a host, skip pages whose JSON-LD says
``isAccessibleForFree: false`` or that carry a paywall plugin's cut marker (``paywall_marked``),
and never retry or work around a bot challenge: a
challenged host is not requested again. Redirects are followed by hand (at most
``MAX_REDIRECTS``), and each target passes the same robots and delay rules.
"""

import hashlib
import json
import logging
import os
import re
import tempfile
import threading
import time
from collections.abc import Mapping
from contextlib import nullcontext
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Protocol
from urllib.parse import urljoin, urlsplit

from semval.sampling.jsonld import is_not_free
from semval.sampling.robots import RobotsRules, parse_robots
from semval.sampling.transport import REDIRECT_STATUSES, Response, Transport, urllib_transport

__all__ = [
    "BlockReason",
    "FetchOutcome",
    "FetchResult",
    "HostGate",
    "PoliteFetcher",
    "RequestAuth",
    "RequestBudgetExceeded",
    "Response",
    "is_not_free",
    "paywall_marked",
]

log = logging.getLogger(__name__)

USER_AGENT = "semval-research/0.1 (+https://github.com/kosnikos/semantic-values)"
DEFAULT_CACHE_DIR = Path("data/raw/http")
MIN_DELAY_FLOOR_S = 5.0
MAX_REDIRECTS = 5

# A bot challenge: one of these statuses plus one of these markers in the body.
CHALLENGE_STATUSES = frozenset({403, 429, 503})
CHALLENGE_MARKERS = (
    "cf-chl", "challenge-platform", "just a moment", "attention required", "captcha",
    "_incapsula_", "datadome", "px-captcha", "perimeterx", "verify you are human",
    "are you a robot", "access denied", "bot detection",
)  # fmt: skip
# The cut point a paywall plugin leaves in the served HTML, the rest of the text hidden by script
# for non-members: the Steady plugin's empty <div id="steady_paywall"> (or its raw
# ___STEADY_PAYWALL___ placeholder). Only an element's own id attribute with exactly that
# value counts (not data-id, not steady_paywall-x), and only outside <script> and <style>:
# NOT_FREE is permanent, so a false match would lose the page for good.
_PAYWALL_ELEMENT = re.compile(
    r"<[a-z][a-z0-9]*\b[^>]*?(?<![\w-])id\s*=\s*"
    r"(?:\"steady_paywall\"|'steady_paywall'|steady_paywall(?=[\s/>]))",
    re.IGNORECASE,
)
_PAYWALL_PLACEHOLDER = "___STEADY_PAYWALL___"
_SCRIPT_OR_STYLE = re.compile(r"<(script|style)\b.*?</\1\s*>", re.IGNORECASE | re.DOTALL)
# robots.txt statuses that mean "assume everything is disallowed": forbidden, rate limited,
# server error, no response, or a redirect chain that did not end.
_ROBOTS_DISALLOW_ALL = frozenset({401, 403, 429}) | REDIRECT_STATUSES


class FetchOutcome(StrEnum):
    OK = "ok"
    NOT_FREE = "not_free"
    ROBOTS_DISALLOWED = "robots_disallowed"
    HTTP_ERROR = "http_error"
    CHALLENGE = "challenge"


class BlockReason(StrEnum):
    """Why a URL was not requested although nothing is known against the URL itself."""

    HOST_CHALLENGED = "host_challenged"  # the host (or its robots.txt) challenged us before
    ROBOTS_UNREACHABLE = "robots_unreachable"  # robots.txt gave 5xx or no response


@dataclass(frozen=True)
class FetchResult:
    outcome: FetchOutcome
    status: int | None
    html: str | None
    # Set when the outcome comes from the host, not from a response for this URL.
    reason: BlockReason | None = None


class RequestAuth(Protocol):
    """Extra request headers (credentials) for some URLs. The headers go to the transport
    only: never into a log line, the cache key, a cache file or a result."""

    def headers_for(self, url: str) -> Mapping[str, str]: ...


class Clock(Protocol):
    def now(self) -> float: ...
    def sleep(self, seconds: float) -> None: ...


class SystemClock:
    def now(self) -> float:
        return time.monotonic()

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)


class HostGate:
    """Per-host locks, next-request times and challenges shared by the PoliteFetchers of one
    run.

    Fetchers that share a gate never request one host at the same time, and each waits for
    the delay after the others' last request to that host, not only after its own. The delay
    is the largest any of them uses for the host (default, robots Crawl-delay or raised). A
    host that challenged one of them is not requested again by any of them (an archive host is
    asked by every worker of a run).
    """

    def __init__(self) -> None:
        self._guard = threading.Lock()
        self._locks: dict[str, threading.Lock] = {}
        self.next_ok: dict[str, float] = {}
        self.delay: dict[str, float] = {}
        self._challenged: set[str] = set()

    def mark_challenged(self, host: str) -> None:
        with self._guard:
            self._challenged.add(host)

    def challenged(self, host: str) -> bool:
        with self._guard:
            return host in self._challenged

    def lock(self, host: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(host, threading.Lock())

    def raise_delay(self, host: str, seconds: float) -> float:
        """Record ``seconds`` as a delay for ``host``; return the largest recorded."""
        with self._guard:
            self.delay[host] = max(self.delay.get(host, 0.0), seconds)
            return self.delay[host]


def paywall_marked(html: str) -> bool:
    """True if the page holds a paywall plugin's cut marker outside its scripts and styles (the
    text after it is for members, hidden by script): such a page is not free, whatever its
    JSON-LD says."""
    if "steady_paywall" not in html.lower():
        return False  # fast path: most pages never name the plugin
    markup = _SCRIPT_OR_STYLE.sub(" ", html)
    return _PAYWALL_PLACEHOLDER in markup or _PAYWALL_ELEMENT.search(markup) is not None


class RequestBudgetExceeded(RuntimeError):
    """The fetcher's ``max_requests`` is used up."""


def looks_like_challenge(response: Response) -> bool:
    if response.status not in CHALLENGE_STATUSES:
        return False
    body = response.body.lower()
    return any(marker in body for marker in CHALLENGE_MARKERS)


def _host(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def _redirect_target(url: str, response: Response) -> str | None:
    if response.status in REDIRECT_STATUSES and response.location:
        return urljoin(url, response.location)
    return None


class PoliteFetcher:
    def __init__(
        self,
        user_agent: str = USER_AGENT,
        min_delay_s: float = MIN_DELAY_FLOOR_S,
        cache_dir: Path = DEFAULT_CACHE_DIR,
        *,
        transport: Transport = urllib_transport,
        clock: Clock | None = None,
        max_requests: int | None = None,
        host_gate: HostGate | None = None,
        auth: RequestAuth | None = None,
        _allow_below_floor_for_tests: bool = False,
    ) -> None:
        self.user_agent = user_agent
        floor = 0.0 if _allow_below_floor_for_tests else MIN_DELAY_FLOOR_S
        self.min_delay_s = max(min_delay_s, floor)
        self.cache_dir = Path(cache_dir)
        self.transport = transport
        self.clock = clock or SystemClock()
        self.max_requests = max_requests
        self.host_gate = host_gate
        self.auth = auth  # credentials for the URLs it names (see RequestAuth); else none
        self.requests = 0
        self._robots: dict[str, RobotsRules] = {}
        self._delay: dict[str, float] = {}
        self._raised: dict[str, float] = {}  # per-host overrides from raise_host_delay
        self._next_ok: dict[str, float] = {}
        self._challenged: set[str] = set()
        self._not_free: set[str] = set()
        self._robots_unreachable: set[str] = set()

    # -- public -------------------------------------------------------------------------

    def get(self, url: str, *, use_cache: bool = True) -> FetchResult:
        """Fetch ``url``. ``use_cache=False`` skips the cache read (the result is still cached)."""
        cached = self.cached(url) if use_cache else None
        if cached is not None:
            return cached
        if url in self._not_free:
            return FetchResult(FetchOutcome.NOT_FREE, 200, None)
        current = url
        for _ in range(MAX_REDIRECTS + 1):
            blocked = self._precheck(current)
            if blocked is not None:
                return blocked
            response = self._request(_host(current), current)
            if looks_like_challenge(response):
                log.warning(
                    "bot challenge at %s (status %s); host skipped", current, response.status
                )
                self._mark_challenged(_host(current))
                return FetchResult(FetchOutcome.CHALLENGE, response.status, None)
            target = _redirect_target(current, response)
            if target is None:
                break
            log.info("redirect %s -> %s", current, target)
            current = target
        else:
            log.info("more than %d redirects from %s", MAX_REDIRECTS, url)
            return FetchResult(FetchOutcome.HTTP_ERROR, response.status, None)
        if response.status != 200:
            log.info("HTTP %s for %s", response.status, current)
            return FetchResult(FetchOutcome.HTTP_ERROR, response.status or None, None)
        result = self._classify_ok(url, 200, response.body)
        if result.outcome is FetchOutcome.OK:
            self._cache_write(url, response.body)
        return result

    def raise_host_delay(self, host_url: str, seconds: float) -> None:
        """Wait at least ``seconds`` between requests to ``host_url``'s host.

        Never lowers the delay: the effective delay stays the largest of this, the host's
        robots.txt Crawl-delay and the default. Holds whether robots.txt is read before or after.
        """
        host = _host(host_url)
        self._raised[host] = max(self._raised.get(host, 0.0), seconds)
        if self.host_gate is not None:
            self.host_gate.raise_delay(host, seconds)
        if host in self._delay:
            old = self._delay[host]
            new = max(old, seconds)
            self._delay[host] = new
            if host in self._next_ok:
                self._next_ok[host] += new - old

    def robots_sitemaps(self, url: str) -> list[str]:
        """The ``Sitemap:`` lines of the robots.txt of ``url``'s host (cached, polite)."""
        rules = self._robots_for(_host(url))
        return list(rules.sitemaps) if rules is not None else []

    def cache_negative(self, url: str, status: int) -> None:
        """Remember that ``url`` answered ``status`` (a definite "nothing here", such as an
        archive index's 404 "No Captures found"), so a rerun need not ask again."""
        path = self._cache_path(url).with_suffix(".neg")
        _write_atomic(path, json.dumps({"url": url, "status": status}))

    def cached_negative(self, url: str) -> int | None:
        """The status ``cache_negative`` stored for ``url``, or None. Never a request.

        An unreadable entry (cut short by a hard kill before writes were atomic) is a miss, with
        a warning. Fetch once still holds where it matters: a URL whose outcome the URL index
        records is never asked again whatever the cache holds (``IndexedFetcher``); only a
        query kept in the cache alone (an archive discovery query) may be asked once more.
        """
        path = self._cache_path(url).with_suffix(".neg")
        if not path.exists():
            return None
        try:
            return int(json.loads(path.read_text(encoding="utf-8"))["status"])
        except (ValueError, KeyError, TypeError) as err:  # JSONDecodeError, UnicodeDecodeError
            log.warning("unreadable negative cache entry %s (%s); treated as absent", path.name,
                        type(err).__name__)  # fmt: skip
            return None

    def cached(self, url: str) -> FetchResult | None:
        """The cached page for ``url``, classified as ``get`` would, or None. Never a request."""
        body = self._cache_read(url)
        return None if body is None else self._classify_ok(url, 200, body)

    # -- internals ----------------------------------------------------------------------

    def _precheck(self, url: str) -> FetchResult | None:
        """A result if ``url`` must not be requested (challenged host or robots.txt)."""
        host = _host(url)
        if host in self._challenged or (
            self.host_gate is not None and self.host_gate.challenged(host)
        ):
            return FetchResult(FetchOutcome.CHALLENGE, None, None, BlockReason.HOST_CHALLENGED)
        robots = self._robots_for(host)
        if robots is None:  # robots.txt itself was a challenge
            return FetchResult(FetchOutcome.CHALLENGE, None, None, BlockReason.HOST_CHALLENGED)
        if not robots.can_fetch(url):
            log.info("robots.txt disallows %s", url)
            reason = BlockReason.ROBOTS_UNREACHABLE if host in self._robots_unreachable else None
            return FetchResult(FetchOutcome.ROBOTS_DISALLOWED, None, None, reason)
        return None

    def _mark_challenged(self, host: str) -> None:
        self._challenged.add(host)
        if self.host_gate is not None:
            self.host_gate.mark_challenged(host)

    def _classify_ok(self, url: str, status: int, body: str) -> FetchResult:
        if is_not_free(body) or paywall_marked(body):
            log.info("not free (isAccessibleForFree false or a paywall marker): %s", url)
            self._not_free.add(url)
            return FetchResult(FetchOutcome.NOT_FREE, status, None)
        return FetchResult(FetchOutcome.OK, status, body)

    def _request(self, host: str, url: str) -> Response:
        if self.max_requests is not None and self.requests >= self.max_requests:
            raise RequestBudgetExceeded(f"request budget of {self.max_requests} used up")
        gate = self.host_gate
        with gate.lock(host) if gate is not None else nullcontext():  # held through the wait
            next_ok = self._next_ok.get(host, 0.0)
            if gate is not None:
                next_ok = max(next_ok, gate.next_ok.get(host, 0.0))
            wait = next_ok - self.clock.now()
            if wait > 0:
                self.clock.sleep(wait)
            self.requests += 1
            headers = {"User-Agent": self.user_agent}
            if self.auth is not None:
                headers.update(self.auth.headers_for(url))
            response = self.transport(url, headers)
            delay = self._delay.get(host, max(self.min_delay_s, self._raised.get(host, 0.0)))
            self._set_next_ok(host, delay)
        return response

    def _set_next_ok(self, host: str, delay: float) -> None:
        """The next request to ``host`` waits ``delay`` from now (the gate's largest, if any)."""
        if self.host_gate is not None:
            delay = self.host_gate.raise_delay(host, delay)
        when = self.clock.now() + delay
        self._next_ok[host] = when
        if self.host_gate is not None:
            self.host_gate.next_ok[host] = max(self.host_gate.next_ok.get(host, 0.0), when)

    def _fetch_robots(self, host: str) -> Response:
        """GET robots.txt, following at most MAX_REDIRECTS redirects (RFC 9309)."""
        url = f"{host}/robots.txt"
        response = self._request(host, url)
        for _ in range(MAX_REDIRECTS):
            target = _redirect_target(url, response)
            if target is None or looks_like_challenge(response):
                break
            url = target
            response = self._request(_host(url), url)
        return response

    def _robots_for(self, host: str) -> RobotsRules | None:
        if host in self._robots:
            return self._robots[host]
        response = self._fetch_robots(host)
        if looks_like_challenge(response):
            log.warning("bot challenge on %s/robots.txt; host skipped", host)
            self._mark_challenged(host)
            return None
        status = response.status
        if status == 200:
            rules = parse_robots(response.body, self.user_agent)
        elif status in _ROBOTS_DISALLOW_ALL or status >= 500 or status == 0:
            log.info("robots.txt for %s gave %s: assuming full disallow", host, status)
            rules = RobotsRules(disallow_all=True)
            if status == 429 or status >= 500 or status == 0:  # unknown for now, not a refusal
                self._robots_unreachable.add(host)
        else:
            rules = RobotsRules()  # other 4xx, such as 404: no rules
        delay = max(self.min_delay_s, rules.crawl_delay or 0.0, self._raised.get(host, 0.0))
        self._delay[host] = delay
        self._set_next_ok(host, delay)
        self._robots[host] = rules
        return rules

    def _cache_path(self, url: str) -> Path:
        return self.cache_dir / f"{hashlib.sha256(url.encode('utf-8')).hexdigest()}.html"

    def _cache_read(self, url: str) -> str | None:
        """The cached body of ``url``, or None (an unreadable file is a miss, with a warning)."""
        path = self._cache_path(url)
        if not path.exists():
            return None
        try:
            return path.read_text(encoding="utf-8")
        except UnicodeDecodeError:  # cut short by a hard kill before writes were atomic
            log.warning("unreadable cached page %s; treated as absent", path.name)
            return None

    def _cache_write(self, url: str, body: str) -> None:
        """Write the page (then its metadata) whole or not at all: a hard kill never leaves a
        truncated page for fetch once to serve for ever."""
        path = self._cache_path(url)
        _write_atomic(path, body)
        meta = {"url": url, "fetched": time.strftime("%Y-%m-%dT%H:%M:%S")}
        _write_atomic(path.with_suffix(".json"), json.dumps(meta))


def _write_atomic(path: Path, text: str) -> None:
    """Write ``text`` to ``path`` through a temp file in the same directory and
    ``os.replace``, so a reader sees the old file or the whole new one, never a part."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:  # as Path.write_text
            out.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
