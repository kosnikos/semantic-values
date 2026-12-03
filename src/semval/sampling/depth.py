"""Archive depth: how many opinion-type article URLs each source has per year. Source-agnostic.

Discovery (method 2: sitemaps, the day listings of adapters that are a ``DatedListing`` and
the paginated listings of those that are a ``PagedListing``; method 3: the Wayback and Common Crawl capture indexes) finds every article URL a source lists
in the window; each is added to the URL index with its method and date, and counted once per
source (by canonical URL) in the year of its date. A date is the page's own (from an earlier
fetch), else the sitemap's publication date, a date in the URL path, the day listing it was on,
or the period its archive sitemap is named for. A sitemap ``lastmod`` is when an entry last
changed, not when it was published, so a URL with nothing better is counted as undated. A URL
only an archive gives a date for (its earliest capture) is counted in that year as an estimate;
a sitemap or listing date always wins over it. Listing counts are scaled from the days read
(see ``discovery.listing``), paged-listing counts from the pages read (``discovery.paged``).

Opinion URLs are told from the URL path by the source's ``include`` and ``genre_rules``. For
sources whose URLs do not name the section (``opaque_urls``), and for a year where the rules
find no opinion URL at all (such as a year of old URL shapes whose genre only the page tells,
``genre_from_page``), a few pages per year are fetched once, through the URL index, and
parsed by the source's adapter; the opinion count is then the year's URLs times the opinion
share of the pages judged, marked as an estimate. These pages are recorded in the index like
any other fetch, so they are never fetched again and count toward the pool. News URLs are
counted but never fetched, except as part of such a sample.

Sources run concurrently, one worker thread per group of sources sharing a host, each with its
own PoliteFetcher (one HTTP cache), so the per-host delay and robots rules are as before.
Archive requests all go to two hosts (web.archive.org, index.commoncrawl.org), so each archive
method has one dedicated worker that asks for every source in turn and hands each source's
URLs to its source worker; a source worker reads its sitemaps meanwhile and waits only for its
own archive results. An archive-only source (``archive_only``: its site is gone) is found by
the archives alone, and its sampled pages are its Wayback captures; so are the sampled pages
of old URL shapes (``genre_from_page``) the site now answers 404 for (through one archive
client that all source workers share, so its stop and back-off hold host-wide). A rerun reads
sitemaps and archive answers from the cache and sampled pages from the index: it requests
nothing twice.

The output is counts only (no URLs, no titles): ``data/depth/<date>-<methods>.json`` and the
Markdown report rendered from it alone.
"""

import hashlib
import heapq
import logging
import math
import re
import statistics
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from datetime import date
from itertools import pairwise
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict

from semval.sampling.adapters import ADAPTERS, CONFIGURED, apply_politeness
from semval.sampling.adapters.base import Genre, OutOfScope, ParseError, SourceAdapter
from semval.sampling.archive import ArchiveClient, ArchiveStatus
from semval.sampling.article import MIN_TEXT_CHARS, NOT_SAMPLED
from semval.sampling.crawl_config import CrawlConfig
from semval.sampling.discovery import DiscoveredUrl
from semval.sampling.discovery.archive_index import ArchiveIndexDiscovery
from semval.sampling.discovery.commoncrawl import DEFAULT_CRAWLS_PER_YEAR, CommonCrawlDiscovery
from semval.sampling.discovery.listing import (
    DEFAULT_DAYS_PER_YEAR,
    ListingDiscovery,
    ListingStatus,
)
from semval.sampling.discovery.paged import DEFAULT_PAGES_PER_YEAR, PagedDiscovery
from semval.sampling.discovery.sitemaps import SitemapDiscovery
from semval.sampling.discovery.wayback import WaybackDiscovery
from semval.sampling.fetch import FetchOutcome, HostGate, PoliteFetcher
from semval.sampling.index import (
    DiscoveryMethod,
    FetchStatus,
    IndexedFetcher,
    UrlIndex,
    date_kind_rank,
)
from semval.sampling.listing import DatedListing, PagedListing, PagedSections
from semval.sampling.urls import canonical_url
from semval.sources import EXCLUDED_SOURCE_TYPES, USABLE_ACCESS, AccessLevel, Source, is_open

__all__ = [
    "DEFAULT_DEPTH_DIR",
    "DEFAULT_REPORT",
    "DEPTH_ACCESS",
    "THIN_THRESHOLD",
    "Bucket",
    "ChildOrder",
    "DepthReport",
    "LossRate",
    "SourceDepth",
    "ThinYear",
    "UrlRules",
    "child_series_dates",
    "depth_sources",
    "host_groups",
    "load_depth",
    "rank_url",
    "render_depth_md",
    "run_depth",
    "thin_years",
    "write_depth",
]

log = logging.getLogger(__name__)

DEFAULT_DEPTH_DIR = Path("data/depth")
DEFAULT_REPORT = Path("docs/research/archive-depth.md")
PARTIAL_PAYWALL: AccessLevel = "partial_paywall"
# Depth also measures partial-paywall sources: URLs are counted, and sampled pages are checked
# page by page (isAccessibleForFree). Whether they join the pool is the owner's call.
DEPTH_ACCESS: frozenset[AccessLevel] = USABLE_ACCESS | {PARTIAL_PAYWALL}
ARCHIVE_METHODS = (DiscoveryMethod.WAYBACK, DiscoveryMethod.COMMONCRAWL)
_ARCHIVE_NAMES = tuple(map(str, ARCHIVE_METHODS))
# the site's own index: sitemaps, day listings, paginated listings
SITE_METHODS = (DiscoveryMethod.SITEMAP, DiscoveryMethod.LISTING, DiscoveryMethod.PAGED)
SUPPORTED_METHODS = (*SITE_METHODS, *ARCHIVE_METHODS)
DEFAULT_METHODS = (DiscoveryMethod.SITEMAP,)
ATTEMPTS_PER_PAGE = 3  # pages tried per page wanted in a year's sample
BATCH = 1000  # discovered URLs added to the index per transaction
DEFAULT_MAX_CHILD_DATES = 2000  # child-dating tries (article lookups) per source
_GENRES = frozenset(str(g) for g in Genre)
THIN_THRESHOLD = 50  # a country-year with fewer expected fetchable opinion articles is thin
MIN_LOSS_PAGES = 5  # fetched opinion pages a source needs for its own loss rate
ASSUMED_LOSS = 0.3  # the loss rate of a source (and country) with no fetched page to go by
# Statuses of a fetched opinion page that never reach the pool (TRANSIENT is not a loss:
# the page is simply retried later; OUT_OF_SCOPE is not a verdict on the URL rules).
LOSS_STATUSES = frozenset({
    FetchStatus.NOT_FREE, FetchStatus.GONE, FetchStatus.CHALLENGE, FetchStatus.ROBOTS,
    FetchStatus.PARSE_ERROR, FetchStatus.TOO_SHORT, FetchStatus.WRONG_GENRE,
    FetchStatus.DUPLICATE_TEXT,
})  # fmt: skip
# The sets of methods that found an opinion URL. "sitemap" is the site's own index: its
# sitemaps, day listings or paginated listings (the key predates listing discovery).
METHOD_KEYS = ("sitemap", "archive", "both")

Status = Literal["ok", "no sitemap", "error"]
# How a source's numbered child sitemaps are ordered in time, by their sampled dates; "mixed":
# series disagree; "unknown": no majority (their children keep their sampled dates).
ChildOrder = Literal["oldest_first", "newest_first", "mixed", "unknown"]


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
    capture_dated: int = 0  # URLs dated by their earliest archive capture (an estimate)
    # Opinion URLs by the methods that found them (sums to ``opinion``): "sitemap" only (the
    # site's own index: sitemap and/or listing), "archive" only (wayback and/or commoncrawl),
    # "both". None: a run before this was kept.
    by_methods: dict[str, int] | None = None
    by_methods_estimate: bool = False  # the split is scaled from a sample of the URLs


