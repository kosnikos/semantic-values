"""Pool collection: fetch the planned pool, hosts in parallel; resumable (see
``semval.sampling.pool`` for the rules). Owner-gated: never run without approval.

A candidate is picked for a year by its pool day (page date, else discovery date), which may be
an estimate (a ``sampled_child`` or ``first_capture`` date). The page's own date decides: a page
picked for year Y whose own date is in another year Y' of the plan window is kept as a pool
article of Y' (held in the URL index: it counts toward Y' when Y' is collected, without a
request) and Y draws another candidate. It goes into the manifest at once only while both the
source-year Y' and the country-year Y' are under their targets (counted over this run's
manifest); otherwise it stays held in the index only, as on a rerun, so no source-year or
country-year ever exceeds its target. Such extra draws, and those for pages dated outside the
window, are capped per source-year at ``OTHER_YEAR_FACTOR`` times its planned pages; beyond
the cap they count as ordinary tries. The manifest's stats give
per country-year (``<country>:<year>``) how many picked candidates were of another year
(``other_year``), outside the window (``out_of_window``), and how many of the year's articles
came from another year's picks (``from_other_year``). A page with no date is a parse error, as
the adapters say."""

import hashlib
import json
import logging
import math
import threading
from collections import Counter, deque
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import FIRST_EXCEPTION, ThreadPoolExecutor, wait
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from semval.sampling.adapters import apply_politeness
from semval.sampling.adapters.base import SourceAdapter
from semval.sampling.archive import ArchiveClient
from semval.sampling.article import MIN_TEXT_CHARS, Genre, OutOfScope, ParseError
from semval.sampling.depth import UrlRules, host_groups, rank_url
from semval.sampling.fetch import FetchOutcome, HostGate, PoliteFetcher, RequestBudgetExceeded
from semval.sampling.index import FetchStatus, IndexedFetcher, UrlIndex, UrlRecord
from semval.sampling.pool_plan import (
    DEFAULT_POOL_DIR,
    MONTHS,
    POOL_NAME,
    PoolPlan,
    SourceYearPlan,
    is_candidate,
    is_held,
    is_pool_source,
    is_reparse,
    pool_day,
)
from semval.sampling.sample import (
    DEFAULT_RAW_DIR,
    SampleManifest,
    Skip,
    _try_url,
    doc_meta_path,
    doc_text_path,
    to_reference,
    write_manifest,
)
from semval.sampling.transport import Response, Transport
from semval.sources import Source
from semval.units import Document

__all__ = ["collect_pool"]

log = logging.getLogger(__name__)

TRIES_FACTOR = 2  # pages tried per source-year: at most this times the planned pages
OTHER_YEAR_FACTOR = 0.5  # extra draws for picks of another year: at most this x planned pages
MAX_SOURCE_ERRORS = 3  # consecutive failed source-years that halt a source


class _Budget:
    """An overall request budget shared by the workers' transports."""

    def __init__(self, limit: int | None) -> None:
        self.limit = limit
        self.used = 0
        self._lock = threading.Lock()

    def wrap(self, transport: Transport) -> Transport:
        def guarded(url: str, headers: dict[str, str]) -> Response:
            with self._lock:
                if self.limit is not None and self.used >= self.limit:
                    raise RequestBudgetExceeded(f"request budget of {self.limit} used up")
                self.used += 1
            return transport(url, headers)

        return guarded


