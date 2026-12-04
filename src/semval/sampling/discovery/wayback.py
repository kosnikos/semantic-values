"""Wayback discovery (method 3): article URLs from the Internet Archive's CDX index.

One query per archive prefix and year (``from=YYYY&to=YYYY``), status-200 HTML captures only,
collapsed by URL key so each URL comes once per year with its earliest capture that year. Pages
of ``page_limit`` rows are chained with ``showResumeKey``. See ``archive_index`` for how
captures become dated URLs, and ``semval.sampling.archive`` for politeness and back-off.
"""

import json
import logging
from collections.abc import Iterator
from datetime import date
from urllib.parse import urlencode

from semval.sampling.archive import WAYBACK_CDX, ArchiveClient
from semval.sampling.discovery.archive_index import ArchiveIndexDiscovery, Capture
from semval.sampling.index import DiscoveryMethod

__all__ = ["WaybackDiscovery", "parse_cdx_page", "wayback_query_url"]

log = logging.getLogger(__name__)

PAGE_LIMIT = 5000
FIELDS = "original,timestamp,statuscode,mimetype"


def wayback_query_url(pattern: str, year: int, limit: int, resume_key: str | None = None) -> str:
    """The CDX query for one year of captures of URLs starting with ``pattern``."""
    params = [
        ("url", f"{pattern}*"), ("from", str(year)), ("to", str(year)), ("output", "json"),
        ("fl", FIELDS), ("filter", "statuscode:200"), ("filter", "mimetype:text/html"),
        ("collapse", "urlkey"), ("limit", str(limit)), ("showResumeKey", "true"),
    ]  # fmt: skip
    if resume_key is not None:
        params.append(("resumeKey", resume_key))
    return f"{WAYBACK_CDX}?{urlencode(params, safe='/:*,')}"


def parse_cdx_page(body: str) -> tuple[list[Capture], str | None]:
    """The captures of one CDX JSON page, and its resume key (None on the last page).

    The first row is the header; after the data rows, an empty row and a one-item row carry
    the resume key when there are more pages.
    """
    try:
        rows = json.loads(body) if body.strip() else []
    except json.JSONDecodeError:
        log.warning("malformed CDX page skipped")
        return [], None
    if not rows:
        return [], None
    header = rows[0]
    try:
        i_url, i_ts = header.index("original"), header.index("timestamp")
    except ValueError:
        log.warning("CDX page without original/timestamp columns: %s", header)
        return [], None
    captures: list[Capture] = []
    resume: str | None = None
    for n, row in enumerate(rows[1:], start=1):
        if not row:
            following = rows[n + 1] if n + 1 < len(rows) else []
            resume = str(following[0]) if following else None
            break
        if len(row) > max(i_url, i_ts):
            captures.append((str(row[i_url]), str(row[i_ts])))
    return captures, resume


class WaybackDiscovery(ArchiveIndexDiscovery):
    method = DiscoveryMethod.WAYBACK

    def __init__(self, *, refresh: bool = False, page_limit: int = PAGE_LIMIT) -> None:
        super().__init__(refresh=refresh)
        if page_limit < 1:
            raise ValueError("page_limit must be at least 1")
        self.page_limit = page_limit

    def _captures(
        self, client: ArchiveClient, pattern: str, since: date, until: date
    ) -> Iterator[Capture]:
        for year in range(since.year, until.year + 1):
            resume: str | None = None
            seen_keys: set[str] = set()
            pages = 0
            while True:
                url = wayback_query_url(pattern, year, self.page_limit, resume)
                body = self._body(client, url)
                if body is None:
                    break
                pages += 1
                captures, resume = parse_cdx_page(body)
                yield from captures
                if resume is None or resume in seen_keys:
                    break
                seen_keys.add(resume)
            log.info("wayback %s %d: %d pages", pattern, year, pages)
