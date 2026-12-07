"""Common Crawl discovery (method 3): article URLs from the Common Crawl URL index.

The crawl list (``collinfo.json``) is read once per run (from the HTTP cache when there).
Crawls are named by year (``CC-MAIN-2019-04``); only crawls of the window's years are used,
and of each year only ``crawls_per_year``, evenly spread: Wayback is the main archive method,
and Common Crawl adds URLs it missed, so full coverage is not needed. Each chosen crawl's
CDX API is asked once per archive prefix (``url=<host><prefix>*&output=json``); the answer is
NDJSON, one capture per line, and a 404 ("No Captures found") is an empty answer. Status-200
HTML captures are kept. See ``archive_index`` for how captures become dated URLs.
"""

import json
import logging
import re
from collections import defaultdict
from collections.abc import Iterator
from datetime import date
from urllib.parse import urlencode

from semval.sampling.archive import ArchiveClient, ArchiveUnavailable
from semval.sampling.discovery.archive_index import ArchiveIndexDiscovery, Capture
from semval.sampling.index import DiscoveryMethod

__all__ = ["COLLINFO_URL", "CommonCrawlDiscovery", "choose_crawls", "parse_ndjson"]

log = logging.getLogger(__name__)

COLLINFO_URL = "https://index.commoncrawl.org/collinfo.json"
DEFAULT_CRAWLS_PER_YEAR = 2
_CRAWL_YEAR = re.compile(r"CC-MAIN-(\d{4})")


def choose_crawls(crawls: list[dict], since: date, until: date, per_year: int) -> list[dict]:
    """The crawls of the window's years, at most ``per_year`` each, evenly spread; by id."""
    by_year: dict[int, list[dict]] = defaultdict(list)
    for crawl in crawls:
        match = _CRAWL_YEAR.match(str(crawl.get("id", "")))
        if match is not None and since.year <= int(match[1]) <= until.year:
            by_year[int(match[1])].append(crawl)
    chosen: list[dict] = []
    for year in sorted(by_year):
        members = sorted(by_year[year], key=lambda c: c["id"])
        n, k = len(members), per_year
        chosen += members if n <= k else [members[(2 * j + 1) * n // (2 * k)] for j in range(k)]
    return chosen


def parse_ndjson(body: str) -> list[Capture]:
    """Status-200 HTML captures of a CC index answer (one JSON object per line)."""
    captures: list[Capture] = []
    for line in body.splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        mime = str(rec.get("mime") or rec.get("mime-detected") or "")
        if str(rec.get("status")) == "200" and "html" in mime and rec.get("url"):
            captures.append((str(rec["url"]), str(rec.get("timestamp", ""))))
    return captures


class CommonCrawlDiscovery(ArchiveIndexDiscovery):
    method = DiscoveryMethod.COMMONCRAWL

    def __init__(
        self, *, refresh: bool = False, crawls_per_year: int = DEFAULT_CRAWLS_PER_YEAR
    ) -> None:
        super().__init__(refresh=refresh)
        if crawls_per_year < 1:
            raise ValueError("crawls_per_year must be at least 1")
        self.crawls_per_year = crawls_per_year
        self._crawls: list[dict] | None = None  # collinfo.json, once per run

    def _crawl_list(self, client: ArchiveClient) -> list[dict]:
        """The crawl list; without one (an error or a malformed answer), Common Crawl is
        stopped for the run with status ``error``."""
        if self._crawls is None:
            result = client.get(COLLINFO_URL)
            if client.stopped is not None:
                raise ArchiveUnavailable(client.stopped, COLLINFO_URL, client.reason)
            try:
                crawls = json.loads(result.html) if result.html else None
            except json.JSONDecodeError:
                crawls = None
            if not isinstance(crawls, list):
                log.warning("commoncrawl: no crawl list (%s %s)", result.outcome, result.status)
                raise ArchiveUnavailable("error", COLLINFO_URL, "no crawl list")
            self._crawls = [c for c in crawls if isinstance(c, dict) and c.get("id")]
            log.info("commoncrawl: %d crawls listed", len(self._crawls))
        return self._crawls

    def _captures(
        self, client: ArchiveClient, pattern: str, since: date, until: date
    ) -> Iterator[Capture]:
        chosen = choose_crawls(self._crawl_list(client), since, until, self.crawls_per_year)
        log.info("commoncrawl %s: asking %d crawls", pattern, len(chosen))
        for crawl in chosen:
            api = crawl.get("cdx-api") or f"https://index.commoncrawl.org/{crawl['id']}-index"
            query = urlencode([("url", f"{pattern}*"), ("output", "json")], safe="/:*")
            body = self._body(client, f"{api}?{query}")
            if body is not None:
                yield from parse_ndjson(body)
