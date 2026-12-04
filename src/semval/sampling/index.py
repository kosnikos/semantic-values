"""The persistent URL index: every article URL found, how, and what fetching it gave.

Source-agnostic. Fetch once (spec 2.5, 5b): a canonical URL is requested at most once, ever,
across sources, discovery methods and runs. Only transient failures (5xx, timeouts,
connection errors) are retried, on later runs, up to ``MAX_TRANSIENT_ATTEMPTS`` times.

The index is a local SQLite file (git-ignored, like the HTTP cache); its committed form is the
sample and pool references. One ``UrlIndex`` may be shared by threads: its connection is guarded
by a lock. The file is in WAL mode with a busy timeout, so other connections (processes) can
read while one writes.

A URL's ``date`` is the best one any discovery method gave, by its ``date_kind``: published,
url_path, listing (the day listing page it was on), sitemap, sampled_child, then first_capture
(the earliest archive capture: an upper bound on publication); among first captures, the
earliest. A ``sampled_child`` date (depth: the date of one article fetched from an otherwise
undated child sitemap, recorded on every URL that child counts) is an estimate; a newer dating
of the child replaces it. The pool picks candidates by it, but a page's own date (``page_date``)
always decides its year. A date stored without a kind (by an older run, ``semval sample`` or the backfill)
ranks with ``sitemap``: a publication date of unknown precision, below ``published``,
``url_path`` and ``listing``, above ``sampled_child`` and ``first_capture``.
A URL whose live page is gone can be fetched from its Wayback capture
(``IndexedFetcher.get_or_archived``); the outcome is recorded under the original URL with
``archived`` set. While the archive gives no definite answer, the live outcome stays GONE and
``archive_tries`` counts the attempts (NULL: no archive attempt is due). The URLs of an
archive-only source (``crawl.archive_only``: its site is gone) are never requested live: they
are recorded GONE without a request and fetched from the archive straight away.
"""

import functools
import hashlib
import json
import logging
import sqlite3
import threading
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from enum import StrEnum
from pathlib import Path
from types import TracebackType
from typing import Concatenate, ParamSpec, Self, TypeVar
from urllib.parse import urlsplit

import yaml

from semval.sampling.archive import (
    ArchiveClient,
    ArchiveUnavailable,
    parse_lookup,
    snapshot_url,
    unusable_capture,
    wayback_lookup_url,
)
from semval.sampling.article import Genre
from semval.sampling.fetch import (
    DEFAULT_CACHE_DIR,
    BlockReason,
    FetchOutcome,
    FetchResult,
    PoliteFetcher,
    RequestBudgetExceeded,
)
from semval.sampling.urls import canonical_url, declared_canonical
from semval.sources import Source, is_open

__all__ = [
    "DEFAULT_INDEX_PATH",
    "DiscoveryMethod",
    "FetchStatus",
    "IndexedFetcher",
    "UrlIndex",
    "UrlRecord",
    "backfill",
    "status_for",
]

log = logging.getLogger(__name__)

DEFAULT_INDEX_PATH = Path("data/index/urls.sqlite")
BUSY_TIMEOUT_MS = 30_000
MAX_TRANSIENT_ATTEMPTS = 3
MAX_ARCHIVE_TRIES = 3  # archive attempts for a gone page, as for transient failures
UNKNOWN_SOURCE = "unknown"  # backfilled cache URLs on a host no known document is on
# Date kinds, best first (see semval.sampling.discovery.DateKind). A date stored without a
# kind ranks with "sitemap": a publication date of unknown precision.
DATE_KIND_ORDER = ("published", "url_path", "listing", "sitemap", "sampled_child", "first_capture")
_LEGACY_RANK = DATE_KIND_ORDER.index("sitemap")


def date_kind_rank(kind: str | None) -> int:
    """Lower is better; kinds that are not publication-date estimates rank last."""
    if kind is None:
        return _LEGACY_RANK
    return DATE_KIND_ORDER.index(kind) if kind in DATE_KIND_ORDER else len(DATE_KIND_ORDER)


class DiscoveryMethod(StrEnum):
    LISTING = "listing"  # day listings (DatedListing)
    PAGED = "paged"  # paginated section listings (PagedListing)
    SITEMAP = "sitemap"
    WAYBACK = "wayback"
    COMMONCRAWL = "commoncrawl"
    BACKFILL = "backfill"


class FetchStatus(StrEnum):
    """What fetching (and parsing) a URL gave. All but PENDING and TRANSIENT are permanent."""

    PENDING = "pending"
    OK = "ok"
    GONE = "gone"  # 404/410, any other non-200 status, or too many redirects
    NOT_FREE = "not_free"
    CHALLENGE = "challenge"
    ROBOTS = "robots"
    TRANSIENT = "transient"  # network error, 408, 429, 5xx
    OUT_OF_SCOPE = "out_of_scope"
    WRONG_GENRE = "wrong_genre"
    PARSE_ERROR = "parse_error"
    TOO_SHORT = "too_short"
    DUPLICATE_TEXT = "duplicate_text"