class _Collector:
    """The shared state of one collection run."""

    def __init__(
        self,
        raw_dir: Path,
        since: date,
        until: date,
        targets: Mapping[tuple[str, int], int] | None = None,
        country_targets: Mapping[tuple[str, int], int] | None = None,
    ) -> None:
        self.raw_dir = raw_dir
        self.targets = dict(targets or {})  # (source, year) -> target
        self.country_targets = dict(country_targets or {})  # (country, year) -> target
        self.got: Counter[tuple[str, int]] = Counter()  # documents in the manifest
        self.country_got: Counter[tuple[str, int]] = Counter()
        self.since, self.until = since, until  # the plan window: a page's date must be in it
        self.stop = threading.Event()
        self.stopped: list[str] = []
        self.documents: list[Document] = []
        self.kept: set[str] = set()  # document ids in ``documents``
        self.stats: dict[str, Counter[str]] = {}
        self._lock = threading.Lock()

    def keep(self, doc: Document, country: str, year: int, *, only_if_room: bool = False) -> bool:
        """Add ``doc`` to the pool as an article of ``year``; False if it is in it already, or
        (``only_if_room``) its source-year or country-year has met its target."""
        with self._lock:
            if doc.id in self.kept:
                return False
            if only_if_room and (
                self.got[(doc.source_id, year)] >= self.targets.get((doc.source_id, year), 0)
                or self.country_got[(country, year)] >= self.country_targets.get((country, year), 0)
            ):
                return False
            self.kept.add(doc.id)
            self.documents.append(doc)
            self.got[(doc.source_id, year)] += 1
            self.country_got[(country, year)] += 1
            return True

    def has(self, doc_id: str | None) -> bool:
        """Is document ``doc_id`` in the pool already?"""
        with self._lock:
            return doc_id is not None and doc_id in self.kept

    def count(self, key: str, stat: str) -> None:
        """Count one ``stat`` under a key that several workers share (a country-year)."""
        with self._lock:
            self.stats.setdefault(key, Counter())[stat] += 1

    def halt(self, reason: str) -> None:
        with self._lock:
            if reason not in self.stopped:
                self.stopped.append(reason)
        self.stop.set()

    def held_doc(self, src: Source, row: UrlRecord) -> Document:
        assert row.doc_id is not None and row.text_sha256 is not None and row.genre is not None
        meta = doc_meta_path(self.raw_dir, row.doc_id)
        title_hash = None
        if meta.exists():
            title = json.loads(meta.read_text(encoding="utf-8")).get("title")
            if title:
                title_hash = hashlib.sha256(title.encode("utf-8")).hexdigest()
        return Document(
            id=row.doc_id, source_id=src.id, country=src.country, language=src.languages[0],
            date=row.page_date, genre=row.genre, url=row.url, title_sha256=title_hash,
            text_sha256=row.text_sha256,
        )  # fmt: skip