class LossRate(BaseModel):
    """The share of a source's fetched opinion-URL pages that never reach the pool."""

    model_config = ConfigDict(extra="forbid")

    rate: float
    basis: Literal["own", "country median", "assumed"]
    fetched: int = 0  # fetched pages the URL rules call opinion (the source's own)
    ok: int = 0  # of which a usable opinion page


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
    archives: dict[str, ArchiveStatus] = {}  # per archive method run: how it went
    archive_urls: dict[str, int] = {}  # per archive method: distinct URLs it found
    # per archive method that was not ok: why, in a few words (older runs: none kept)
    archive_errors: dict[str, str] = {}
    listing: ListingStatus | None = None  # None: the listing method was not run
    listing_urls: int = 0  # distinct URLs on the day listing pages read
    listing_days: int = 0  # day listing pages read (404s included)
    listing_cut_year: int | None = None  # the year the listing stopped in: counted unscaled
    paged: ListingStatus | None = None  # None: the paged method was not run
    paged_urls: int = 0  # distinct URLs on the paginated listing pages read
    paged_pages: int = 0  # paginated listing pages read (searches included)
    paged_undated: int = 0  # of the URLs, those with no date at all (not counted in a year)
    paged_cut_year: int | None = None  # the year the paged listing stopped in: unscaled
    # the order of the numbered child sitemaps dated by one article (None: no such series)
    child_order: ChildOrder | None = None
    loss: LossRate | None = None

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
    cc_crawls_per_year: int | None = None  # set when Common Crawl was asked
    listing_days_per_year: int | None = None  # set when the listing method was asked
    paged_pages_per_year: int | None = None  # set when the paged method was asked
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


class UrlRules:
    """Is a URL an opinion-type URL, from its path alone (or path and query, with
    ``match_query``)? (include, then genre_from_page, then genre_rules)"""

    def __init__(self, config: CrawlConfig) -> None:
        self.config = config
        self.include = [re.compile(p) for p in config.include]
        self.from_page_rules = [re.compile(p) for p in config.genre_from_page]
        self.rules = [(re.compile(r.pattern), str(r.genre)) for r in config.genre_rules]

    def classify(self, url: str) -> tuple[bool, bool | None]:
        """``(candidate, opinion)``: candidate = passes include; opinion = None if unknown
        (no include and no rule, or a ``genre_from_page`` URL: its page decides)."""
        path = self.config.rule_target(url)
        if self.include and not any(p.search(path) for p in self.include):
            return False, False
        if any(p.search(path) for p in self.from_page_rules):
            return True, None
        for pattern, genre in self.rules:
            if pattern.search(path):
                return True, genre in _GENRES
        return True, True if self.include else None

    def from_page(self, url: str) -> bool:
        """A candidate whose genre only its fetched page can tell (``genre_from_page``)."""
        path = self.config.rule_target(url)
        if self.include and not any(p.search(path) for p in self.include):
            return False
        return any(p.search(path) for p in self.from_page_rules)


# How a counted URL got its year: its own date (sitemap publication date or URL path), the
# period its archive sitemap is named for, the one article fetched from its child sitemap, its
# earliest archive capture, or its page's own date (a page fetched now or in an earlier run).
Basis = Literal["own", "sitemap", "sampled_child", "first_capture", "page"]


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


MEMBERS_CAP = 5000  # URLs per bucket kept to split its count by method (lowest ranks)


class _Members:
    """Net weight of the ``cap`` URLs of lowest rank offered: a fixed, spread sample whose
    method split stands for the whole bucket (exact while the bucket has at most ``cap``)."""

    def __init__(self, cap: int) -> None:
        self.cap = cap
        self.weights: dict[str, float] = {}
        self.overflowed = False  # a URL was left out: the sample is not the whole
        self._heap: list[tuple[int, str]] = []  # (-rank, canonical) of the kept URLs

    def add(self, item: "_Seen", w: float) -> None:
        if item.canonical in self.weights:
            self.weights[item.canonical] += w
        elif w > 0 and self.cap > 0:
            if len(self._heap) >= self.cap:
                self.overflowed = True
                if item.rank >= -self._heap[0][0]:
                    return
                _, gone = heapq.heapreplace(self._heap, (-item.rank, item.canonical))
                del self.weights[gone]
            else:
                heapq.heappush(self._heap, (-item.rank, item.canonical))
            self.weights[item.canonical] = w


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
    capture_dated: float = 0.0
    weighted: bool = False
    moved_judged: int = 0  # pages moved in by their own date, with a verdict
    moved_opinion: int = 0
    pool_all: _Pool = field(init=False)
    pool_candidates: _Pool = field(init=False)
    # bounded samples of the URLs the method split reads: opinion URLs; candidate URLs (opaque
    # sources); any URL (a year sampled for its opinion share)
    members_opinion: _Members = field(init=False)
    members_candidate: _Members = field(init=False)
    members_all: _Members = field(init=False)

    def __post_init__(self) -> None:
        self.pool_all = _Pool(self.pool_size)
        self.pool_candidates = _Pool(self.pool_size)
        self.members_opinion = _Members(MEMBERS_CAP)
        self.members_candidate = _Members(MEMBERS_CAP)
        self.members_all = _Members(MEMBERS_CAP)

    def add(self, item: _Seen, sign: int = 1, *, pool: bool = True) -> None:
        w = sign * item.weight
        self.urls += w
        self.candidates += w * item.candidate
        self.opinion += w * bool(item.opinion)
        if item.basis == "sitemap":
            self.sitemap_dated += w
        elif item.basis == "sampled_child":
            self.child_dated += w
        elif item.basis == "first_capture":
            self.capture_dated += w
        self.weighted |= item.weight != 1.0
        self.members_all.add(item, w)
        if item.candidate:
            self.members_candidate.add(item, w)
        if item.opinion:
            self.members_opinion.add(item, w)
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
    """A URL whose page date (or, for an undated one, archive date) puts it in another bucket
    than its discovery date."""

    item: _Seen
    old: int | None
    new: int | None | Literal[False]  # False: the page date is outside the window
    opinion: bool | None  # the page's verdict, if known
    basis: Basis = "page"


def rank_url(canonical: str) -> int:
    return int.from_bytes(hashlib.blake2b(canonical.encode("utf-8"), digest_size=8).digest())


def _trusted_date(found: DiscoveredUrl) -> date | None:
    """The discovery date if it is a publication date (not a lastmod)."""
    trusted = ("published", "url_path", "listing", "sitemap")
    return found.date if found.date_kind in trusted else None


def _better_found(a: DiscoveredUrl, b: DiscoveredUrl) -> bool:
    """Is ``a``'s date better than ``b``'s (a better kind, or an earlier first capture)?"""
    ra, rb = date_kind_rank(a.date_kind), date_kind_rank(b.date_kind)
    if ra != rb:
        return ra < rb
    return a.date is not None and (b.date is None or a.date < b.date)


@dataclass(frozen=True)
class _ArchiveResult:
    """What one archive method gave for one source."""

    status: ArchiveStatus
    urls: list[DiscoveredUrl] = field(default_factory=list)
    requests: int = 0
    detail: str | None = None  # why it was not ok, in a few words


def _method_class(methods: frozenset[DiscoveryMethod]) -> str:
    """ "sitemap" (the site's own index: sitemap and/or listing), "archive" (wayback and/or
    commoncrawl) or "both" for a URL's methods."""
    archive = bool(methods & set(ARCHIVE_METHODS))
    if archive and methods & set(SITE_METHODS):
        return "both"
    return "archive" if archive else "sitemap"