_RETRYABLE = frozenset({FetchStatus.PENDING, FetchStatus.TRANSIENT})
# What parsing a fetched page gave: the statuses ``semval index reset`` may set back to PENDING
# after an adapter fix. The fetch outcomes (gone, not free, challenge, robots) are never reset;
# OK only on request (``include_ok``: re-parse held pages after an adapter fix).
RESETTABLE = (
    FetchStatus.PARSE_ERROR,
    FetchStatus.TOO_SHORT,
    FetchStatus.WRONG_GENRE,
    FetchStatus.OUT_OF_SCOPE,
)


@dataclass(frozen=True)
class UrlRecord:
    canonical: str
    url: str  # the first URL found for it: the one to fetch
    source_id: str
    status: FetchStatus
    attempts: int
    date: date | None  # the date a discovery method gave
    page_date: date | None  # the date the page itself gave
    genre: str | None
    doc_id: str | None
    text_sha256: str | None
    alias_of: str | None  # the canonical URL the page declared (rel=canonical)
    methods: frozenset[DiscoveryMethod]
    date_kind: str | None = None  # how ``date`` was found (None: by an older run, unknown)
    archived: bool = False  # the status is that of the Wayback capture (the live page is gone)
    # Archive attempts that got no definite answer for a gone page; None: none due.
    archive_tries: int | None = None


_SCHEMA = """
CREATE TABLE IF NOT EXISTS urls (
    canonical TEXT PRIMARY KEY,
    url TEXT NOT NULL,
    source_id TEXT NOT NULL,
    status TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    date TEXT,
    page_date TEXT,
    genre TEXT,
    doc_id TEXT,
    text_sha256 TEXT,
    alias_of TEXT,
    first_seen TEXT NOT NULL,
    updated TEXT NOT NULL,
    date_kind TEXT,
    archived INTEGER NOT NULL DEFAULT 0,
    archive_tries INTEGER
);
CREATE TABLE IF NOT EXISTS methods (
    canonical TEXT NOT NULL,
    method TEXT NOT NULL,
    PRIMARY KEY (canonical, method)
);
CREATE INDEX IF NOT EXISTS urls_text ON urls (text_sha256);
CREATE INDEX IF NOT EXISTS urls_source ON urls (source_id);
"""
_COLUMNS = ("canonical, url, source_id, status, attempts, date, page_date, genre, doc_id, "
            "text_sha256, alias_of, date_kind, archived, archive_tries")  # fmt: skip
# Columns added after the first schema: added in place to an older file when it is opened.
_ADDED_COLUMNS = (
    ("date_kind", "TEXT"),
    ("archived", "INTEGER NOT NULL DEFAULT 0"),
    ("archive_tries", "INTEGER"),
)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _iso(d: date | None) -> str | None:
    return d.isoformat() if d is not None else None


def _date(s: str | None) -> date | None:
    return date.fromisoformat(s) if s else None


_P = ParamSpec("_P")
_R = TypeVar("_R")


def _locked(
    method: Callable[Concatenate["UrlIndex", _P], _R],
) -> Callable[Concatenate["UrlIndex", _P], _R]:
    """Run ``method`` holding the index's lock (one statement sequence at a time)."""

    @functools.wraps(method)
    def wrapper(self: "UrlIndex", *args: _P.args, **kwargs: _P.kwargs) -> _R:
        with self._lock:
            return method(self, *args, **kwargs)

    return wrapper


