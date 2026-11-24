"""The persistent URL index: every article URL found, how, and what fetching it gave.

Source-agnostic. Fetch once (spec 2.5, 5b): a canonical URL is requested at most once, ever,
across sources, discovery methods and runs. Only transient failures (5xx, timeouts,
connection errors) are retried, on later runs, up to ``MAX_TRANSIENT_ATTEMPTS`` times.

The index is a local SQLite file (git-ignored, like the HTTP cache); its committed form is the
sample and pool references. One ``UrlIndex`` may be shared by threads: its connection is guarded
by a lock. The file is in WAL mode with a busy timeout, so other connections (processes) can
read while one writes.
"""

import functools
import hashlib
import json
import logging
import sqlite3
import threading
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from enum import StrEnum
from pathlib import Path
from types import TracebackType
from typing import Concatenate, ParamSpec, Self, TypeVar
from urllib.parse import urlsplit

import yaml

from semval.sampling.article import Genre
from semval.sampling.fetch import (
    DEFAULT_CACHE_DIR,
    BlockReason,
    FetchOutcome,
    FetchResult,
    PoliteFetcher,
)
from semval.sampling.urls import canonical_url, declared_canonical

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
UNKNOWN_SOURCE = "unknown"  # backfilled cache URLs on a host no known document is on


class DiscoveryMethod(StrEnum):
    LISTING = "listing"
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
    updated TEXT NOT NULL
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
            "text_sha256, alias_of")  # fmt: skip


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
        self, url: str, source_id: str, method: DiscoveryMethod, date: date | None = None
    ) -> str:
        """Add ``url`` (PENDING if new) and the method that found it; return its canonical form.

        A URL found again keeps its first source and URL; its methods accumulate, and a date
        fills a missing one.
        """
        canonical = canonical_url(url)
        now = _now()
        with self._db:
            self._db.execute(
                "INSERT OR IGNORE INTO urls (canonical, url, source_id, status, date, first_seen,"
                " updated) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (canonical, url, source_id, FetchStatus.PENDING, _iso(date), now, now),
            )
            if date is not None:
                self._db.execute(
                    "UPDATE urls SET date = ? WHERE canonical = ? AND date IS NULL",
                    (_iso(date), canonical),
                )
            self._db.execute(
                "INSERT OR IGNORE INTO methods (canonical, method) VALUES (?, ?)",
                (canonical, str(method)),
            )
        return canonical

    @_locked
    def add_many(
        self, items: Iterable[tuple[str, str, DiscoveryMethod, date | None]]
    ) -> dict[str, tuple[date | None, str | None]]:
        """``add`` each ``(url, source_id, method, date)`` in one transaction.

        Returns each canonical URL with the page date and genre already recorded for it.
        """
        now = _now()
        out: dict[str, tuple[date | None, str | None]] = {}
        with self._db:
            for url, source_id, method, day in items:
                canonical = canonical_url(url)
                self._db.execute(
                    "INSERT OR IGNORE INTO urls (canonical, url, source_id, status, date,"
                    " first_seen, updated) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (canonical, url, source_id, FetchStatus.PENDING, _iso(day), now, now),
                )
                if day is not None:
                    self._db.execute(
                        "UPDATE urls SET date = ? WHERE canonical = ? AND date IS NULL",
                        (_iso(day), canonical),
                    )
                self._db.execute(
                    "INSERT OR IGNORE INTO methods (canonical, method) VALUES (?, ?)",
                    (canonical, str(method)),
                )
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
    ) -> None:
        """Set the status of an indexed URL; the keyword fields, when given, replace theirs.

        TRANSIENT adds an attempt. A final status recorded for an alias is recorded for the
        URL it is an alias of too, so the two hold one outcome and one document.
        """
        row = self.row(canonical)
        if row is None:
            raise KeyError(f"not in the URL index: {canonical}")
        fields = (doc_id, text_sha256, _iso(page_date), genre)
        with self._db:
            self._update(canonical, status, fields, alias_of)
            target = alias_of or row.alias_of
            if target and target != canonical and status not in _RETRYABLE:
                self._update(target, status, fields, None)

    def _update(
        self, canonical: str, status: FetchStatus, fields: tuple, alias_of: str | None
    ) -> None:
        self._db.execute(
            "UPDATE urls SET status = ?, attempts = attempts + ?, doc_id = COALESCE(?, doc_id),"
            " text_sha256 = COALESCE(?, text_sha256), page_date = COALESCE(?, page_date),"
            " genre = COALESCE(?, genre), alias_of = COALESCE(?, alias_of), updated = ?"
            " WHERE canonical = ?",
            (str(status), int(status is FetchStatus.TRANSIENT), *fields, alias_of, _now(),
             canonical),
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
        c, url, source_id, status, attempts, d, page_d, genre, doc_id, sha, alias_of = found
        return UrlRecord(
            canonical=c, url=url, source_id=source_id, status=FetchStatus(status),
            attempts=attempts, date=_date(d), page_date=_date(page_d), genre=genre,
            doc_id=doc_id, text_sha256=sha, alias_of=alias_of,
            methods=frozenset(DiscoveryMethod(m) for (m,) in methods),
        )  # fmt: skip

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
    """

    def __init__(self, fetcher: PoliteFetcher, index: UrlIndex) -> None:
        self.fetcher = fetcher
        self.index = index
        self._tried: set[str] = set()  # requested in this run: a transient failure waits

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
            if row.status is not FetchStatus.OK:
                return None
            return self.fetcher.cached(url) or (
                self.fetcher.cached(row.url) if row.url != url else None
            )
        result = self.fetcher.get(url)
        self._tried.add(canonical)
        status = status_for(result)
        if status is not FetchStatus.OK or result.html is None:
            if status is not None:
                self.index.record(canonical, status)
            return result
        return self._merge_declared(row, url, result)

    def _merge_declared(self, row: UrlRecord, url: str, result: FetchResult) -> FetchResult | None:
        """Record an OK fetch; honour a ``rel=canonical`` that names another canonical URL.

        The fetched URL becomes an alias of the declared one, which is recorded with the same
        outcome and so never fetched. If the declared URL was already fetched, the alias takes
        its outcome and None is returned: no second copy of its content.
        """
        declared = _usable_canonical(declared_canonical(result.html or "", url), row.canonical)
        target = self.index.resolve(canonical_url(declared)) if declared else row.canonical
        if target == row.canonical:
            self.index.record(row.canonical, FetchStatus.OK)
            return result
        held = self.index.row(target)
        if held is not None and not self.index.should_fetch(target):
            log.info("%s declares %s, already fetched", url, target)
            self.index.record(
                row.canonical, held.status, doc_id=held.doc_id, text_sha256=held.text_sha256,
                page_date=held.page_date, genre=held.genre, alias_of=target,
            )  # fmt: skip
            return None
        target_url = held.url if held is not None else (declared or url)
        for method in row.methods:
            self.index.add(target_url, row.source_id, method, row.date)
        self.index.record(row.canonical, FetchStatus.OK, alias_of=target)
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