def _scale_counts(weights: Mapping[str, float], total: int) -> dict[str, int]:
    """Whole numbers in the proportions of ``weights`` that sum to ``total`` (largest
    remainder)."""
    weight_sum = sum(weights.values())
    if weight_sum <= 0 or total <= 0:
        return dict.fromkeys(weights, 0)
    exact = {k: total * w / weight_sum for k, w in weights.items()}
    counts = {k: int(v) for k, v in exact.items()}
    by_remainder = sorted(exact, key=lambda k: exact[k] - counts[k], reverse=True)
    for k in by_remainder[: total - sum(counts.values())]:
        counts[k] += 1
    return counts


def _verdict(genre: str | None) -> bool | None:
    return None if genre is None else genre in _GENRES


@dataclass
class _DatedChild:
    """A child sitemap dated by one article, and the URLs it counts by that date (with the
    page date and genre the index already had for each)."""

    sitemap: str
    day: date
    items: list[tuple[_Seen, date | None, str | None]] = field(default_factory=list)


_NUMBERED = re.compile(r"^(?P<head>.*?)(?P<n>\d*)(?P<tail>\.xml(?:\.gz)?)$")


def _series_key(sitemap: str) -> tuple[tuple[str, str, str, str], int] | None:
    """(series, number) of a numbered child sitemap such as ``post-sitemap12.xml`` (the
    unnumbered ``post-sitemap.xml`` is number 1); None for another name or a query."""
    parts = urlsplit(sitemap)
    if parts.query:
        return None
    folder, _, name = parts.path.rpartition("/")
    m = _NUMBERED.match(name)
    if m is None:
        return None
    return (parts.netloc, folder, m["head"], m["tail"]), int(m["n"] or 1)


def _midpoint(a: date, b: date) -> date:
    return a + (b - a) / 2 if b >= a else b + (a - b) / 2