class UrlIndex:
    def __init__(self, path: Path = DEFAULT_INDEX_PATH) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(
            self.path, timeout=BUSY_TIMEOUT_MS / 1000, check_same_thread=False
        )
        self._db.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
        self._db.execute("PRAGMA journal_mode = WAL")
        self._db.execute("PRAGMA synchronous = NORMAL")
        self._db.executescript(_SCHEMA)
        self._migrate()

    def _migrate(self) -> None:
        """Add the columns an older index file lacks (ALTER TABLE; the rows are kept)."""
        for name, ddl in _ADDED_COLUMNS:
            if name in self._columns():
                continue
            log.info("URL index %s: adding column %s", self.path, name)
            try:
                with self._db:
                    self._db.execute(f"ALTER TABLE urls ADD COLUMN {name} {ddl}")
            except sqlite3.OperationalError:
                if name not in self._columns():  # not another process adding it first
                    raise
                log.info("URL index %s: column %s added by another process", self.path, name)

    def _columns(self) -> set[str]:
        return {row[1] for row in self._db.execute("PRAGMA table_info(urls)")}

    @_locked
    def close(self) -> None:
        self._db.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    # -- writes -------------------------------------------------------------------------

    @_locked
    def add(
        self,
        url: str,
        source_id: str,
        method: DiscoveryMethod,
        date: date | None = None,
        date_kind: str | None = None,
    ) -> str:
        """Add ``url`` (PENDING if new) and the method that found it; return its canonical form.

        A URL found again keeps its first source and URL; its methods accumulate, and its date
        becomes the best one given (see the module docstring).
        """
        with self._db:
            return self._add(url, source_id, method, date, date_kind, _now())

    def _add(
        self,
        url: str,
        source_id: str,
        method: DiscoveryMethod,
        day: date | None,
        kind: str | None,
        now: str,
    ) -> str:
        canonical = canonical_url(url)
        kind = kind if day is not None else None
        inserted = self._db.execute(
            "INSERT OR IGNORE INTO urls (canonical, url, source_id, status, date, date_kind,"
            " first_seen, updated) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (canonical, url, source_id, FetchStatus.PENDING, _iso(day), kind, now, now),
        ).rowcount
        if day is not None and not inserted:
            old_day, old_kind = self._db.execute(
                "SELECT date, date_kind FROM urls WHERE canonical = ?", (canonical,)
            ).fetchone()
            if _better_date(day, kind, _date(old_day), old_kind):
                self._db.execute(
                    "UPDATE urls SET date = ?, date_kind = ? WHERE canonical = ?",
                    (_iso(day), kind, canonical),
                )
        self._db.execute(
            "INSERT OR IGNORE INTO methods (canonical, method) VALUES (?, ?)",
            (canonical, str(method)),
        )
        return canonical

    @_locked
    def set_dates(self, items: Iterable[tuple[str, date]], kind: str) -> None:
        """Give each indexed ``(canonical, date)`` that date, of ``kind``, where it is better
        than the stored one (the rule of ``add``). One UPDATE per URL, in one transaction; no
        method is added and unknown URLs are left out."""
        rank = date_kind_rank(kind)
        kept = DATE_KIND_ORDER[: rank + 1]  # kinds as good or better: kept, but see ``same``
        legacy = "1" if rank < _LEGACY_RANK else "0"  # a date stored without a kind
        same = {"sampled_child": "date != ?", "first_capture": "? < date"}.get(kind)
        marks = ",".join("?" * len(kept))
        sql = (
            "UPDATE urls SET date = ?, date_kind = ? WHERE canonical = ? AND (date IS NULL"
            f" OR (date_kind IS NULL AND {legacy}) OR date_kind NOT IN ({marks})"
            + (f" OR (date_kind = ? AND {same})" if same else "")
            + ")"
        )

        def args(canonical: str, day: date) -> tuple:
            extra = (kind, day.isoformat()) if same else ()
            return (day.isoformat(), kind, canonical, *kept, *extra)

        with self._db:
            self._db.executemany(sql, (args(c, d) for c, d in items))

    @_locked
    def add_many(
        self,
        items: Iterable[
            tuple[str, str, DiscoveryMethod, date | None]
            | tuple[str, str, DiscoveryMethod, date | None, str | None]
        ],
    ) -> dict[str, tuple[date | None, str | None]]:
        """``add`` each ``(url, source_id, method, date[, date_kind])`` in one transaction.

        Returns each canonical URL with the page date and genre already recorded for it.
        """
        now = _now()
        out: dict[str, tuple[date | None, str | None]] = {}
        with self._db:
            for url, source_id, method, day, *kind in items:
                canonical = self._add(url, source_id, method, day, kind[0] if kind else None, now)
                found = self._db.execute(
                    "SELECT page_date, genre FROM urls WHERE canonical = ?", (canonical,)
                ).fetchone()
                out[canonical] = (_date(found[0]), found[1])
        return out

    @_locked
    def record(
        self,
        canonical: str,
        status: FetchStatus,
        *,
        doc_id: str | None = None,
        text_sha256: str | None = None,
        page_date: date | None = None,
        genre: str | None = None,
        alias_of: str | None = None,
        archived: bool | None = None,
    ) -> None:
        """Set the status of an indexed URL; the keyword fields, when given, replace theirs.

        TRANSIENT adds an attempt. A final status recorded for an alias is recorded for the
        URL it is an alias of too, so the two hold one outcome and one document. ``archived``
        (the outcome is the Wayback capture's) is set on this URL only.
        """
        row = self.row(canonical)
        if row is None:
            raise KeyError(f"not in the URL index: {canonical}")
        fields = (doc_id, text_sha256, _iso(page_date), genre)
        with self._db:
            self._update(canonical, status, fields, alias_of, archived)
            target = alias_of or row.alias_of
            if target and target != canonical and status not in _RETRYABLE:
                self._update(target, status, fields, None, None)

    @_locked
    def reset(
        self,
        source_id: str,
        statuses: Iterable[FetchStatus],
        *,
        since: date | None = None,
        until: date | None = None,
        keep: Callable[[UrlRecord], bool] | None = None,
        include_ok: bool = False,
    ) -> list[str]:
        """Set the source's rows of ``statuses`` back to PENDING, so that the next run parses
        them again (after an adapter fix); return their canonical URLs, sorted.

        Only rows whose page date, else discovery date, is in ``[since, until]`` (either bound
        may be open; an undated row only when both are) and that ``keep`` allows. The other
        fields stay: the next fetch replaces them; a held page keeps its ``doc_id`` and text
        hash meanwhile, so the pool re-parses it first, into the same document
        (``pool_plan.is_reparse``). The caller makes sure the page is cached, so that the
        re-parse makes no request (fetch once). OK rows only with ``include_ok``.
        """
        wanted = {FetchStatus(s) for s in statuses}
        allowed = set(RESETTABLE) | ({FetchStatus.OK} if include_ok else set())
        if bad := sorted(wanted - allowed):
            raise ValueError(f"only parse outcomes may be reset, not: {', '.join(bad)}")
        rows = self._db.execute(
            f"SELECT {_COLUMNS} FROM urls WHERE source_id = ?", (source_id,)
        ).fetchall()
        chosen = []
        for found in rows:
            row = _record(found, [])
            if row.status not in wanted:
                continue
            day = row.page_date or row.date
            if day is None:
                if since or until:
                    continue
            elif (since and day < since) or (until and day > until):
                continue
            if keep is None or keep(row):
                chosen.append(row.canonical)
        with self._db:
            self._db.executemany(
                "UPDATE urls SET status = ?, attempts = 0, updated = ? WHERE canonical = ?",
                [(str(FetchStatus.PENDING), _now(), c) for c in chosen],
            )
        return sorted(chosen)

    def _update(
        self,
        canonical: str,
        status: FetchStatus,
        fields: tuple,
        alias_of: str | None,
        archived: bool | None,
    ) -> None:
        self._db.execute(
            "UPDATE urls SET status = ?, attempts = attempts + ?, doc_id = COALESCE(?, doc_id),"
            " text_sha256 = COALESCE(?, text_sha256), page_date = COALESCE(?, page_date),"
            " genre = COALESCE(?, genre), alias_of = COALESCE(?, alias_of),"
            " archived = COALESCE(?, archived), updated = ? WHERE canonical = ?",
            (str(status), int(status is FetchStatus.TRANSIENT), *fields, alias_of,
             None if archived is None else int(archived), _now(), canonical),
        )  # fmt: skip

    # -- reads --------------------------------------------------------------------------

    @_locked
    def row(self, canonical: str) -> UrlRecord | None:
        found = self._db.execute(
            f"SELECT {_COLUMNS} FROM urls WHERE canonical = ?", (canonical,)
        ).fetchone()
        if found is None:
            return None
        methods = self._db.execute(
            "SELECT method FROM methods WHERE canonical = ?", (canonical,)
        ).fetchall()
        return _record(found, [m for (m,) in methods])

    @_locked
    def dated_urls(self, source_id: str, start: date, end: date) -> list[UrlRecord]:
        """The source's URLs (aliases left out) whose page date, else discovery date, is in
        ``[start, end]``; undated URLs never. In no particular order."""
        rows = self._db.execute(
            f"SELECT {_COLUMNS}, (SELECT GROUP_CONCAT(method) FROM methods m"
            " WHERE m.canonical = urls.canonical) FROM urls WHERE source_id = ?"
            " AND alias_of IS NULL AND COALESCE(page_date, date) BETWEEN ? AND ?",
            (source_id, start.isoformat(), end.isoformat()),
        ).fetchall()
        return [_record(r[:-1], r[-1].split(",") if r[-1] else []) for r in rows]

    @_locked
    def note_archive_try(self, canonical: str, tried: bool) -> None:
        """Mark an archive attempt due for ``canonical`` (its tries start at 0); ``tried``
        counts one that was made but got no definite answer."""
        with self._db:
            self._db.execute(
                "UPDATE urls SET archive_tries = COALESCE(archive_tries, 0) + ?, updated = ?"
                " WHERE canonical = ?",
                (int(tried), _now(), canonical),
            )

    @_locked
    def should_fetch(self, canonical: str) -> bool:
        """True for a URL not yet fetched, or one that failed transiently under 3 times."""
        found = self._db.execute(
            "SELECT status, attempts FROM urls WHERE canonical = ?", (canonical,)
        ).fetchone()
        if found is None:
            return True
        status, attempts = FetchStatus(found[0]), found[1]
        if status is FetchStatus.TRANSIENT:
            return attempts < MAX_TRANSIENT_ATTEMPTS
        return status is FetchStatus.PENDING

    @_locked
    def resolve(self, canonical: str) -> str:
        """The canonical URL that ``canonical`` is an alias of, or itself."""
        seen = {canonical}
        while (found := self._db.execute(
            "SELECT alias_of FROM urls WHERE canonical = ?", (canonical,)
        ).fetchone()) and found[0] and found[0] not in seen:  # fmt: skip
            canonical = found[0]
            seen.add(canonical)
        return canonical

    @_locked
    def text_seen(self, sha: str) -> str | None:
        """The canonical URL that holds this text: an OK, non-alias one if there is one."""
        found = self._db.execute(
            "SELECT canonical FROM urls WHERE text_sha256 = ? ORDER BY status != ?,"
            " alias_of IS NOT NULL, first_seen, canonical LIMIT 1",
            (sha, str(FetchStatus.OK)),
        ).fetchone()
        return found[0] if found else None

    @_locked
    def methods_by_source_year(
        self, source_id: str
    ) -> dict[int, Counter[frozenset[DiscoveryMethod]]]:
        """Per year (page date, else discovery date), how many URLs each set of methods found.

        Aliases are left out (their target is counted); undated URLs are left out.
        """
        rows = self._db.execute(
            "SELECT u.canonical, COALESCE(u.page_date, u.date), m.method FROM urls u"
            " JOIN methods m ON m.canonical = u.canonical"
            " WHERE u.source_id = ? AND u.alias_of IS NULL",
            (source_id,),
        ).fetchall()
        found: dict[str, set[DiscoveryMethod]] = defaultdict(set)
        years: dict[str, int] = {}
        for canonical, d, method in rows:
            if d:
                found[canonical].add(DiscoveryMethod(method))
                years[canonical] = date.fromisoformat(d).year
        out: dict[int, Counter[frozenset[DiscoveryMethod]]] = defaultdict(Counter)
        for canonical, methods in found.items():
            out[years[canonical]][frozenset(methods)] += 1
        return dict(out)

    @_locked
    def methods_of(self, canonicals: Sequence[str]) -> dict[str, frozenset[DiscoveryMethod]]:
        """Every discovery method that found each of the given URLs (those with none omitted)."""
        found: dict[str, set[DiscoveryMethod]] = defaultdict(set)
        for i in range(0, len(canonicals), 500):
            chunk = canonicals[i : i + 500]
            marks = ",".join("?" * len(chunk))
            for canonical, method in self._db.execute(
                f"SELECT canonical, method FROM methods WHERE canonical IN ({marks})", chunk
            ):
                found[canonical].add(DiscoveryMethod(method))
        return {c: frozenset(m) for c, m in found.items()}

    @_locked
    def fetched_pages(self, source_id: str) -> list[tuple[str, FetchStatus, str | None]]:
        """``(url, status, genre)`` of the source's pages that have been fetched for good:
        not pending, not transient; aliases left out."""
        rows = self._db.execute(
            "SELECT url, status, genre FROM urls WHERE source_id = ? AND alias_of IS NULL"
            " AND status NOT IN (?, ?)",
            (source_id, FetchStatus.PENDING.value, FetchStatus.TRANSIENT.value),
        ).fetchall()
        return [(url, FetchStatus(status), genre) for url, status, genre in rows]