class _YearRun:
    """Collects one source-year: every held (or re-parse) row first, then months in order
    up to their targets, then the shortfall round-robin from the months with candidates left."""

    def __init__(
        self,
        run: _Collector,
        src: Source,
        adapter: SourceAdapter,
        indexed: IndexedFetcher,
        year: int,
        plan: SourceYearPlan,
    ) -> None:
        assert src.crawl is not None
        self.run, self.src, self.adapter, self.indexed = run, src, adapter, indexed
        self.year, self.plan = year, plan
        self.stats = run.stats.setdefault(f"{src.id}:{year}", Counter())
        self.max_tries = math.ceil(TRIES_FACTOR * plan.pages)
        self.tries = 0
        self.max_extra = math.ceil(OTHER_YEAR_FACTOR * plan.pages)
        self.extra = 0  # draws not counted as tries: the pick was of another year
        rules, opaque = UrlRules(src.crawl), src.crawl.opaque_urls
        rows = indexed.index.dated_urls(src.id, date(year, 1, 1), date(year, 12, 31))
        # articles already in this run's pool (kept when picked for another year) first,
        # then the other held ones (and held ones reset for a re-parse), then the rest in
        # hash-rank order
        rows = sorted((r for r in rows if is_candidate(r, rules, opaque)),
                      key=lambda r: (not run.has(r.doc_id), not (is_held(r) or is_reparse(r)),
                                     rank_url(r.canonical)))  # fmt: skip
        self.queues: dict[int, deque[UrlRecord]] = {m: deque() for m in MONTHS}
        for row in rows:
            self.queues[pool_day(row).month].append(row)
        self.got = dict.fromkeys(MONTHS, 0)

    @staticmethod
    def _free(row: UrlRecord) -> bool:
        """Is ``row`` taken without a request (held, or held and reset for a re-parse)?"""
        return is_held(row) or is_reparse(row)

    def ready(self, month: int) -> bool:
        """May month ``month`` take another candidate?"""
        queue = self.queues[month]
        if self.run.stop.is_set() or not queue:
            return False
        return self._free(queue[0]) or self.tries < self.max_tries

    def take(self, month: int) -> None:
        row = self.queues[month].popleft()
        if is_held(row):  # perhaps kept already, picked for another year: it counts here
            self.run.keep(self.run.held_doc(self.src, row), self.src.country, self.year)
            self.stats["held"] += 1
            self.got[month] += 1
            return
        if is_reparse(row):  # a held page reset for a re-parse: no try spent, never lost
            self.reparse(row, month)
            return
        self.tries += 1
        self.stats["tried"] += 1
        before = self.indexed.requests
        scratch: Counter[str] = Counter()
        try:  # any date in the window is kept: the page's own year decides where it counts
            doc = _try_url(self.src, self.adapter, row.url, self.run.since, self.run.until,
                           self.indexed, self.run.raw_dir, scratch, method=None,
                           archived=True)  # fmt: skip
        finally:
            self.stats["requests"] += self.indexed.requests - before
        if doc is not None and doc.date is not None and doc.date.year != self.year:
            self.other_year(doc.date.year)
            if self.run.keep(doc, self.src.country, doc.date.year, only_if_room=True):
                self.run.stats.setdefault(f"{self.src.id}:{doc.date.year}",
                                          Counter())["from_other_year"] += 1  # fmt: skip
                self.run.count(f"{self.src.country}:{doc.date.year}", "from_other_year")
            return
        if doc is not None:
            self.run.keep(doc, self.src.country, self.year)
            self.got[month] += 1
            self.stats["fetched"] += 1
            return
        if scratch[str(Skip.OUT_OF_RANGE)]:
            found = self.indexed.index.row(row.canonical)
            if found is not None and found.page_date is not None:  # dated outside the window
                self.other_year(None)
        for key, n in scratch.items():
            if key in set(FetchOutcome):  # a fetch failure: the index status says which
                found = self.indexed.index.row(row.canonical)
                key = str(found.status) if found is not None else key
            self.stats[str(key)] += n

    def reparse(self, row: UrlRecord, month: int) -> None:
        """Parse a held page again from the HTTP cache (after ``semval index reset
        --include-ok``) and replace its document; never a request, never a lost document.

        The new text is judged in full first (cached and free, parsed, opinion-type, dated in
        the window, long enough, not another document's text) and its slot taken (in its own
        year if the new date moved it, while that year has room) before anything is written.
        Otherwise the row goes back to OK with its old document, which is kept as held: the
        old raw text was never touched (``reparse_failed``).
        """
        assert row.doc_id is not None
        doc, why = self._reparsed(row)
        if doc is None:
            self._keep_old(row, month, why)
            return
        assert doc.date is not None and doc.text is not None
        year = doc.date.year
        if year == self.year:
            kept = self.run.keep(_reference(doc), self.src.country, year)
        else:
            kept = self.run.keep(_reference(doc), self.src.country, year, only_if_room=True)
            if not kept:
                self._keep_old(row, month, f"dated {year}, which is full")
                return
        if not kept:  # already in this run's pool (cannot happen for a pending row)
            return
        data = doc.text.encode("utf-8")
        path = doc_text_path(self.run.raw_dir, row.doc_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        to_reference(doc.model_copy(update={"text": None}), self.run.raw_dir)  # the title
        self.indexed.index.record(row.canonical, FetchStatus.OK, doc_id=row.doc_id,
                                  text_sha256=doc.text_sha256, page_date=doc.date,
                                  genre=doc.genre)  # fmt: skip
        self.stats["reparsed"] += 1
        if year == self.year:
            self.got[month] += 1
        else:
            self.stats["reparse_moved_year"] += 1
            self.run.stats.setdefault(f"{self.src.id}:{year}", Counter())["from_other_year"] += 1
            self.run.count(f"{self.src.country}:{year}", "from_other_year")

    def _reparsed(self, row: UrlRecord) -> tuple["_Reparsed | None", str]:
        """The new document of a held page from its cached copy, or None and why not."""
        cached = self.indexed.fetcher.cached(row.url)  # never a request
        if cached is None:
            self.stats["reparse_not_cached"] += 1
            return None, "not cached"
        if cached.outcome is not FetchOutcome.OK or cached.html is None:
            return None, str(cached.outcome)
        try:
            art = self.adapter.parse(row.url, cached.html)
        except OutOfScope as err:
            return None, f"out of scope: {err}"
        except ParseError as err:
            return None, f"parse error: {err}"
        if art.genre not in set(Genre):
            return None, f"wrong genre: {art.genre}"
        if art.date is None or not self.run.since <= art.date <= self.run.until:
            return None, f"dated {art.date}, outside the window"
        if len(art.text) < MIN_TEXT_CHARS:
            return None, f"too short: {len(art.text)} chars"
        sha = hashlib.sha256(art.text.encode("utf-8")).hexdigest()
        holder = self.indexed.index.text_seen(sha)
        other = self.indexed.index.row(holder) if holder is not None else None
        if other is not None and other.doc_id not in (None, row.doc_id):
            return None, f"the text of {holder}"
        doc = _Reparsed(
            id=row.doc_id, source_id=self.src.id, country=self.src.country,
            language=self.src.languages[0], date=art.date, genre=str(art.genre), url=row.url,
            title=art.title, text_sha256=sha, text=art.text,
        )  # fmt: skip
        return doc, ""

    def _keep_old(self, row: UrlRecord, month: int, why: str) -> None:
        """The re-parse gave no usable document: the row is OK again with its old document
        (its doc id, text hash, page date and genre were kept), held for this year."""
        log.warning("%s: re-parse failed (%s); the held document is kept as it was", row.url, why)
        self.indexed.index.record(row.canonical, FetchStatus.OK)
        self.run.keep(self.run.held_doc(self.src, row), self.src.country, self.year)
        self.stats["held"] += 1
        self.stats["reparse_failed"] += 1
        self.got[month] += 1

    def other_year(self, year: int | None) -> None:
        """The pick for this year was a page of ``year`` (None: outside the window): this year
        draws another, without counting a try while the extra draws last."""
        stat = "other_year" if year is not None else "out_of_window"
        self.stats[stat] += 1
        self.run.count(f"{self.src.country}:{self.year}", stat)
        if self.extra < self.max_extra:
            self.extra += 1
            self.tries -= 1

    def collect(self) -> None:
        for month in MONTHS:  # kept already, picked for another year: they count first
            while (self.queues[month] and self.run.has(self.queues[month][0].doc_id)
                   and sum(self.got.values()) < self.plan.target):  # fmt: skip
                self.take(month)
        # every held (or re-parse) row next, whatever its month's quota: a held document is
        # free, the month spread is a soft goal, and a rerun with the same plan must neither
        # drop one nor spend a fresh try while one waits (held rows sort first in each month)
        for month in MONTHS:
            while (self.queues[month] and self._free(self.queues[month][0])
                   and sum(self.got.values()) < self.plan.target
                   and not self.run.stop.is_set()):  # fmt: skip
                self.take(month)
        for month in MONTHS:
            while (self.got[month] < self.plan.months.get(month, 0)
                   and sum(self.got.values()) < self.plan.target and self.ready(month)):  # fmt: skip
                self.take(month)
        while sum(self.got.values()) < self.plan.target:
            ready = [m for m in MONTHS if self.ready(m)]
            if not ready:
                break
            for month in ready:
                if sum(self.got.values()) >= self.plan.target or not self.ready(month):
                    break
                self.take(month)

    def finish(self) -> None:
        self.stats["target"] = self.plan.target
        self.stats["got"] = sum(self.got.values())
        self.stats.pop(str(Skip.KEPT), None)
        host = urlsplit(str(self.src.url)).netloc
        log.info("%s: %s %d: %d/%d (tried %d, %d requests)", host, self.src.id, self.year,
                 self.stats["got"], self.plan.target, self.stats["tried"],
                 self.stats["requests"])  # fmt: skip


class _Reparsed(Document):
    """A re-parsed document with its text, until it is written."""

    text: str | None = None


def _reference(doc: Document) -> Document:
    """The pool's form of ``doc``: no title or text, the title's hash (as ``to_reference``),
    without writing anything."""
    title_hash = hashlib.sha256(doc.title.encode("utf-8")).hexdigest() if doc.title else None
    return Document(**doc.model_dump(exclude={"title", "text", "title_sha256"}),
                    title_sha256=title_hash)  # fmt: skip


def collect_pool(
    plan: PoolPlan,
    registry: Sequence[Source],
    adapters: Mapping[str, SourceAdapter],
    *,
    index: UrlIndex,
    fetcher_factory: Callable[[HostGate], PoliteFetcher],
    raw_dir: Path = DEFAULT_RAW_DIR,
    out_dir: Path = DEFAULT_POOL_DIR,
    name: str = POOL_NAME,
    max_requests: int | None = None,
) -> SampleManifest:
    """Collect the planned pool; write ``<out_dir>/<name>.yaml`` (references only).

    ``fetcher_factory`` gets the run's ``HostGate``; one fetcher per host group.
    ``max_requests`` is an overall budget over all workers. Raises ValueError if a planned
    source is unknown, closed, unusable or has no adapter.
    """
    work: dict[str, list[tuple[int, SourceYearPlan]]] = {}
    for cy in plan.years:
        for sid, sy in cy.sources.items():
            if sy.target > 0:
                work.setdefault(sid, []).append((cy.year, sy))
    by_id = {s.id: s for s in registry}
    for sid in work:
        src = by_id.get(sid)
        if src is None or not is_pool_source(src, plan.include_partial_paywall):
            raise ValueError(f"{sid}: not a usable pool source")
        if sid not in adapters:
            raise ValueError(f"{sid}: no adapter")
    sources = [s for s in registry if s.id in work]
    targets = {(sid, y): sy.target for sid, years in work.items() for y, sy in years}
    countries = {(cy.country, cy.year): cy.target for cy in plan.years}
    run = _Collector(raw_dir, date(plan.since, 1, 1), date(plan.until, 12, 31), targets,
                     countries)  # fmt: skip
    gate, budget = HostGate(), _Budget(max_requests)
    # one archive client for all workers: a stop or back-off holds for the archive host
    archive_fetcher = fetcher_factory(gate)
    archive_fetcher.transport = budget.wrap(archive_fetcher.transport)
    archive = ArchiveClient(archive_fetcher)

    def worker(group: list[Source]) -> None:
        fetcher = fetcher_factory(gate)
        fetcher.transport = budget.wrap(fetcher.transport)
        apply_politeness(fetcher, group)
        indexed = IndexedFetcher(fetcher, index, archive_sources=group, archive=archive)
        for src in group:
            errors = 0  # consecutive source-year failures of this source
            for year, sy in sorted(work[src.id], key=lambda w: w[0]):
                if run.stop.is_set():
                    return
                year_run: _YearRun | None = None
                key = f"{src.id}:{year}"
                try:
                    year_run = _YearRun(run, src, adapters[src.id], indexed, year, sy)
                    year_run.collect()
                    errors = 0
                except RequestBudgetExceeded as err:
                    log.warning("stopped: %s", err)
                    run.halt(str(err))
                    return
                except OSError as err:  # writing the raw text or the cache: stop everything
                    log.exception("%s %d: run halted", src.id, year)
                    run.stats.setdefault(key, Counter())["error"] += 1
                    run.halt(f"{type(err).__name__} at {key}: {err}")
                    return
                except Exception:  # one source-year's failure must not stop the others
                    log.exception("%s %d: collection failed", src.id, year)
                    run.stats.setdefault(key, Counter())["error"] += 1
                    errors += 1
                finally:
                    if year_run is not None:
                        year_run.finish()
                if errors >= MAX_SOURCE_ERRORS:
                    log.error("%s: %d source-years failed in a row; source halted", src.id,
                              errors)  # fmt: skip
                    run.stats.setdefault(f"{src.id}:halted", Counter())["error"] = errors
                    break

    groups = host_groups(sources)
    with ThreadPoolExecutor(max_workers=max(1, len(groups)), thread_name_prefix="pool") as pool:
        futures = [pool.submit(worker, g) for g in groups]
        try:
            pending = set(futures)
            while pending:
                _, pending = wait(pending, timeout=0.5, return_when=FIRST_EXCEPTION)
        except KeyboardInterrupt:
            log.warning("interrupted: letting each worker finish its current page")
            run.halt("interrupted")
            wait(futures)
        for future in futures:
            future.result()
    manifest = SampleManifest(
        name=name,
        since=date(plan.since, 1, 1),
        until=date(plan.until, 12, 31),
        requests=budget.used,
        stopped_early="; ".join(run.stopped) or None,
        stats={key: dict(sorted(c.items())) for key, c in sorted(run.stats.items())},
        documents=sorted(run.documents, key=lambda d: (d.source_id, d.date or date.min, d.id)),
    )
    write_manifest(manifest, out_dir)
    return manifest