def child_series_dates(
    children: Sequence[tuple[str, date]], until: date
) -> tuple[list[date], ChildOrder | None]:
    """The date for each child-dated sitemap ``(url, sampled date)``, and the source's order.

    The children of a numbered series (``post-sitemap1.xml``, ``post-sitemap2.xml`` ...) are
    ordered by their sampled dates: oldest first (most consecutive pairs rise) or newest first
    (most fall). The sampled article is the child's first URL, so a child spans from its own
    date to the next-numbered child's: it takes their midpoint. The last-numbered child has no
    next one: its span is taken as long as the one before it (oldest first: up to ``until``,
    the window end). Other children, a series of one, or one with no majority keep their
    sampled dates. The order: the series' one order, "mixed" if they differ, None if none.
    """
    days = [d for _, d in children]
    series: dict[tuple[str, str, str, str], list[tuple[int, int]]] = {}
    for i, (url, _) in enumerate(children):
        key = _series_key(url)
        if key is not None:
            series.setdefault(key[0], []).append((key[1], i))
    orders: set[ChildOrder] = set()
    for members in series.values():
        numbers = [n for n, _ in members]
        if len(members) < 2 or len(set(numbers)) != len(numbers):
            continue
        idx = [i for _, i in sorted(members)]
        d = [children[i][1] for i in idx]
        rise = sum(b > a for a, b in pairwise(d))
        fall = sum(b < a for a, b in pairwise(d))
        if rise == fall:
            orders.add("unknown")
            continue
        oldest_first = rise > fall
        orders.add("oldest_first" if oldest_first else "newest_first")
        for k, i in enumerate(idx):
            if k + 1 < len(d):
                other = d[k + 1]
            else:
                span = d[k] - d[k - 1]  # oldest first: positive; newest first: negative
                other = min(d[k] + span, until) if oldest_first else d[k] + span
            days[i] = _midpoint(d[k], other)
    if not orders:
        return days, None
    return days, orders.pop() if len(orders) == 1 else "mixed"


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
    cc_crawls_per_year: int = DEFAULT_CRAWLS_PER_YEAR
    listing_days_per_year: int = DEFAULT_DAYS_PER_YEAR
    paged_pages_per_year: int = DEFAULT_PAGES_PER_YEAR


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
        archives: Mapping[DiscoveryMethod, "Future[_ArchiveResult]"] | None = None,
    ) -> None:
        assert src.crawl is not None
        self.src = src
        self.config: CrawlConfig = src.crawl
        self.adapter = adapter
        self.indexed = indexed
        self.index: UrlIndex = indexed.index
        self.opts = opts
        self.rules = UrlRules(self.config)
        self.tallies: dict[int | None, _Tally] = {}
        self.moves: dict[str, _Move] = {}
        self.seen: set[int] = set()
        self.sitemaps_read = 0
        self.child_dates = 0  # child sitemaps dated by one article
        self.child_tries = 0  # dating tries, failed ones too (capped by max_child_dates)
        self.child_requests = 0  # requests that dating took
        self.dated_children: list[_DatedChild] = []  # counted when the series is dated
        self.child_order: ChildOrder | None = None
        self.archives = dict(archives or {})
        self.archive_status: dict[str, ArchiveStatus] = {}
        self.archive_urls: dict[str, int] = {}
        self.archive_errors: dict[str, str] = {}
        self.listing: ListingStatus | None = None
        self.listing_urls = self.listing_days = 0
        self.listing_cut_year: int | None = None
        self.paged: ListingStatus | None = None
        self.paged_urls = self.paged_pages = self.paged_undated = 0
        self.paged_cut_year: int | None = None
        self.undated_items: dict[int, _Seen] = {}  # undated URLs counted: an archive may date them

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
        """A page's own date moves its URL; it overrides a move by archive date."""
        new = self.bucket_of(page_date)
        held = self.moves.get(item.canonical)
        if held is not None and held.basis != "page":
            del self.moves[item.canonical]
            held = None
        if held is None and new != old:
            self.moves[item.canonical] = _Move(item, old, new, opinion)

    # -- discovery

    def discover(self) -> None:
        if self.config.archive_only:  # the site is gone: nothing is asked of its host
            log.info("%s: archive-only source: site methods skipped", self.src.id)
            if DiscoveryMethod.LISTING in self.opts.methods:
                self.listing = "n/a"
            if DiscoveryMethod.PAGED in self.opts.methods:
                self.paged = "n/a"
        else:
            if DiscoveryMethod.SITEMAP in self.opts.methods:
                self.discover_sitemaps()
            if DiscoveryMethod.LISTING in self.opts.methods:
                self.discover_listing()
            if DiscoveryMethod.PAGED in self.opts.methods:
                self.discover_paged()
        archived: list[DiscoveredUrl] = []
        for method, future in self.archives.items():
            result = future.result()  # waits for the archive worker to reach this source
            self.archive_status[str(method)] = result.status
            self.archive_urls[str(method)] = len(result.urls)
            if result.detail:
                self.archive_errors[str(method)] = result.detail
            archived += result.urls
            log.info("%s: %s gave %d URLs (%s, %d requests)", self.src.id, method,
                     len(result.urls), result.status, result.requests)  # fmt: skip
        self.take_found(archived)

    def discover_sitemaps(self) -> None:
        # include narrows to opinion URLs; depth counts all URLs, so it applies include itself
        config = self.config.model_copy(update={"include": []})
        discovery = SitemapDiscovery(
            refresh=self.opts.refresh_sitemaps, max_per_year=self.opts.max_sitemaps_per_year
        )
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
        self.close_children()
        self.sitemaps_read += discovery.sitemaps_read
        log.info(
            "%s: discovery done: %d sitemaps read, %d URLs (%d distinct)",
            self.src.id, discovery.sitemaps_read, discovery.urls_found, len(self.seen),
        )  # fmt: skip

    def discover_listing(self) -> None:
        """The URLs of the source's day listing pages, if its adapter has them."""
        if not isinstance(self.adapter, DatedListing):
            self.listing = "n/a"
            return
        # as for sitemaps: depth counts all URLs, so it applies include itself
        config = self.config.model_copy(update={"include": []})
        discovery = ListingDiscovery(self.adapter, days_per_year=self.opts.listing_days_per_year)
        found = list(
            discovery.discover(
                self.src, config, self.indexed.fetcher, self.opts.since, self.opts.until
            )
        )
        self.listing = discovery.status
        self.listing_urls, self.listing_days = discovery.urls_found, discovery.days_read
        self.listing_cut_year = discovery.cut_year
        log.info(
            "%s: listing gave %d URLs from %d days (%s, %d requests)",
            self.src.id, discovery.urls_found, discovery.days_read, discovery.status,
            discovery.requests,
        )  # fmt: skip
        self.take_found(found)

    def discover_paged(self) -> None:
        """The URLs of the source's paginated listing(s), if its adapter has any."""
        if isinstance(self.adapter, PagedSections):
            listings = list(self.adapter.paged_listings())
        elif isinstance(self.adapter, PagedListing):
            listings = [self.adapter]
        else:
            self.paged = "n/a"
            return
        # as for sitemaps: depth counts all URLs, so it applies include itself
        config = self.config.model_copy(update={"include": []})
        found: list[DiscoveredUrl] = []
        self.paged = "ok"
        for listing in listings:
            discovery = PagedDiscovery(listing, pages_per_year=self.opts.paged_pages_per_year)
            found += discovery.discover(
                self.src, config, self.indexed.fetcher, self.opts.since, self.opts.until
            )
            if discovery.status == "error":
                self.paged = "error"
                self.paged_cut_year = self.paged_cut_year or discovery.cut_year
            self.paged_pages += discovery.pages_read
            log.info(
                "%s: paged listing %s gave %d URLs (%d undated) from %d pages, last page %d "
                "(%s, %d requests)",
                self.src.id, listing.page_url(1), discovery.urls_found, discovery.undated,
                discovery.pages_read, discovery.last_page, discovery.status, discovery.requests,
            )  # fmt: skip
        urls = {canonical_url(d.url) for d in found}
        self.paged_urls = len(urls)
        self.paged_undated = len(urls - {canonical_url(d.url) for d in found if d.date})
        self.take_found(found)

    def take_found(self, items: list[DiscoveredUrl]) -> None:
        """Index every URL a listing or archive method found; count those not yet counted.

        These come after the sitemaps' (and archive URLs after the listing's), so a date
        already counted is kept; an undated sitemap URL takes the new date (a move, overridden
        by a page's own date).
        """
        if not items:
            return
        known: dict[str, tuple[date | None, str | None]] = {}
        for i in range(0, len(items), BATCH):
            known |= self.index.add_many(
                (d.url, self.src.id, d.method, d.date, d.date_kind) for d in items[i : i + BATCH]
            )
        best: dict[str, DiscoveredUrl] = {}
        for d in items:  # one URL, found by both methods: the better date
            canonical = canonical_url(d.url)
            if canonical not in best or _better_found(d, best[canonical]):
                best[canonical] = d
        for canonical, d in sorted(best.items()):
            rank = rank_url(canonical)
            basis: Basis = "first_capture" if d.date_kind == "first_capture" else "own"
            if rank in self.seen:
                undated = self.undated_items.pop(rank, None)
                if undated is not None and d.date is not None:
                    move = _Move(undated, None, self.bucket_of(d.date), None, basis)
                    self.moves.setdefault(canonical, move)
                continue
            self.seen.add(rank)
            year = self.bucket_of(d.date)
            if year is False:
                continue
            candidate, opinion = self.rules.classify(d.url)
            item = _Seen(rank, canonical, d.url, d.weight, candidate, opinion, basis)
            self.tally(year).add(item)
            page_date, genre = known.get(canonical, (None, None))
            if page_date is not None:
                self.note_move(item, year, page_date, _verdict(genre))
        log.info("%s: %d distinct URLs so far", self.src.id, len(self.seen))

    def take_child(self, items: list[DiscoveredUrl]) -> None:
        """Index and count the URLs one sitemap listed."""
        if not items:
            return
        known: dict[str, tuple[date | None, str | None]] = {}
        for i in range(0, len(items), BATCH):
            known |= self.index.add_many(
                (d.url, self.src.id, d.method, _trusted_date(d), d.date_kind)
                for d in items[i : i + BATCH]
            )
        # Dating pages are taken only among URLs this child counts (not yet seen elsewhere), so
        # a page dates the child it is counted in, on every run.
        undated: dict[int, DiscoveredUrl] = {}
        for d in items:
            rank = rank_url(canonical_url(d.url))
            if _trusted_date(d) is None and rank not in self.seen:
                undated.setdefault(rank, d)
        child_date = self.date_child(list(undated.values())) if undated else None
        for d in list(undated.values())[:1] + list(undated.values())[-1:]:  # the dating pages
            row = self.index.row(canonical_url(d.url))  # judged just now: their own dates
            if row is not None:
                known[row.canonical] = (row.page_date, row.genre)
        dated = _DatedChild(items[0].sitemap or "", child_date) if child_date else None
        for d in items:
            canonical = canonical_url(d.url)
            rank = rank_url(canonical)
            if rank in self.seen:
                continue  # listed twice (two sitemaps, or a URL variant)
            self.seen.add(rank)
            day = _trusted_date(d)
            basis: Basis = "sitemap" if d.date_kind == "sitemap" else "own"
            page_date, genre = known.get(canonical, (None, None))
            if day is None and dated is not None:  # counted once the series is dated
                candidate, opinion = self.rules.classify(d.url)
                item = _Seen(rank, canonical, d.url, d.weight, candidate, opinion, "sampled_child")
                dated.items.append((item, page_date, genre))
                continue
            year = self.bucket_of(day)
            if year is False:
                continue
            candidate, opinion = self.rules.classify(d.url)
            item = _Seen(rank, canonical, d.url, d.weight, candidate, opinion, basis)
            self.tally(year).add(item)
            if year is None:
                self.undated_items[rank] = item
            if page_date is not None:
                self.note_move(item, year, page_date, _verdict(genre))
        if dated is not None and dated.items:
            self.dated_children.append(dated)
        log.info("%s: %d distinct URLs so far", self.src.id, len(self.seen))

    def close_children(self) -> None:
        """Count and record the URLs of the children dated by one article, once all are
        read: a numbered series' children take the midpoint between their own and the next
        child's dates (``child_series_dates``). The dates go to the index (date kind
        ``sampled_child``), so the pool can pick them; a better date is kept. No request."""
        children, self.dated_children = self.dated_children, []
        days, self.child_order = child_series_dates(
            [(c.sitemap, c.day) for c in children], self.opts.until
        )
        for child, day in zip(children, days, strict=True):
            year = self.bucket_of(day)
            if year is not False:
                for item, page_date, genre in child.items:
                    self.tally(year).add(item)
                    if page_date is not None:
                        self.note_move(item, year, page_date, _verdict(genre))
            for i in range(0, len(child.items), BATCH):
                self.index.set_dates(
                    ((it.canonical, day) for it, _, _ in child.items[i : i + BATCH]),
                    "sampled_child",
                )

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
            before = self.indexed.requests
            verdict = self.judge(canonical_url(d.url), d.url)
            self.child_requests += self.indexed.requests - before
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
        if self.config.archive_only or self.rules.from_page(url):
            # an archive-only page, or an old URL shape: its Wayback capture if the site has
            # it no more (archive-only: never asked live)
            result = self.indexed.get_or_archived(url)
        else:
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

    def split_methods(
        self, tally: _Tally, which: int, total: int | None
    ) -> tuple[dict[str, int] | None, bool]:
        """``total`` opinion URLs split by the methods that found them (the index knows every
        method of a URL), scaled like the bucket: ``which`` picks the weights counted."""
        if total is None:
            return None, False
        kept = (tally.members_all, tally.members_candidate, tally.members_opinion)[which]
        live = {c: w for c, w in kept.weights.items() if w > 1e-9}
        found = self.index.methods_of(list(live))
        weights = dict.fromkeys(METHOD_KEYS, 0.0)
        for canonical, weight in live.items():
            weights[_method_class(found.get(canonical, frozenset()))] += weight
        return _scale_counts(weights, total), kept.overflowed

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
                target.add(replace(move.item, basis=move.basis), pool=False)
                if move.opinion is not None:
                    target.moved_judged += 1
                    target.moved_opinion += move.opinion
        buckets: dict[int | None, Bucket] = {}
        for year, tally in self.tallies.items():
            estimate = (
                tally.weighted or round(tally.child_dated) > 0 or round(tally.capture_dated) > 0
            )
            bucket = Bucket(
                urls=round(tally.urls),
                urls_estimate=estimate,
                opinion=round(tally.opinion),
                opinion_estimate=estimate,
                sitemap_dated=round(tally.sitemap_dated),
                child_dated=round(tally.child_dated),
                capture_dated=round(tally.capture_dated),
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
            # the opinion count is over the sample's base (candidates, or all URLs) if sampled
            bucket.by_methods, bucket.by_methods_estimate = self.split_methods(
                tally, (1 if self.config.opaque_urls else 0) if judged >= 0 else 2, bucket.opinion
            )
            if bucket.urls or bucket.sampled:
                buckets[year] = bucket
        if self.child_dates:
            log.info(
                "%s: %d child sitemaps dated by one article each, %d extra requests",
                self.src.id, self.child_dates, self.child_requests,
            )  # fmt: skip
        undated = buckets.pop(None, Bucket())
        found = (
            self.sitemaps_read
            or self.listing_urls
            or self.paged_urls
            or any(self.archive_urls.values())
        )
        status: Status = "ok" if found else "no sitemap"
        result = _source_depth(self.src, status, self.sitemaps_read, buckets, undated)
        result.archives, result.archive_urls = self.archive_status, self.archive_urls
        result.archive_errors = self.archive_errors
        result.listing, result.listing_urls = self.listing, self.listing_urls
        result.listing_days, result.listing_cut_year = self.listing_days, self.listing_cut_year
        result.paged, result.paged_urls = self.paged, self.paged_urls
        result.paged_pages, result.paged_undated = self.paged_pages, self.paged_undated
        result.paged_cut_year = self.paged_cut_year
        result.child_order = self.child_order
        return result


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
        adapter="hand-written" if src.id in ADAPTERS or src.id in CONFIGURED else "generic",
        status=status,
        sitemaps_read=sitemaps_read,
        years={y: b for y, b in sorted((years or {}).items()) if y is not None},
        undated=undated or Bucket(),
    )