def _record(found: Sequence, methods: Iterable[str]) -> UrlRecord:
    """A UrlRecord from a ``_COLUMNS`` row and its methods."""
    (c, url, source_id, status, attempts, d, page_d, genre, doc_id, sha, alias_of, kind,
     archived, archive_tries) = found  # fmt: skip
    return UrlRecord(
        canonical=c, url=url, source_id=source_id, status=FetchStatus(status),
        attempts=attempts, date=_date(d), page_date=_date(page_d), genre=genre,
        doc_id=doc_id, text_sha256=sha, alias_of=alias_of,
        methods=frozenset(DiscoveryMethod(m) for m in methods),
        date_kind=kind, archived=bool(archived), archive_tries=archive_tries,
    )  # fmt: skip


def _better_date(day: date, kind: str | None, old_day: date | None, old_kind: str | None) -> bool:
    """Does ``day`` (of ``kind``) replace the stored date? A better kind, an earlier
    first capture, or a new dating of the child sitemap that counts the URL."""
    if old_day is None:
        return True
    new_rank, old_rank = date_kind_rank(kind), date_kind_rank(old_kind)
    if new_rank != old_rank:
        return new_rank < old_rank
    if kind == old_kind == "sampled_child":
        return day != old_day
    return kind == "first_capture" and old_kind == "first_capture" and day < old_day


