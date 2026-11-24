"""Archive depth: how many opinion-type article URLs each source has per year. Source-agnostic.

Discovery (method 2: sitemaps) finds every article URL a source lists in the window; each is
added to the URL index with its method and date, and counted once per source (by canonical
URL) in the year of its date. A date is the page's own (from an earlier fetch), else the
sitemap's publication date, a date in the URL path, or the period its archive sitemap is named
for. A sitemap ``lastmod`` is when an entry last changed, not when it was published, so a URL
with nothing better is counted as undated.

Opinion URLs are told from the URL path by the source's ``include`` and ``genre_rules``. For
sources whose URLs do not name the section (``opaque_urls``), and for a year where the rules
find no opinion URL at all, a few pages per year are fetched once, through the URL index, and
parsed by the source's adapter; the opinion count is then the year's URLs times the opinion
share of the pages judged, marked as an estimate. These pages are recorded in the index like
any other fetch, so they are never fetched again and count toward the pool. News URLs are
counted but never fetched, except as part of such a sample.

Sources run concurrently, one worker thread per group of sources sharing a host, each with its
own PoliteFetcher (one HTTP cache), so the per-host delay and robots rules are as before. A
rerun reads sitemaps from the cache and sampled pages from the index: it requests nothing twice.

The output is counts only (no URLs, no titles): ``data/depth/<date>-<methods>.json`` and the
Markdown report rendered from it alone.
"""

import hashlib
import heapq
import logging
import re
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict

from semval.sampling.adapters import ADAPTERS, apply_politeness
from semval.sampling.adapters.base import Genre, OutOfScope, ParseError, SourceAdapter
from semval.sampling.article import MIN_TEXT_CHARS, NOT_SAMPLED
from semval.sampling.crawl_config import CrawlConfig
from semval.sampling.discovery import DiscoveredUrl
from semval.sampling.discovery.sitemaps import SitemapDiscovery
from semval.sampling.fetch import FetchOutcome, HostGate, PoliteFetcher
from semval.sampling.index import DiscoveryMethod, FetchStatus, IndexedFetcher, UrlIndex
from semval.sampling.urls import canonical_url
from semval.sources import EXCLUDED_SOURCE_TYPES, USABLE_ACCESS, AccessLevel, Source, is_open

__all__ = [
    "DEFAULT_DEPTH_DIR",
    "DEFAULT_REPORT",
    "DEPTH_ACCESS",
    "Bucket",
    "DepthReport",
    "SourceDepth",
    "depth_sources",
    "host_groups",
    "load_depth",
    "render_depth_md",
    "run_depth",
    "write_depth",
]

log = logging.getLogger(__name__)

DEFAULT_DEPTH_DIR = Path("data/depth")
DEFAULT_REPORT = Path("docs/research/archive-depth.md")
PARTIAL_PAYWALL: AccessLevel = "partial_paywall"
# Depth also measures partial-paywall sources: URLs are counted, and sampled pages are checked
# page by page (isAccessibleForFree). Whether they join the pool is the owner's call.
DEPTH_ACCESS: frozenset[AccessLevel] = USABLE_ACCESS | {PARTIAL_PAYWALL}
SUPPORTED_METHODS = (DiscoveryMethod.SITEMAP,)
ATTEMPTS_PER_PAGE = 3  # pages tried per page wanted in a year's sample
BATCH = 1000  # discovered URLs added to the index per transaction
DEFAULT_MAX_CHILD_DATES = 2000  # child-dating tries (article lookups) per source
_GENRES = frozenset(str(g) for g in Genre)

Status = Literal["ok", "no sitemap", "error"]


# -- the committed output ---------------------------------------------------------------------