def _measure(
    src: Source,
    adapter: SourceAdapter | None,
    indexed: IndexedFetcher,
    opts: _Options,
    archives: Mapping[DiscoveryMethod, "Future[_ArchiveResult]"] | None = None,
) -> SourceDepth:
    if src.crawl is None:
        log.info("%s: no crawl block: no sitemap", src.id)
        result = _source_depth(src, "no sitemap")
        result.archives = {str(m): "n/a" for m in archives or {}}
        if DiscoveryMethod.LISTING in opts.methods:  # the listing's URL rules are in crawl:
            result.listing = "n/a"
        if DiscoveryMethod.PAGED in opts.methods:
            result.paged = "n/a"
        return result
    log.info("%s: depth started", src.id)
    try:
        result = _SourceRun(src, adapter, indexed, opts, archives).run()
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
    methods: Sequence[DiscoveryMethod] = DEFAULT_METHODS,
    sample_per_year: int = 5,
    max_sitemaps_per_year: int = 24,
    refresh_sitemaps: bool = False,
    date_children: bool = True,
    max_child_dates: int = DEFAULT_MAX_CHILD_DATES,
    cc_crawls_per_year: int = DEFAULT_CRAWLS_PER_YEAR,
    listing_days_per_year: int = DEFAULT_DAYS_PER_YEAR,
    paged_pages_per_year: int = DEFAULT_PAGES_PER_YEAR,
    countries: Sequence[str] | None = None,
    generated: date | None = None,
) -> DepthReport:
    """Measure ``sources``: one worker thread per host group, each with its own fetcher.

    ``fetcher_factory`` gets the run's ``HostGate``: fetchers made with it never request one
    host at once, even a host no source names (a robots ``Sitemap:`` host, a CDN). Each archive
    method in ``methods`` gets one more worker (see the module docstring).
    """
    unsupported = [m for m in methods if m not in SUPPORTED_METHODS]
    if unsupported:
        raise ValueError(f"depth does not support discovery methods {unsupported}")
    if cc_crawls_per_year < 1:  # checked before any worker starts
        raise ValueError("cc_crawls_per_year must be at least 1")
    if listing_days_per_year < 1:
        raise ValueError("listing_days_per_year must be at least 1")
    if paged_pages_per_year < 1:
        raise ValueError("paged_pages_per_year must be at least 1")
    methods = list(dict.fromkeys(methods))
    opts = _Options(
        since, until, tuple(methods), sample_per_year, max_sitemaps_per_year, refresh_sitemaps,
        date_children, max_child_dates, cc_crawls_per_year, listing_days_per_year,
        paged_pages_per_year,
    )  # fmt: skip
    gate = HostGate()
    results: dict[str, SourceDepth] = {}
    archive_methods = [m for m in methods if m in ARCHIVE_METHODS]
    futures: dict[str, dict[DiscoveryMethod, Future[_ArchiveResult]]] = {
        s.id: {m: Future() for m in archive_methods} for s in sources
    }

    asked = [s for s in sources if s.crawl is not None and s.crawl.archive_prefixes]
    for src in sources:  # resolved now: such a source never waits behind the others
        if src not in asked:
            for future in futures[src.id].values():
                future.set_result(_ArchiveResult("n/a"))

    def archive_work(method: DiscoveryMethod) -> None:
        """Ask one archive for every source with archive prefixes in turn; hand each its
        result."""
        requests = 0
        try:
            discovery = _archive_discovery(method, opts)
            fetcher = fetcher_factory(gate)
            for src in asked:
                assert src.crawl is not None
                future = futures[src.id][method]
                try:
                    urls = list(discovery.discover(src, src.crawl, fetcher, since, until))
                    future.set_result(_ArchiveResult(
                        discovery.status, urls, discovery.requests, discovery.detail
                    ))  # fmt: skip
                except Exception:  # one source's failure must not stop the others
                    log.exception("%s: %s failed", src.id, method)
                    future.set_result(_ArchiveResult("error"))
                requests += discovery.requests
        except Exception:  # the worker itself failed: its sources are reported as errors
            log.exception("%s: archive worker failed", method)
        finally:
            for per_source in futures.values():  # never leave a source worker waiting
                if not per_source[method].done():
                    per_source[method].set_result(_ArchiveResult("error"))
            log.info("%s: done, %d requests", method, requests)

    # sampled pages of archive-only sources and old URL shapes may come from the archive: one
    # client for all source workers, so a stop or back-off holds for the archive host
    archive = ArchiveClient(fetcher_factory(gate))

    def work(group: list[Source]) -> None:
        fetcher = fetcher_factory(gate)
        apply_politeness(fetcher, group)
        indexed = IndexedFetcher(fetcher, index, archive_sources=group, archive=archive)
        for src in group:
            results[src.id] = _measure(src, adapters.get(src.id), indexed, opts, futures[src.id])

    groups = host_groups(sources)
    # Two pools: source workers wait on archive results, so they must not hold the threads
    # the archive workers need.
    with (
        ThreadPoolExecutor(
            max_workers=max(1, len(archive_methods)), thread_name_prefix="archive"
        ) as archive_pool,
        ThreadPoolExecutor(max_workers=max(1, len(groups)), thread_name_prefix="depth") as pool,
    ):
        archive_jobs = [archive_pool.submit(archive_work, m) for m in archive_methods]
        for future in [pool.submit(work, g) for g in groups]:
            future.result()
        for job in archive_jobs:
            job.result()
    _set_loss_rates(sources, [results[s.id] for s in sources], index)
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
        cc_crawls_per_year=(
            cc_crawls_per_year if DiscoveryMethod.COMMONCRAWL in archive_methods else None
        ),
        listing_days_per_year=(
            listing_days_per_year if DiscoveryMethod.LISTING in methods else None
        ),
        paged_pages_per_year=(paged_pages_per_year if DiscoveryMethod.PAGED in methods else None),
        sources=[results[s.id] for s in sources],
    )


