"""Pool collection: fetch the planned pool, hosts in parallel; resumable (see
``semval.sampling.pool`` for the rules). Owner-gated: never run without approval."""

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
from semval.sampling.depth import UrlRules, host_groups, rank_url
from semval.sampling.fetch import FetchOutcome, HostGate, PoliteFetcher, RequestBudgetExceeded
from semval.sampling.index import IndexedFetcher, UrlIndex, UrlRecord
from semval.sampling.pool_plan import (
    DEFAULT_POOL_DIR,
    MONTHS,
    POOL_NAME,
    PoolPlan,
    SourceYearPlan,
    is_candidate,
    is_held,
    is_pool_source,
    pool_day,
)
from semval.sampling.sample import (
    DEFAULT_RAW_DIR,
    SampleManifest,
    Skip,
    _try_url,
    doc_meta_path,
    write_manifest,
)
from semval.sampling.transport import Response, Transport
from semval.sources import Source
from semval.units import Document

__all__ = ["collect_pool"]

log = logging.getLogger(__name__)

TRIES_FACTOR = 2  # pages tried per source-year: at most this times the planned pages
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

    def __init__(self, raw_dir: Path) -> None:
        self.raw_dir = raw_dir
        self.stop = threading.Event()
        self.stopped: list[str] = []
        self.documents: list[Document] = []
        self.stats: dict[str, Counter[str]] = {}
        self._lock = threading.Lock()

    def keep(self, doc: Document) -> None:
        with self._lock:
            self.documents.append(doc)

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
    """Collects one source-year: months in order up to their targets, then the shortfall
    round-robin from the months with candidates left."""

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
        rules, opaque = UrlRules(src.crawl), src.crawl.opaque_urls
        rows = indexed.index.dated_urls(src.id, date(year, 1, 1), date(year, 12, 31))
        rows = sorted((r for r in rows if is_candidate(r, rules, opaque)),
                      key=lambda r: (not is_held(r), rank_url(r.canonical)))  # fmt: skip
        self.queues: dict[int, deque[UrlRecord]] = {m: deque() for m in MONTHS}
        for row in rows:
            self.queues[pool_day(row).month].append(row)
        self.got = dict.fromkeys(MONTHS, 0)

    def ready(self, month: int) -> bool:
        """May month ``month`` take another candidate?"""
        queue = self.queues[month]
        if self.run.stop.is_set() or not queue:
            return False
        return is_held(queue[0]) or self.tries < self.max_tries

    def take(self, month: int) -> None:
        row = self.queues[month].popleft()
        if is_held(row):
            self.run.keep(self.run.held_doc(self.src, row))
            self.stats["held"] += 1
            self.got[month] += 1
            return
        self.tries += 1
        self.stats["tried"] += 1
        start, end = date(self.year, 1, 1), date(self.year, 12, 31)
        before = self.indexed.fetcher.requests
        scratch: Counter[str] = Counter()
        try:
            doc = _try_url(self.src, self.adapter, row.url, start, end, self.indexed,
                           self.run.raw_dir, scratch, method=None, archived=True)  # fmt: skip
        finally:
            self.stats["requests"] += self.indexed.fetcher.requests - before
        if doc is not None:
            self.run.keep(doc)
            self.got[month] += 1
            self.stats["fetched"] += 1
            return
        for key, n in scratch.items():
            if key in set(FetchOutcome):  # a fetch failure: the index status says which
                found = self.indexed.index.row(row.canonical)
                key = str(found.status) if found is not None else key
            self.stats[str(key)] += n

    def collect(self) -> None:
        for month in MONTHS:
            while self.got[month] < self.plan.months.get(month, 0) and self.ready(month):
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
    run = _Collector(raw_dir)
    gate, budget = HostGate(), _Budget(max_requests)

    def worker(group: list[Source]) -> None:
        fetcher = fetcher_factory(gate)
        fetcher.transport = budget.wrap(fetcher.transport)
        apply_politeness(fetcher, group)
        indexed = IndexedFetcher(fetcher, index, archive_sources=group)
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