def status_for(result: FetchResult) -> FetchStatus | None:
    """The index status of a fetch outcome; None if nothing is to be recorded.

    A URL not requested because its host challenged us earlier stays as it is (PENDING);
    robots.txt that could not be read (5xx, no response) makes the URL TRANSIENT.
    """
    if result.reason is BlockReason.HOST_CHALLENGED:
        return None
    if result.reason is BlockReason.ROBOTS_UNREACHABLE:
        return FetchStatus.TRANSIENT
    match result.outcome:
        case FetchOutcome.OK:
            return FetchStatus.OK
        case FetchOutcome.NOT_FREE:
            return FetchStatus.NOT_FREE
        case FetchOutcome.CHALLENGE:
            return FetchStatus.CHALLENGE
        case FetchOutcome.ROBOTS_DISALLOWED:
            return FetchStatus.ROBOTS
    status = result.status
    if status in (404, 410):
        return FetchStatus.GONE
    if not status or status in (408, 429) or status >= 500:
        return FetchStatus.TRANSIENT
    return FetchStatus.GONE  # any other non-200, and too many redirects


class IndexedFetcher:
    """A PoliteFetcher that asks the URL index first and records what each fetch gave.

    URLs must be added to the index (with their source and method) before ``get``.
    ``archive_sources``: the sources whose gone pages ``get_or_archived`` may fetch from the
    Wayback Machine; only open ones (``is_open``) are kept. Those that are archive-only
    (``crawl.archive_only``) are fetched only from the archive.
    ``archive``: the run's one ``ArchiveClient``, shared by all its workers so that a stop or
    back-off holds for the archive host as a whole; if None, one is made on ``fetcher`` when
    first needed.
    """

    def __init__(
        self,
        fetcher: PoliteFetcher,
        index: UrlIndex,
        *,
        archive_sources: Iterable[Source] = (),
        archive: ArchiveClient | None = None,
    ) -> None:
        self.fetcher = fetcher
        self.index = index
        self._tried: set[str] = set()  # requested in this run: a transient failure waits
        sources = [s for s in archive_sources if is_open(s)]
        self._archive_open = frozenset(s.id for s in sources)
        self._archive_only = frozenset(
            s.id for s in sources if s.crawl is not None and s.crawl.archive_only
        )
        self._archive: ArchiveClient | None = archive
        self._archive_asked: set[str] = set()  # asked of the archive in this run

    @property
    def requests(self) -> int:
        """Requests made for this fetcher's worker: its own, plus its turns on a shared archive."""
        archive = self._archive
        if archive is None or archive.fetcher is self.fetcher:
            return self.fetcher.requests
        return self.fetcher.requests + archive.thread_requests

    def get(self, url: str) -> FetchResult | None:
        """The fetch result for ``url``, or None when it must not be requested.

        A URL already fetched is never requested again. If it was OK, its page is still
        served from the HTTP cache when there (a cache read is not a request), so that
        reruns can re-parse it.
        """
        canonical = canonical_url(url)
        row = self.index.row(canonical)
        if row is None:
            raise KeyError(f"add {url} to the URL index before fetching it")
        if canonical in self._tried or not self.index.should_fetch(canonical):
            return self._cached_page(row, url) if row.status is FetchStatus.OK else None
        result = self.fetcher.get(url)
        self._tried.add(canonical)
        status = status_for(result)
        if status is not FetchStatus.OK or result.html is None:
            if status is not None:
                self.index.record(canonical, status)
            return result
        return self._merge_declared(row, url, result)

    def get_or_archived(self, url: str) -> FetchResult | None:
        """``get``; if the live page is gone, its earliest Wayback capture instead.

        The archive is asked only when this call's live fetch gave 404 or 410 (GONE), or an
        earlier call left an archive attempt due for it, and the URL's source is one of the open
        ``archive_sources``. One CDX query finds the capture; the raw capture is fetched through
        the PoliteFetcher and passes the same checks as a live page (not free, challenge). The
        outcome is recorded under the original URL with ``archived`` set: no capture leaves it
        GONE; a capture that fails a check is skipped and recorded. If the archive gives no
        definite answer (overloaded, robots.txt unknown, an error), the live outcome stays GONE
        and the attempt is counted: a later run asks the archive again, without asking the live
        site, up to ``MAX_ARCHIVE_TRIES`` attempts.
        """
        canonical = canonical_url(url)
        row = self.index.row(canonical)
        if row is None:
            raise KeyError(f"add {url} to the URL index before fetching it")
        if row.archived:
            return self._cached_page(row, url) if row.status is FetchStatus.OK else None
        if row.status is FetchStatus.GONE and row.archive_tries is not None:  # attempt due
            due = row.archive_tries < MAX_ARCHIVE_TRIES and canonical not in self._archive_asked
            if not due or row.source_id not in self._archive_open:
                return None
            return self._from_archive(row, url, None)
        if row.source_id in self._archive_only:  # the site is gone: never asked live
            if not self.index.should_fetch(canonical):
                return self._cached_page(row, url) if row.status is FetchStatus.OK else None
            self.index.record(canonical, FetchStatus.GONE)
            self.index.note_archive_try(canonical, tried=False)
            row = self.index.row(canonical)
            assert row is not None
            return self._from_archive(row, url, None)
        result = self.get(url)
        row = self.index.row(canonical)
        assert row is not None
        if row.status is not FetchStatus.GONE or row.source_id not in self._archive_open:
            return result
        # Only a page the site says is gone (404/410) in this call: a 401/403/451 is a refusal,
        # and a capture of a refused page would work around it. A URL recorded GONE by an
        # earlier call (status unknown now) is left as it is.
        if result is None or result.status not in (404, 410):
            return result
        return self._from_archive(row, url, result)

    def _from_archive(
        self, row: UrlRecord, url: str, live: FetchResult | None
    ) -> FetchResult | None:
        """Ask the archive for a gone page. An archive that gives no definite answer never
        changes the live outcome (GONE): the attempt is counted in ``archive_tries``."""
        if self._archive is None:
            self._archive = ArchiveClient(self.fetcher)
        self._archive_asked.add(row.canonical)
        if self._archive.stopped is not None:  # no request now: the attempt stays due
            self.index.note_archive_try(row.canonical, tried=False)
            return live
        before = self._archive.thread_requests
        try:
            lookup = self._archive.get(wayback_lookup_url(url))
            if lookup.outcome is not FetchOutcome.OK or lookup.html is None:
                if lookup.outcome is FetchOutcome.HTTP_ERROR and lookup.status in (401, 403):
                    # the CDX API wants the owner's keys: no answer about this URL, so the
                    # attempt stays due (not counted) and nothing more is asked this run
                    log.warning("archive lookup refused (HTTP %s): authorization required; "
                                "archive stopped for this run", lookup.status)  # fmt: skip
                    self._archive.stop("error", "authorization required")
                    self.index.note_archive_try(row.canonical, tried=False)
                    return live
                if lookup.status not in (404, 410):  # robots, challenge, another error
                    log.info("archive lookup for %s: %s %s", url, lookup.outcome, lookup.status)
                    # a host challenged earlier (by any worker) was not asked: not a try
                    asked = lookup.reason is not BlockReason.HOST_CHALLENGED
                    self.index.note_archive_try(row.canonical, tried=asked)
                    return live
                capture = None
            else:
                capture = parse_lookup(lookup.html)
            if capture is None:
                log.info("%s: gone, and no archived capture", url)
                self.index.record(row.canonical, FetchStatus.GONE, archived=True)
                return live
            snap = self._archive.get(snapshot_url(*capture))
        except ArchiveUnavailable as err:
            # stopped by another worker before this call asked anything: not a try
            asked = self._archive.thread_requests > before
            log.info("archive for %s: %s; attempt %s", url, err.status,
                     "counted" if asked else "still due")  # fmt: skip
            self.index.note_archive_try(row.canonical, tried=asked)
            return live
        except RequestBudgetExceeded:  # stopped before an answer: the attempt stays due
            self.index.note_archive_try(row.canonical, tried=False)
            raise
        status = status_for(snap)
        if status is None or status is FetchStatus.TRANSIENT:  # no definite answer
            self.index.note_archive_try(row.canonical, tried=True)
            return live
        if status is not FetchStatus.OK or snap.html is None:
            log.info("%s: archived capture skipped: %s", url, status)
            self.index.record(row.canonical, status, archived=True)
            return snap
        problem = unusable_capture(snap.html)
        if problem is not None:  # an error page, parked domain or cookie wall: no article
            log.info("%s: archived capture %s is a %s; skipped", url, capture[0], problem)
            self.index.record(row.canonical, FetchStatus.GONE, archived=True)
            return FetchResult(FetchOutcome.HTTP_ERROR, snap.status, None)
        log.info("%s: gone; archived capture %s used", url, capture[0])
        return self._merge_declared(row, url, snap, archived=True)

    def _cached_page(self, row: UrlRecord, url: str) -> FetchResult | None:
        """The cached page of an OK URL (its archived capture if archived); never a request."""
        urls = list(dict.fromkeys((url, row.url)))
        if not row.archived:
            return next((r for u in urls if (r := self.fetcher.cached(u)) is not None), None)
        for u in urls:
            lookup = self.fetcher.cached(wayback_lookup_url(u))
            capture = parse_lookup(lookup.html) if lookup and lookup.html else None
            if capture is not None:
                return self.fetcher.cached(snapshot_url(*capture))
        return None

    def _merge_declared(
        self, row: UrlRecord, url: str, result: FetchResult, *, archived: bool | None = None
    ) -> FetchResult | None:
        """Record an OK fetch; honour a ``rel=canonical`` that names another canonical URL.

        The fetched URL becomes an alias of the declared one, which is recorded with the same
        outcome and so never fetched. If the declared URL was already fetched, the alias takes
        its outcome and None is returned: no second copy of its content.
        """
        declared = _usable_canonical(declared_canonical(result.html or "", url), row.canonical)
        target = self.index.resolve(canonical_url(declared)) if declared else row.canonical
        if target == row.canonical:
            self.index.record(row.canonical, FetchStatus.OK, archived=archived)
            return result
        held = self.index.row(target)
        if held is not None and not self.index.should_fetch(target):
            log.info("%s declares %s, already fetched", url, target)
            self.index.record(
                row.canonical, held.status, doc_id=held.doc_id, text_sha256=held.text_sha256,
                page_date=held.page_date, genre=held.genre, alias_of=target, archived=archived,
            )  # fmt: skip
            return None
        target_url = held.url if held is not None else (declared or url)
        for method in row.methods:
            self.index.add(target_url, row.source_id, method, row.date)
        self.index.record(row.canonical, FetchStatus.OK, alias_of=target, archived=archived)
        return result