def _own_loss(src: Source, index: UrlIndex) -> tuple[int, int]:
    """``(fetched, ok)``: pages of ``src`` that were fetched for good, and those that gave a
    usable opinion page.

    Only pages the URL rules call opinion count. A source with ``opaque_urls`` names no
    section in its URLs, so every fetched page counts (its sampled pages and parse checks);
    pages judged not opinion are left out, since the sampled opinion share already measures
    them. For other sources, a sampled page the rules do not call opinion (a year with no
    opinion URL, sampled for its share) is not counted either: its URL says news.
    """
    if src.crawl is None:
        return 0, 0
    opaque = src.crawl.opaque_urls
    rules = UrlRules(src.crawl)
    fetched = ok = 0
    for url, status, genre in index.fetched_pages(src.id):
        if status is not FetchStatus.OK and status not in LOSS_STATUSES:
            continue
        if opaque:
            if status is FetchStatus.WRONG_GENRE:
                continue
        elif rules.classify(url)[1] is not True:
            continue
        fetched += 1
        ok += status is FetchStatus.OK and (opaque or genre in _GENRES)
    return fetched, ok


def _set_loss_rates(
    sources: Sequence[Source], results: Sequence[SourceDepth], index: UrlIndex
) -> None:
    """Each source's expected loss rate: its own where it has pages to go by, else its
    country's median, else the assumed rate."""
    own = {src.id: _own_loss(src, index) for src in sources}
    rates: dict[str, list[float]] = {}
    for res in results:
        fetched, ok = own[res.id]
        if fetched >= MIN_LOSS_PAGES:
            rates.setdefault(res.country, []).append(1 - ok / fetched)
    for res in results:
        fetched, ok = own[res.id]
        if fetched >= MIN_LOSS_PAGES:
            res.loss = LossRate(rate=1 - ok / fetched, basis="own", fetched=fetched, ok=ok)
        elif res.country in rates:
            res.loss = LossRate(
                rate=statistics.median(rates[res.country]), basis="country median",
                fetched=fetched, ok=ok,
            )  # fmt: skip
        else:
            res.loss = LossRate(rate=ASSUMED_LOSS, basis="assumed", fetched=fetched, ok=ok)


def _archive_discovery(method: DiscoveryMethod, opts: _Options) -> ArchiveIndexDiscovery:
    if method is DiscoveryMethod.WAYBACK:
        return WaybackDiscovery(refresh=opts.refresh_sitemaps)
    if method is DiscoveryMethod.COMMONCRAWL:
        return CommonCrawlDiscovery(
            refresh=opts.refresh_sitemaps, crawls_per_year=opts.cc_crawls_per_year
        )
    raise ValueError(f"not an archive method: {method}")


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


_MISSING = "–"  # a figure an older depth file does not hold


def _method_counts(buckets: list[Bucket]) -> tuple[dict[str, int], bool] | None:
    """Summed opinion URLs by method, and whether any is an estimate; None if unknown."""
    if not buckets or any(b.by_methods is None for b in buckets):
        return None
    total = dict.fromkeys(METHOD_KEYS, 0)
    for b in buckets:
        for key in METHOD_KEYS:
            total[key] += (b.by_methods or {}).get(key, 0)
    return total, any(b.opinion_estimate or b.by_methods_estimate for b in buckets)


def _gain(archive: int, found_by_sitemap: int, estimate: bool) -> str:
    mark = "~" if estimate else ""
    share = f"{mark}{100 * archive / found_by_sitemap:.0f}%" if found_by_sitemap else "n/a"
    return f"+{mark}{archive:,} ({share})"


def _method_cells(buckets: list[Bucket]) -> list[str]:
    """Site index only, archive only, both, and their total."""
    counts = _method_counts(buckets)
    if counts is None:
        return [_MISSING] * 4
    n, estimate = counts
    return [*(_cell(n[key], estimate) for key in METHOD_KEYS), _cell(sum(n.values()), estimate)]


def _gain_cell(measured: list[Bucket], k: int, n: int) -> str:
    """The archives' gain over the site index, from the ``k`` of ``n`` sources an archive
    method answered (``measured``: their buckets); never a number when none did."""
    if k == 0:
        return "not measured"
    if any(b.by_methods is None for b in measured):
        return _MISSING
    counts, estimate = _method_counts(measured) or (dict.fromkeys(METHOD_KEYS, 0), False)
    gain = _gain(counts["archive"], counts["sitemap"] + counts["both"], estimate)
    return gain if k == n else f"partly measured ({k} of {n} sources): {gain}"


def _archive_measured(report: DepthReport, s: SourceDepth) -> bool:
    """Did an archive method of the run answer ``ok`` for ``s``?"""
    return any(s.archives.get(m) == "ok" for m in report.methods if m in _ARCHIVE_NAMES)


def _method_table(report: DepthReport) -> list[str]:
    header = ["Year"]
    for c in report.countries:
        header += [
            f"{c} site index only",
            f"{c} archive only",
            f"{c} both",
            f"{c} total",
            f"{c} archive gain",
        ]
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    rows: list[tuple[str, Callable[[SourceDepth], list[Bucket]]]] = [
        (str(y), lambda s, y=y: [b] if (b := s.years.get(y)) is not None else [])
        for y in range(report.since.year, report.until.year + 1)
    ]
    rows.append(("all years", lambda s: list(s.years.values())))
    for label, pick in rows:
        cells = [label]
        for c in report.countries:
            srcs = [s for s in report.sources if s.country == c and s.status == "ok"]
            measured = [s for s in srcs if _archive_measured(report, s)]
            cells += _method_cells([b for s in srcs for b in pick(s)])
            cells.append(
                _gain_cell([b for s in measured for b in pick(s)], len(measured), len(srcs))
            )
        lines.append("| " + " | ".join(cells) + " |")
    return lines


# What an archive status means, for a source whose JSON keeps no detail (older runs).
_ARCHIVE_WHY = {
    "n/a": "no archive prefixes",
    "robots": "robots.txt disallows",
    "challenge": "bot challenge",
    "transient": "refused or overloaded through the back-off",
    "error": "queries failed",
}


def _archive_note(report: DepthReport) -> list[str]:
    """Why the archive gain leaves sources out: per archive method, the reasons in the data."""
    methods = [m for m in report.methods if m in _ARCHIVE_NAMES]
    if not methods:
        return ["No archive method ran, so the archive gain is not measured.", ""]
    lines = []
    for m in methods:
        reasons: Counter[tuple[str, str]] = Counter()
        for s in report.sources:
            status = s.archives.get(m)
            if s.status == "ok" and status is not None and status != "ok":
                reasons[s.archive_errors.get(m) or _ARCHIVE_WHY.get(status, status), status] += 1
        if reasons:
            parts = [
                f"{why} ({status}, {n} source{'' if n == 1 else 's'})"
                for (why, status), n in sorted(reasons.items(), key=lambda kv: (-kv[1], kv[0]))
            ]
            lines.append(f"- {m}: " + "; ".join(parts))
    if not lines:
        return []
    return ["Archive answers that were not ok (those sources are left out of the gain):", "",
            *lines, ""]  # fmt: skip