class Bucket(BaseModel):
    """Counts for one source-year (or the source's undated URLs)."""

    model_config = ConfigDict(extra="forbid")

    urls: int = 0  # distinct article URLs, opinion or not
    urls_estimate: bool = False  # scaled up from a sample of the sitemaps
    opinion: int | None = 0  # None: estimated from a sample, but no sampled page was judged
    opinion_estimate: bool = False
    sampled: int = 0  # pages judged for the opinion share
    sampled_opinion: int = 0  # of which opinion-type
    sitemap_dated: int = 0  # URLs dated by the period their archive sitemap is named for
    child_dated: int = 0  # URLs dated by one article of their child sitemap (an estimate)


class SourceDepth(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    country: str
    access: str
    adapter: Literal["generic", "hand-written"]
    status: Status
    sitemaps_read: int = 0
    years: dict[int, Bucket] = {}
    undated: Bucket = Bucket()

    @property
    def partial_paywall(self) -> bool:
        return self.access == PARTIAL_PAYWALL


class DepthReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    generated: date
    methods: list[str]
    countries: list[str]
    since: date
    until: date
    sample_per_year: int
    max_sitemaps_per_year: int
    sources: list[SourceDepth]

    @property
    def file_name(self) -> str:
        return f"{self.generated.isoformat()}-{'+'.join(self.methods)}.json"


def write_depth(report: DepthReport, out_dir: Path = DEFAULT_DEPTH_DIR) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / report.file_name
    path.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return path


def load_depth(path: Path) -> DepthReport:
    return DepthReport.model_validate_json(Path(path).read_text(encoding="utf-8"))


# -- which sources, and which run together ----------------------------------------------------


def depth_sources(registry: Iterable[Source], countries: Iterable[str]) -> list[Source]:
    """Open sources of ``countries`` with a ``crawl:`` block or a hand-written adapter, whose
    access is usable or a partial paywall; in registry order."""
    wanted = set(countries)
    return [
        s
        for s in registry
        if s.country in wanted
        and s.source_type not in EXCLUDED_SOURCE_TYPES
        and is_open(s)
        and s.access in DEPTH_ACCESS
        and (s.crawl is not None or s.id in ADAPTERS)
    ]


def _hosts(source: Source) -> set[str]:
    """The hosts a source's discovery requests: its home and sitemap hosts, ``www.`` folded."""
    urls = [str(source.url)]
    if source.crawl is not None:
        urls += [str(u) for u in source.crawl.sitemaps]
        urls += [r.template for r in source.crawl.sitemap_ranges]
    return {urlsplit(canonical_url(u)).netloc for u in urls}


def host_groups(sources: Sequence[Source]) -> list[list[Source]]:
    """Sources grouped so that any two sharing a host are in one group; in input order."""
    parent = list(range(len(sources)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    owner: dict[str, int] = {}
    for i, src in enumerate(sources):
        for host in _hosts(src):
            if host in owner:
                parent[root(i)] = root(owner[host])
            else:
                owner[host] = i
    groups: dict[int, list[Source]] = {}
    for i, src in enumerate(sources):
        groups.setdefault(root(i), []).append(src)
    return sorted(groups.values(), key=lambda g: sources.index(g[0]))


# -- counting ---------------------------------------------------------------------------------


class _UrlRules:
    """Is a URL an opinion-type URL, from its path alone? (include, then genre_rules)"""

    def __init__(self, config: CrawlConfig) -> None:
        self.include = [re.compile(p) for p in config.include]
        self.rules = [(re.compile(r.pattern), str(r.genre)) for r in config.genre_rules]

    def classify(self, url: str) -> tuple[bool, bool | None]:
        """``(candidate, opinion)``: candidate = passes include; opinion = None if unknown."""
        path = urlsplit(url).path
        if self.include and not any(p.search(path) for p in self.include):
            return False, False
        for pattern, genre in self.rules:
            if pattern.search(path):
                return True, genre in _GENRES
        return True, True if self.include else None


# How a counted URL got its year: its own date (sitemap publication date or URL path), the
# period its archive sitemap is named for, the one article fetched from its child sitemap, or
# its page's own date (a page fetched now or in an earlier run).
Basis = Literal["own", "sitemap", "sampled_child", "page"]


@dataclass(order=True)
class _Seen:
    """A counted URL (ordered by its hash: a fixed, spread choice of sample pages)."""

    rank: int
    canonical: str = field(compare=False)
    url: str = field(compare=False)
    weight: float = field(compare=False)
    candidate: bool = field(compare=False)
    opinion: bool | None = field(compare=False)
    basis: Basis = field(default="own", compare=False)


class _Pool:
    """The ``size`` URLs of lowest rank seen (a bounded max-heap)."""

    def __init__(self, size: int) -> None:
        self.size = size
        self._heap: list[tuple[int, _Seen]] = []

    def offer(self, item: _Seen) -> None:
        if self.size <= 0:
            return
        if len(self._heap) < self.size:
            heapq.heappush(self._heap, (-item.rank, item))
        elif item.rank < -self._heap[0][0]:
            heapq.heapreplace(self._heap, (-item.rank, item))

    def ranked(self) -> list[_Seen]:
        return sorted(item for _, item in self._heap)


@dataclass
class _Tally:
    """Weighted counts of one bucket. Its sample pools hold only URLs whose discovery date
    falls in it, so the pages sampled do not depend on what earlier runs learnt."""

    pool_size: int
    urls: float = 0.0
    candidates: float = 0.0
    opinion: float = 0.0
    sitemap_dated: float = 0.0
    child_dated: float = 0.0
    weighted: bool = False
    moved_judged: int = 0  # pages moved in by their own date, with a verdict
    moved_opinion: int = 0
    pool_all: _Pool = field(init=False)
    pool_candidates: _Pool = field(init=False)

    def __post_init__(self) -> None:
        self.pool_all = _Pool(self.pool_size)
        self.pool_candidates = _Pool(self.pool_size)

    def add(self, item: _Seen, sign: int = 1, *, pool: bool = True) -> None:
        w = sign * item.weight
        self.urls += w
        self.candidates += w * item.candidate
        self.opinion += w * bool(item.opinion)
        if item.basis == "sitemap":
            self.sitemap_dated += w
        elif item.basis == "sampled_child":
            self.child_dated += w
        self.weighted |= item.weight != 1.0
        if sign > 0 and pool:
            self.pool_all.offer(item)
            if item.candidate:
                self.pool_candidates.offer(item)


@dataclass(frozen=True)
class _Judged:
    opinion: bool
    page_date: date | None


@dataclass(frozen=True)
class _Move:
    """A URL whose page date puts it in another bucket than its discovery date."""

    item: _Seen
    old: int | None
    new: int | None | Literal[False]  # False: the page date is outside the window
    opinion: bool | None  # the page's verdict, if known


def _rank(canonical: str) -> int:
    return int.from_bytes(hashlib.blake2b(canonical.encode("utf-8"), digest_size=8).digest())


def _trusted_date(found: DiscoveredUrl) -> date | None:
    """The discovery date if it is a publication date (not a lastmod)."""
    return found.date if found.date_kind in ("published", "url_path", "sitemap") else None


def _verdict(genre: str | None) -> bool | None:
    return None if genre is None else genre in _GENRES


@dataclass
class _Options:
    since: date
    until: date
    methods: tuple[DiscoveryMethod, ...]
    sample_per_year: int
    max_sitemaps_per_year: int
    refresh_sitemaps: bool
    date_children: bool
    max_child_dates: int


class _SourceRun:
    """Measures one source with one worker's fetcher.

    Idempotent: a URL's discovery bucket comes from discovery alone (its own date, its
    sitemap's period, or its child sitemap's dating article, whose verdict is in the index
    after the first run), so the pools and pages sampled are the same on every run. Page dates,
    from this run's sampling or any earlier fetch, then move URLs between buckets, the same
    way on every run.
    """

    def __init__(
        self,
        src: Source,
        adapter: SourceAdapter | None,
        indexed: IndexedFetcher,
        opts: _Options,
    ) -> None:
        assert src.crawl is not None
        self.src = src
        self.config: CrawlConfig = src.crawl
        self.adapter = adapter
        self.indexed = indexed
        self.index: UrlIndex = indexed.index
        self.opts = opts
        self.rules = _UrlRules(self.config)
        self.tallies: dict[int | None, _Tally] = {}
        self.moves: dict[str, _Move] = {}
        self.seen: set[int] = set()
        self.sitemaps_read = 0
        self.child_dates = 0  # child sitemaps dated by one article
        self.child_tries = 0  # dating tries, failed ones too (capped by max_child_dates)
        self.child_requests = 0  # requests that dating took

    def tally(self, year: int | None) -> _Tally:
        if year not in self.tallies:
            self.tallies[year] = _Tally(ATTEMPTS_PER_PAGE * self.opts.sample_per_year)
        return self.tallies[year]

    def bucket_of(self, day: date | None) -> int | None | Literal[False]:
        """The year to count ``day`` in, None for undated, False if outside the window."""
        if day is None:
            return None
        return day.year if self.opts.since <= day <= self.opts.until else False

    def note_move(
        self, item: _Seen, old: int | None, page_date: date, opinion: bool | None
    ) -> None:
        new = self.bucket_of(page_date)
        if new != old:
            self.moves.setdefault(item.canonical, _Move(item, old, new, opinion))

    # -- discovery

    def discoveries(self) -> Iterator[tuple[DiscoveryMethod, SitemapDiscovery]]:
        for method in self.opts.methods:
            if method is DiscoveryMethod.SITEMAP:
                yield (
                    method,
                    SitemapDiscovery(
                        refresh=self.opts.refresh_sitemaps,
                        max_per_year=self.opts.max_sitemaps_per_year,
                    ),
                )
            else:
                raise ValueError(f"depth does not support discovery method {method}")

    def discover(self) -> None:
        # include narrows to opinion URLs; depth counts all URLs, so it applies include itself
        config = self.config.model_copy(update={"include": []})
        for _, discovery in self.discoveries():
            child: list[DiscoveredUrl] = []
            found = discovery.discover(
                self.src, config, self.indexed.fetcher, self.opts.since, self.opts.until
            )
            for item in found:  # one sitemap's URLs come together: counted per child sitemap
                if child and item.sitemap != child[-1].sitemap:
                    self.take_child(child)
                    child = []
                child.append(item)
            self.take_child(child)
            self.sitemaps_read += discovery.sitemaps_read
            log.info(
                "%s: discovery done: %d sitemaps read, %d URLs (%d distinct)",
                self.src.id, discovery.sitemaps_read, discovery.urls_found, len(self.seen),
            )  # fmt: skip

    def take_child(self, items: list[DiscoveredUrl]) -> None:
        """Index and count the URLs one sitemap listed."""
        if not items:
            return
        known: dict[str, tuple[date | None, str | None]] = {}
        for i in range(0, len(items), BATCH):
            known |= self.index.add_many(
                (d.url, self.src.id, d.method, _trusted_date(d)) for d in items[i : i + BATCH]
            )
        # Dating pages are taken only among URLs this child counts (not yet seen elsewhere), so
        # a page dates the child it is counted in, on every run.
        undated: dict[int, DiscoveredUrl] = {}
        for d in items:
            rank = _rank(canonical_url(d.url))
            if _trusted_date(d) is None and rank not in self.seen:
                undated.setdefault(rank, d)
        child_date = self.date_child(list(undated.values())) if undated else None
        for d in items:
            canonical = canonical_url(d.url)
            rank = _rank(canonical)
            if rank in self.seen:
                continue  # listed twice (two sitemaps, or a URL variant)
            self.seen.add(rank)
            day = _trusted_date(d)
            basis: Basis = "sitemap" if d.date_kind == "sitemap" else "own"
            if day is None and child_date is not None:
                day, basis = child_date, "sampled_child"
            year = self.bucket_of(day)
            if year is False:
                continue
            candidate, opinion = self.rules.classify(d.url)
            item = _Seen(rank, canonical, d.url, d.weight, candidate, opinion, basis)
            self.tally(year).add(item)
            page_date, genre = known.get(canonical, (None, None))
            if page_date is not None:
                self.note_move(item, year, page_date, _verdict(genre))
        log.info("%s: %d distinct URLs so far", self.src.id, len(self.seen))

    def date_child(self, undated: list[DiscoveredUrl]) -> date | None:
        """The page date of the child's first undated URL (else its last), fetched once.

        Every try counts toward ``max_child_dates`` (failed ones too), so the cap bounds the
        requests; tries are counted whether or not the page is already in the index, so the
        same children are dated on every run.
        """
        if not self.opts.date_children:
            return None
        sitemap = undated[0].sitemap
        tries = [undated[0]] + ([undated[-1]] if len(undated) > 1 else [])
        for d in tries:
            if self.child_tries >= self.opts.max_child_dates:
                log.info("%s: child-dating cap reached at %s", self.src.id, sitemap)
                return None
            self.child_tries += 1
            before = self.indexed.fetcher.requests
            verdict = self.judge(canonical_url(d.url), d.url)
            self.child_requests += self.indexed.fetcher.requests - before
            if verdict is not None and verdict.page_date is not None:
                self.child_dates += 1
                log.info(
                    "%s: child sitemap %s dated %s by one article (%d dating requests so far)",
                    self.src.id, sitemap, verdict.page_date, self.child_requests,
                )  # fmt: skip
                return verdict.page_date
        log.info("%s: child sitemap %s could not be dated", self.src.id, sitemap)
        return None

    # -- sampling

    def judge(self, canonical: str, url: str) -> _Judged | None:
        """The opinion verdict and page date for one page, from the index or one fetch."""
        row = self.index.row(canonical)
        if row is not None and row.genre is not None:
            return _Judged(row.genre in _GENRES, row.page_date)
        if self.adapter is None:
            return None
        result = self.indexed.get(url)
        if result is None or result.outcome is not FetchOutcome.OK or result.html is None:
            return None
        try:
            art = self.adapter.parse(url, result.html)
        except OutOfScope:
            self.index.record(canonical, FetchStatus.OUT_OF_SCOPE, genre=NOT_SAMPLED)
            return _Judged(False, None)
        except ParseError as err:
            log.info("%s: parse error %s: %s", self.src.id, url, err)
            self.index.record(canonical, FetchStatus.PARSE_ERROR)
            return None
        is_opinion = art.genre in set(Genre)
        if not is_opinion:
            status = FetchStatus.WRONG_GENRE
        elif len(art.text) < MIN_TEXT_CHARS:
            status = FetchStatus.TOO_SHORT
        else:
            status = FetchStatus.OK  # the page stays in the HTTP cache for the pool to parse
        self.index.record(canonical, status, page_date=art.date, genre=str(art.genre))
        return _Judged(is_opinion, art.date)

    def needs_sample(self, tally: _Tally) -> bool:
        if round(tally.urls) <= 0:
            return False
        return self.config.opaque_urls or round(tally.opinion) == 0

    def sample(self, year: int | None, tally: _Tally) -> tuple[int, int]:
        """Judge up to ``sample_per_year`` pages of the bucket's pool: (judged, opinion)."""
        pool = tally.pool_candidates if self.config.opaque_urls else tally.pool_all
        judged = opinion = tries = 0
        for item in pool.ranked():
            if judged >= self.opts.sample_per_year or tries >= pool.size:
                break
            tries += 1
            verdict = self.judge(item.canonical, item.url)
            if verdict is None:
                continue
            judged += 1
            opinion += verdict.opinion
            if verdict.page_date is not None:
                self.note_move(item, year, verdict.page_date, verdict.opinion)
        log.info("%s: %s sampled: %d/%d opinion", self.src.id, year or "undated", opinion, judged)
        return judged, opinion

    # -- the result

    def run(self) -> SourceDepth:
        self.discover()
        samples = {
            year: self.sample(year, tally)
            for year, tally in list(self.tallies.items())
            if self.needs_sample(tally)
        }
        for move in self.moves.values():  # a page's own date is better than the sitemap's
            self.tallies[move.old].add(move.item, sign=-1)
            if move.new is not False:
                target = self.tally(move.new)
                target.add(replace(move.item, basis="page"), pool=False)
                if move.opinion is not None:
                    target.moved_judged += 1
                    target.moved_opinion += move.opinion
        buckets: dict[int | None, Bucket] = {}
        for year, tally in self.tallies.items():
            estimate = tally.weighted or round(tally.child_dated) > 0
            bucket = Bucket(
                urls=round(tally.urls),
                urls_estimate=estimate,
                opinion=round(tally.opinion),
                opinion_estimate=estimate,
                sitemap_dated=round(tally.sitemap_dated),
                child_dated=round(tally.child_dated),
            )
            if year in samples:
                judged, opinion = samples[year]
            elif self.needs_sample(tally):  # made or changed by moved pages: their verdicts
                judged, opinion = tally.moved_judged, tally.moved_opinion
            else:
                judged = -1
            if judged >= 0:
                base = tally.candidates if self.config.opaque_urls else tally.urls
                bucket.opinion = round(base * opinion / judged) if judged else None
                bucket.opinion_estimate = True
                bucket.sampled, bucket.sampled_opinion = judged, opinion
            if bucket.urls or bucket.sampled:
                buckets[year] = bucket
        if self.child_dates:
            log.info(
                "%s: %d child sitemaps dated by one article each, %d extra requests",
                self.src.id, self.child_dates, self.child_requests,
            )  # fmt: skip
        undated = buckets.pop(None, Bucket())
        status: Status = "ok" if self.sitemaps_read else "no sitemap"
        return _source_depth(self.src, status, self.sitemaps_read, buckets, undated)


def _source_depth(
    src: Source,
    status: Status,
    sitemaps_read: int = 0,
    years: Mapping[int | None, Bucket] | None = None,
    undated: Bucket | None = None,
) -> SourceDepth:
    return SourceDepth(
        id=src.id,
        name=src.name,
        country=src.country,
        access=src.access,
        adapter="hand-written" if src.id in ADAPTERS else "generic",
        status=status,
        sitemaps_read=sitemaps_read,
        years={y: b for y, b in sorted((years or {}).items()) if y is not None},
        undated=undated or Bucket(),
    )


def _measure(
    src: Source, adapter: SourceAdapter | None, indexed: IndexedFetcher, opts: _Options
) -> SourceDepth:
    if src.crawl is None:
        log.info("%s: no crawl block: no sitemap", src.id)
        return _source_depth(src, "no sitemap")
    log.info("%s: depth started", src.id)
    try:
        result = _SourceRun(src, adapter, indexed, opts).run()
    except Exception:  # one source's failure must not stop the other workers
        log.exception("%s: depth failed", src.id)
        return _source_depth(src, "error")
    log.info("%s: depth done (%s, %d sitemaps read)", src.id, result.status, result.sitemaps_read)
    return result


def run_depth(
    sources: Sequence[Source],
    adapters: Mapping[str, SourceAdapter],
    since: date,
    until: date,
    *,
    index: UrlIndex,
    fetcher_factory: Callable[[HostGate], PoliteFetcher],
    methods: Sequence[DiscoveryMethod] = SUPPORTED_METHODS,
    sample_per_year: int = 5,
    max_sitemaps_per_year: int = 24,
    refresh_sitemaps: bool = False,
    date_children: bool = True,
    max_child_dates: int = DEFAULT_MAX_CHILD_DATES,
    countries: Sequence[str] | None = None,
    generated: date | None = None,
) -> DepthReport:
    """Measure ``sources``: one worker thread per host group, each with its own fetcher.

    ``fetcher_factory`` gets the run's ``HostGate``: fetchers made with it never request one
    host at once, even a host no source names (a robots ``Sitemap:`` host, a CDN).
    """
    unsupported = [m for m in methods if m not in SUPPORTED_METHODS]
    if unsupported:
        raise ValueError(f"depth does not support discovery methods {unsupported}")
    opts = _Options(
        since, until, tuple(methods), sample_per_year, max_sitemaps_per_year, refresh_sitemaps,
        date_children, max_child_dates,
    )  # fmt: skip
    gate = HostGate()
    results: dict[str, SourceDepth] = {}

    def work(group: list[Source]) -> None:
        fetcher = fetcher_factory(gate)
        apply_politeness(fetcher, group)
        indexed = IndexedFetcher(fetcher, index)
        for src in group:
            results[src.id] = _measure(src, adapters.get(src.id), indexed, opts)

    groups = host_groups(sources)
    with ThreadPoolExecutor(max_workers=max(1, len(groups)), thread_name_prefix="depth") as pool:
        for future in [pool.submit(work, g) for g in groups]:
            future.result()
    return DepthReport(
        generated=generated or date.today(),
        methods=[str(m) for m in methods],
        countries=list(countries)
        if countries is not None
        else sorted({s.country for s in sources}),
        since=since,
        until=until,
        sample_per_year=sample_per_year,
        max_sitemaps_per_year=max_sitemaps_per_year,
        sources=[results[s.id] for s in sources],
    )


# -- the report -------------------------------------------------------------------------------


def _cell(n: int | None, estimate: bool) -> str:
    if n is None:
        return "?"
    return f"~{n:,}" if estimate else f"{n:,}"


def _sum(buckets: list[Bucket], opinion: bool) -> tuple[int | None, bool]:
    """The total of a column over sources, and whether it holds an estimate."""
    if not buckets:
        return 0, False
    if opinion:
        values = [b.opinion for b in buckets]
        estimate = any(b.opinion_estimate or b.opinion is None for b in buckets)
    else:
        values = [b.urls for b in buckets]
        estimate = any(b.urls_estimate for b in buckets)
    return sum(v or 0 for v in values), estimate


def _country_table(report: DepthReport) -> list[str]:
    countries = report.countries
    header = ["Year"]
    for c in countries:
        header += [f"{c} opinion", f"{c} opinion (free access)", f"{c} all URLs"]
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    years = range(report.since.year, report.until.year + 1)
    rows: list[tuple[str, Callable[[SourceDepth], Bucket | None]]] = [
        (str(y), lambda s, y=y: s.years.get(y)) for y in years
    ]
    rows.append(("undated", lambda s: s.undated))
    for label, pick in rows:
        cells = [label]
        for c in countries:
            srcs = [s for s in report.sources if s.country == c and s.status == "ok"]
            all_b = [b for s in srcs if (b := pick(s)) is not None]
            free_b = [b for s in srcs if not s.partial_paywall and (b := pick(s)) is not None]
            cells += [
                _cell(*_sum(all_b, opinion=True)),
                _cell(*_sum(free_b, opinion=True)),
                _cell(*_sum(all_b, opinion=False)),
            ]
        lines.append("| " + " | ".join(cells) + " |")
    return lines


def _markers(s: SourceDepth) -> str:
    marks = []
    if s.partial_paywall:
        marks.append("partial paywall")
    if s.status != "ok":
        marks.append(s.status)
    return ", ".join(marks)


def _sources_table(report: DepthReport) -> list[str]:
    lines = [
        "| Source | Country | Access | Adapter | Status | Sitemaps read | Opinion URLs | All URLs |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for s in report.sources:
        buckets = [*s.years.values(), s.undated]
        opinion = _cell(*_sum(buckets, opinion=True))
        urls = _cell(*_sum(buckets, opinion=False))
        access = f"{s.access} (**partial paywall**)" if s.partial_paywall else s.access
        status = s.status if s.status == "ok" else f"**{s.status}**"
        lines.append(
            f"| [{s.id}](#{s.id}) | {s.country} | {access} | {s.adapter} | {status} "
            f"| {s.sitemaps_read:,} | {opinion} | {urls} |"
        )
    return lines


def _source_section(s: SourceDepth) -> list[str]:
    marks = _markers(s)
    lines = [f"## {s.id}", "", f"{s.name} ({s.country}, {s.access}, {s.adapter} adapter)"]
    if marks:
        lines[-1] += f". **{marks}**"
    lines.append("")
    if s.status != "ok":
        lines += ["Not measured: " + s.status + ".", ""]
        return lines
    lines += [
        "| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by |",
        "|---|---|---|---|---|",
    ]
    rows = [(str(y), b) for y, b in sorted(s.years.items())] + [("undated", s.undated)]
    for label, b in rows:
        sampled = f"{b.sampled_opinion}/{b.sampled}" if b.sampled or b.opinion is None else ""
        basis = []
        if b.sitemap_dated:
            basis.append(f"{b.sitemap_dated:,} sitemap")
        if b.child_dated:
            basis.append(f"~{b.child_dated:,} child sample")
        lines.append(
            f"| {label} | {_cell(b.urls, b.urls_estimate)} "
            f"| {_cell(b.opinion, b.opinion_estimate)} | {sampled} | {'; '.join(basis)} |"
        )
    lines.append("")
    return lines


_INTRO = """# Archive depth

Opinion-type article URLs per year, found by discovery method(s) {methods}, from {since} to {until}. Generated {generated} by `semval depth`; the counts are in `{json_path}`, and `semval depth --report-only {json_path}` regenerates this page from them.

How to read the numbers:

- **All URLs**: distinct article URLs (by canonical URL) the source's sitemaps list with a date in that year. News URLs are counted here, never fetched for the pool.
- **Opinion URLs**: those whose URL path passes the source's `include` and `genre_rules`.
- **`~n` is an estimate.** Either the source has more than {max_sitemaps} dated sitemaps of one series in a year, so an evenly spread sample of them was read and the counts scaled up; or its URLs do not name the section (opaque URLs, or no URL classified as opinion that year), so up to {sample} pages that year were fetched, judged by the source's adapter, and the opinion count is the year's URLs times the opinion share (the *Sampled* column, opinion/judged).
- **`?`**: an estimate was needed, but no sampled page could be judged.
- **Dated by**: a URL with no date of its own takes the period its archive sitemap is named for (date kind `sitemap`; for example `sitemap-articles-2009-03-05.xml` or `?yyyy=2009&mm=03`), counted as exact. A URL in a child sitemap with no dates at all takes the date of one article fetched from that child (date kind `sampled_child`): its year is an estimate, marked `~`. Any page fetched (now or earlier) puts its URL in the year of its own date.
- **undated**: URLs with no publication date in the sitemap or the URL path (a sitemap `lastmod` is not a publication date). They are in no year.
- **partial paywall**: the source's articles are partly paywalled. Its URLs are counted; any page it serves as not free is skipped. The *free access* columns leave these sources out.
- **no sitemap**: no usable sitemap, so not measured by this method.
"""


def render_depth_md(report: DepthReport, json_path: Path | None = None) -> str:
    """The archive-depth report, from the JSON counts alone (``json_path``: where they are)."""
    lines = [
        _INTRO.format(
            methods=", ".join(report.methods),
            since=report.since,
            until=report.until,
            generated=report.generated,
            json_path=Path(json_path or DEFAULT_DEPTH_DIR / report.file_name).as_posix(),
            max_sitemaps=report.max_sitemaps_per_year,
            sample=report.sample_per_year,
        ),
        "## Totals by country and year",
        "",
        *_country_table(report),
        "",
        "## Sources",
        "",
        *_sources_table(report),
        "",
    ]
    for s in report.sources:
        lines += _source_section(s)
    return "\n".join(lines).rstrip() + "\n"