def _usable_canonical(declared: str | None, canonical: str) -> str | None:
    """``declared`` unless it is a site root or on another host: such a declaration is a
    site's mistake, and honouring it would make many articles aliases of one page."""
    if declared is None:
        return None
    target = urlsplit(canonical_url(declared))
    if target.path == "/":
        log.warning("ignoring rel=canonical %s (a site root) on %s", declared, canonical)
        return None
    if target.netloc != urlsplit(canonical).netloc:
        log.warning("ignoring rel=canonical %s (another host) on %s", declared, canonical)
        return None
    return declared


def backfill(
    index: UrlIndex,
    cache_dir: Path = DEFAULT_CACHE_DIR,
    raw_dir: Path = Path("data/raw"),
    samples_dir: Path = Path("data/samples"),
) -> dict[str, int]:
    """Mark every URL already fetched as OK, with method BACKFILL; return counts.

    Covers the document URLs of the committed (newspaper) samples and of the raw documents,
    with their text hashes where the raw text exists, and every URL in the HTTP cache
    metadata. URLs with another final status keep it; missing fields are filled. Idempotent.
    """
    from semval.sampling.sample import doc_text_path  # sample.py imports this module

    docs_dir = Path(raw_dir) / "docs"
    docs: dict[str, dict] = {}  # doc id -> url, source_id, date, genre
    for meta_path in sorted(docs_dir.glob("*.meta.json")):
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta.get("url") and meta.get("id"):
            docs[meta["id"]] = {"url": meta["url"], "source_id": meta["id"].split(":", 1)[0]}
    genres = {str(g) for g in Genre}
    for sample_path in sorted(Path(samples_dir).glob("*.yaml")):
        data = yaml.safe_load(sample_path.read_text(encoding="utf-8")) or {}
        for d in data.get("documents") or []:
            if not d.get("url") or d.get("genre") not in genres:  # dataset-made samples
                continue
            day = d.get("date")
            docs[d["id"]] = {
                "url": d["url"], "source_id": d["source_id"], "genre": d["genre"],
                "date": date.fromisoformat(str(day)) if day else None,
            }  # fmt: skip

    hosts: dict[str, str] = {}
    for doc_id, d in docs.items():
        canonical = index.add(d["url"], d["source_id"], DiscoveryMethod.BACKFILL, d.get("date"))
        hosts.setdefault(urlsplit(canonical).netloc, d["source_id"])
        text = doc_text_path(docs_dir, doc_id)
        sha = hashlib.sha256(text.read_bytes()).hexdigest() if text.exists() else None
        _mark_ok(index, canonical, doc_id=doc_id, text_sha256=sha, page_date=d.get("date"),
                 genre=d.get("genre"))  # fmt: skip

    cached = 0
    for meta_path in sorted(Path(cache_dir).glob("*.json")):
        if not meta_path.with_suffix(".html").exists():
            continue
        url = json.loads(meta_path.read_text(encoding="utf-8")).get("url")
        if not url:
            continue
        source_id = hosts.get(urlsplit(canonical_url(url)).netloc, UNKNOWN_SOURCE)
        _mark_ok(index, index.add(url, source_id, DiscoveryMethod.BACKFILL))
        cached += 1
    return {"documents": len(docs), "cache": cached}


def _mark_ok(index: UrlIndex, canonical: str, **fields) -> None:
    """Record OK unless another final status is recorded; fill only the missing fields."""
    row = index.row(canonical)
    assert row is not None
    if row.status not in _RETRYABLE and row.status is not FetchStatus.OK:
        return
    missing = {k: v for k, v in fields.items() if getattr(row, k) is None}
    index.record(canonical, FetchStatus.OK, **missing)