@dataclass(frozen=True)
class Contribution:
    """What one source adds to a country-year's expected fetchable opinion articles."""

    id: str
    opinion: int
    loss: LossRate
    estimate: bool

    @property
    def expected(self) -> float:
        return self.opinion * (1 - self.loss.rate)


@dataclass(frozen=True)
class ThinYear:
    country: str
    year: int
    sources: list[Contribution]  # free sources: they make up ``expected``
    partial_paywall_sources: list[Contribution]  # listed, never counted in ``expected``

    @property
    def expected(self) -> float:
        return sum(c.expected for c in self.sources)

    @property
    def with_partial_paywall(self) -> float:
        return self.expected + sum(c.expected for c in self.partial_paywall_sources)

    @property
    def shortfall(self) -> float:
        return THIN_THRESHOLD - self.expected

    @property
    def closes_gap(self) -> bool:
        return self.with_partial_paywall >= THIN_THRESHOLD


def thin_years(report: DepthReport) -> list[ThinYear]:
    """Country-years whose expected fetchable opinion articles (opinion URLs of the open
    sources, less their expected losses; estimates at face value; undated URLs never) are
    under ``THIN_THRESHOLD``, biggest shortfall first. Partial-paywall sources are listed
    apart and do not count toward the expected figure."""
    thin = []
    for country in report.countries:
        for year in range(report.since.year, report.until.year + 1):
            free: list[Contribution] = []
            paywalled: list[Contribution] = []
            for s in report.sources:
                bucket = s.years.get(year)
                if s.country != country or s.status != "ok" or not (bucket and bucket.opinion):
                    continue
                loss = s.loss or LossRate(rate=ASSUMED_LOSS, basis="assumed")
                found = Contribution(s.id, bucket.opinion, loss, bucket.opinion_estimate)
                (paywalled if s.partial_paywall else free).append(found)
            entry = ThinYear(country, year, free, paywalled)
            if entry.expected < THIN_THRESHOLD:
                thin.append(entry)
    return sorted(thin, key=lambda t: (-t.shortfall, t.country, t.year))


def _contributions(items: list[Contribution]) -> str:
    def one(c: Contribution) -> str:
        why = "" if c.loss.basis == "own" else f", {c.loss.basis}"
        return (
            f"{c.id} {math.floor(c.expected):,} of {_cell(c.opinion, c.estimate)} "
            f"({c.loss.rate:.0%} lost{why})"
        )

    return "; ".join(one(c) for c in items)


def _thin_section(report: DepthReport) -> list[str]:
    thin = thin_years(report)
    if not thin:
        return [f"No country-year is thin: each is expected to give {THIN_THRESHOLD} or more.", ""]
    lines = [
        (
            f"{len(thin)} country-year(s) are expected to give fewer than {THIN_THRESHOLD} "
            "fetchable opinion articles, biggest shortfall first."
        ),
        "",
        (
            "| Country-year | Expected fetchable | Shortfall | With partial-paywall sources "
            "| Closes the gap? | Contributing sources | Partial-paywall sources (not counted) |"
        ),
        "|---|---|---|---|---|---|---|",
    ]
    for t in thin:
        lines.append(
            f"| {t.country} {t.year} | {math.floor(t.expected):,} | {math.ceil(t.shortfall):,} "
            f"| {math.floor(t.with_partial_paywall):,} | {'yes' if t.closes_gap else 'no'} "
            f"| {_contributions(t.sources)} | {_contributions(t.partial_paywall_sources)} |"
        )
    lines.append("")
    return lines


def _markers(s: SourceDepth) -> str:
    marks = []
    if s.partial_paywall:
        marks.append("partial paywall")
    if s.status != "ok":
        marks.append(s.status)
    return ", ".join(marks)


def _archives_cell(s: SourceDepth) -> str:
    """Per archive method: the URLs it found, or why it found none."""
    cells = []
    for method, status in s.archives.items():
        if status == "ok":
            cells.append(f"{method} {s.archive_urls.get(method, 0):,}")
        elif status == "n/a":
            cells.append(f"{method} n/a")
        else:  # what it found before or besides the failure, and why it is incomplete
            cells.append(f"{method} {s.archive_urls.get(method, 0):,} **{status}**")
    return "; ".join(cells)


def _listing_cell(s: SourceDepth) -> str:
    """The URLs the day listings gave and the days read, or why there are none."""
    if s.listing is None:
        return _MISSING
    if s.listing == "n/a":
        return "n/a"
    found = f"{s.listing_urls:,} URLs ({s.listing_days:,} days)"
    if s.listing == "ok":
        return f"ok {found}"
    cut = f", {s.listing_cut_year} unscaled" if s.listing_cut_year is not None else ""
    return f"{found} **{s.listing}**{cut}"


def _paged_cell(s: SourceDepth) -> str:
    """The URLs the paginated listing gave and the pages read, or why there are none."""
    if s.paged is None:
        return _MISSING
    if s.paged == "n/a":
        return "n/a"
    undated = f", {s.paged_undated:,} undated" if s.paged_undated else ""
    found = f"{s.paged_urls:,} URLs ({s.paged_pages:,} pages{undated})"
    if s.paged == "ok":
        return f"ok {found}"
    cut = f", {s.paged_cut_year} unscaled" if s.paged_cut_year is not None else ""
    return f"{found} **{s.paged}**{cut}"


def _loss_cell(s: SourceDepth) -> str:
    if s.loss is None:
        return _MISSING
    basis = "" if s.loss.basis == "own" else f" ({s.loss.basis})"
    return f"{s.loss.rate:.0%}{basis}"


def _sources_table(report: DepthReport) -> list[str]:
    archives = any(m in report.methods for m in _ARCHIVE_NAMES)
    listing = str(DiscoveryMethod.LISTING) in report.methods
    paged = str(DiscoveryMethod.PAGED) in report.methods
    lines = [
        "| Source | Country | Access | Adapter | Status | Sitemaps read | Opinion URLs | All URLs |"
        + (" Listing |" if listing else "")
        + (" Paged listing |" if paged else "")
        + (" Archive URLs |" if archives else "")
        + " Expected loss |",
        "|---|---|---|---|---|---|---|---|"
        + ("---|" if listing else "")
        + ("---|" if paged else "")
        + ("---|" if archives else "")
        + "---|",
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
            + (f" {_listing_cell(s)} |" if listing else "")
            + (f" {_paged_cell(s)} |" if paged else "")
            + (f" {_archives_cell(s)} |" if archives else "")
            + f" {_loss_cell(s)} |"
        )
    return lines


_CHILD_ORDER = {
    "oldest_first": "Child sitemaps (numbered, by their sampled dates): oldest first; each "
    "child's URLs are dated by the midpoint of its sampled date and the next child's.",
    "newest_first": "Child sitemaps (numbered, by their sampled dates): newest first; each "
    "child's URLs are dated by the midpoint of its sampled date and the next child's.",
    "mixed": "Child sitemaps (numbered): series in both orders; each child's URLs are dated by "
    "the midpoint of its sampled date and the next child's in its series.",
    "unknown": "Child sitemaps (numbered): no order in their sampled dates; each child's URLs "
    "keep its sampled date.",
}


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
        (
            "| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by "
            "| Site index only | Archive only | Both |"
        ),
        "|---|---|---|---|---|---|---|---|",
    ]
    rows = [(str(y), b) for y, b in sorted(s.years.items())] + [("undated", s.undated)]
    if s.child_order is not None:
        lines[-2:-2] = [_CHILD_ORDER[s.child_order], ""]
    for label, b in rows:
        sampled = f"{b.sampled_opinion}/{b.sampled}" if b.sampled or b.opinion is None else ""
        basis = []
        if b.sitemap_dated:
            basis.append(f"{b.sitemap_dated:,} sitemap")
        if b.child_dated:
            basis.append(f"~{b.child_dated:,} child sample")
        if b.capture_dated:
            basis.append(f"~{b.capture_dated:,} first capture")
        lines.append(
            f"| {label} | {_cell(b.urls, b.urls_estimate)} "
            f"| {_cell(b.opinion, b.opinion_estimate)} | {sampled} | {'; '.join(basis)} "
            f"| {' | '.join(_method_cells([b])[:3])} |"
        )
    lines.append("")
    return lines


_INTRO = """# Archive depth

Opinion-type article URLs per year, found by discovery method(s) {methods}, from {since} to {until}. Generated {generated} by `semval depth`; the counts are in `{json_path}`, and `semval depth --report-only {json_path}` regenerates this page from them.

How to read the numbers:

- **All URLs**: distinct article URLs (by canonical URL) the source's sitemaps (and day listings, paginated listings, archives) list with a date in that year. News URLs are counted here, never fetched for the pool.
- **Opinion URLs**: those whose URL path passes the source's `include` and `genre_rules`.
- **`~n` is an estimate.** Either the source has more than {max_sitemaps} dated sitemaps of one series in a year, so an evenly spread sample of them was read and the counts scaled up; or its URLs do not name the section (opaque URLs, or no URL classified as opinion that year), so up to {sample} pages that year were fetched, judged by the source's adapter, and the opinion count is the year's URLs times the opinion share (the *Sampled* column, opinion/judged).
- **`?`**: an estimate was needed, but no sampled page could be judged.
{listing}{paged}- **Dated by**: a URL with no date of its own takes the period its archive sitemap is named for (date kind `sitemap`; for example `sitemap-articles-2009-03-05.xml` or `?yyyy=2009&mm=03`), counted as exact. A URL in a child sitemap with no dates at all takes the date of one article fetched from that child (date kind `sampled_child`): its year is an estimate, marked `~`. In a numbered series of children (`post-sitemap1.xml`, `post-sitemap2.xml`, ...), whose order (oldest or newest first, shown per source) the sampled dates tell, a child's URLs take the midpoint between its sampled date and the next child's (the last child: its neighbour's span again, up to the window end), since the sampled article is the child's first. That date is recorded on the child's URLs in the URL index (never over a better date), so the pool plan can pick them as candidates; it stays approximate, and the plan shows the share of each source-year's candidates dated this way. Any page fetched (now or earlier, by depth or the pool) puts its URL in the year of its own date.
- **Archive URLs** (when an archive method ran): the URLs the Wayback Machine (`wayback`) and Common Crawl (`commoncrawl`) capture indexes hold under the source's `archive_prefixes`, which pass its `include`/`exclude` rules; `n/a` means the source has no archive prefixes; **robots**, **challenge** or **transient** mean the archive host refused or stayed overloaded, so a later run resumes; **error** means some of its queries failed (or Common Crawl's crawl list could not be read), so the count is incomplete. Common Crawl is asked for {cc_crawls} crawl(s) per year, so it adds URLs Wayback missed rather than covering everything.
- **first capture**: a URL that only an archive found, with no date in its URL path, is dated by its earliest capture in either archive (date kind `first_capture`). That is an upper bound on its publication date, usually within days for news, so its year is an estimate, marked `~`. A date from a sitemap, a day or paged listing, the URL path or the page itself always wins over it.
- **undated**: URLs with no publication date in the sitemap or the URL path (a sitemap `lastmod` is not a publication date). They are in no year.
- **partial paywall**: the source's articles are partly paywalled. Its URLs are counted; any page it serves as not free is skipped. The *free access* columns leave these sources out.
- **no sitemap**: no usable sitemap, so not measured by this method.
- **Method comparison**: opinion URLs found by the site's own index only (*site index only*: its sitemaps, day listings and/or paginated listings; the JSON key is `sitemap`), by the archives only (*archive only*: wayback and/or commoncrawl) or by both. *Archive gain* is the archive-only count, and that count as a share of the URLs the site index found (site index only + both); `n/a` when the site index found none. It is over the sources an archive method answered (status ok for at least one archive method): **not measured** when it answered none of a country's sources, **partly measured (k of n sources)** when it answered some, the gain then being over those k only. The note under the table names why the others were not answered. `~` marks an estimate (a scaled or sampled count; the split is scaled the same way). `{missing}` means the JSON predates the comparison. A split scaled from a sample of more than a few thousand URLs is marked `~` too, even where the count itself is exact. The methods of a URL are all those the URL index has recorded, including earlier runs.
- **Expected loss**: the share of a source's fetched opinion-URL pages that never reach the pool (not free, gone, challenge, robots, parse error, too short, wrong genre, duplicate text; transient failures are not counted). It comes from the pages already fetched (parse checks, samples, child dating). With fewer than {min_pages} such pages the country's median is used (*country median*); with no data at all, {assumed:.0%} (*assumed*).
- **Thin country-years**: *expected fetchable* = for the free sources, opinion URLs times (1 - expected loss), summed; estimates at face value, undated URLs never. Under {threshold} is thin. A country-year at the edge of a partial window, or in a country with no measured source, can look thin for that reason alone. Partial-paywall sources are shown but not counted, since they are not yet approved for the pool; the *with partial-paywall sources* figure shows what they would add.
"""


_LISTING_LEGEND = """- **Listing**: for a source whose hand-written adapter has a day listing (one page per day), {days} day pages per year, evenly spread, are read; each URL on them is dated by the date in its URL path if it has one, else by its listing day (date kind `listing`, below a date in the URL path, above a sitemap's period); a page whose URLs are all dated more than a day away from the day asked for is another day's listing (a redirect) and counts 0. The year's counts are scaled by the days in the year (up to the end of the window) over the days read, marked `~` when fewer days were read. A day with no listing (404) counts 0; three failed day pages in a row stop the source's listing (**error**); the year it stopped in is then not scaled (*YYYY unscaled* in the cell): its listing URLs count once each, a floor rather than an estimate of the year, and later years are not read. The cell gives the distinct URLs found and the days read; `n/a`: the adapter has no day listing. A URL found by a sitemap and a listing counts once.
"""


_PAGED_LEGEND = """- **Paged listing**: for a source whose hand-written adapter has a paginated section listing (page 1 newest, the last page oldest), the last page is found (pages 1, 2, 4, 8, ... then bisection; or the first page wholly older than the window), then the pages holding each year by binary search on page dates (a page's date is the median date of its items); {pages} pages per year, evenly spread over the year's range, are read. Each URL on them is dated by the date in its URL path if it has one, else by the date the listing shows (date kind `listing`). The year's counts are scaled by the pages in the year's range over the pages read, marked `~` when fewer were read. A URL with no date at all is counted undated (*N undated* in the cell). Three failed pages in a row stop the source's paged listing (**error**); a year cut short is not scaled (*YYYY unscaled*), a floor rather than an estimate. The cell gives the distinct URLs found and the pages read (searches included); `n/a`: the adapter has no paginated listing. A URL found by several methods counts once.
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
            cc_crawls=report.cc_crawls_per_year or "no",
            listing=(
                _LISTING_LEGEND.format(days=report.listing_days_per_year)
                if report.listing_days_per_year
                else ""
            ),
            paged=(
                _PAGED_LEGEND.format(pages=report.paged_pages_per_year)
                if report.paged_pages_per_year
                else ""
            ),
            missing=_MISSING,
            min_pages=MIN_LOSS_PAGES,
            assumed=ASSUMED_LOSS,
            threshold=THIN_THRESHOLD,
        ),
        "## Totals by country and year",
        "",
        *_country_table(report),
        "",
        "## Method comparison",
        "",
        "Opinion URLs by the methods that found them, all open and partial-paywall sources.",
        "",
        *_method_table(report),
        "",
        *_archive_note(report),
        "## Thin country-years",
        "",
        *_thin_section(report),
        "## Sources",
        "",
        *_sources_table(report),
        "",
    ]
    for s in report.sources:
        lines += _source_section(s)
    return "\n".join(lines).rstrip() + "\n"
