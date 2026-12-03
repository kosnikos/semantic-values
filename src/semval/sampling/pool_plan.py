"""The pool plan: per country-year targets, sources, months, pages and hours. Counts only,
no fetches (see ``semval.sampling.pool`` for the rules).

A candidate's year and month are its page date, else its discovery date. Some discovery dates
are approximate (``APPROX_KINDS``): a ``sampled_child`` date is the date of one article of the
URL's child sitemap, a ``first_capture`` date an upper bound. They are used to pick candidates
(a child's URLs all fall in its dating article's month), and each source-year counts them
(``approx``); the page's own date decides the year once it is fetched (see
``semval.sampling.pool_collect``)."""

import hashlib
import math
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ConfigDict

from semval.sampling.adapters.base import Genre
from semval.sampling.depth import (
    ASSUMED_LOSS,
    PARTIAL_PAYWALL,
    THIN_THRESHOLD,
    Bucket,
    DepthReport,
    UrlRules,
    host_groups,
)
from semval.sampling.fetch import MIN_DELAY_FLOOR_S
from semval.sampling.index import (
    MAX_ARCHIVE_TRIES,
    MAX_TRANSIENT_ATTEMPTS,
    FetchStatus,
    UrlIndex,
    UrlRecord,
)
from semval.sources import USABLE_ACCESS, Source, is_open

__all__ = [
    "DEFAULT_PLAN",
    "DEFAULT_POOL_DIR",
    "POOL_NAME",
    "CountryYearPlan",
    "GroupPlan",
    "PoolPlan",
    "SourceYearPlan",
    "is_approx",
    "is_candidate",
    "is_fetchable",
    "is_held",
    "is_pool_source",
    "is_reparse",
    "load_plan",
    "newest_depth",
    "plan_pool",
    "render_plan",
    "write_plan",
]

DEFAULT_POOL_DIR = Path("data/pool")
DEFAULT_PLAN = DEFAULT_POOL_DIR / "plan.json"
POOL_NAME = "pool-v0"
MONTHS = tuple(range(1, 13))
OPINION_GENRES = frozenset(str(g) for g in Genre)  # the pool's genres: all of Genre
ARCHIVE_SHARE = 0.1  # pages assumed gone and fetched from the archive (the hours margin)
ARCHIVE_REQUESTS = 2  # an archived fallback: one lookup, one capture, on the archive host
APPROX_KINDS = frozenset({"sampled_child", "first_capture"})  # discovery dates that are estimates

K = TypeVar("K", int, str)


# -- the plan (committed: counts only) --------------------------------------------------------


class SourceYearPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected: float  # opinion URLs (depth) less expected losses
    loss: float
    yield_rate: float  # usable pages per page fetched: (1 - loss) x opinion share (opaque)
    candidates: int  # index URLs dated in the year that may still give a pool article
    approx: int = 0  # of which dated only approximately (APPROX_KINDS, no page date yet)
    held: int  # of which already in the pool (no request)
    target: int
    max_share: float | None = None  # the source's own cap, where it is below the global one
    months: dict[int, int]  # month -> target (months with none left out)
    pages: int  # pages expected to be fetched: (target - held) / yield_rate


class CountryYearPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    country: str
    year: int
    expected: float
    target: int
    uncapped: int  # what would be planned with no share cap (target <= uncapped)
    cap_exempt: bool = False  # thin and --cap-exempt-thin: no share cap applied
    thin: bool
    sources: dict[str, SourceYearPlan]

    @property
    def forgone(self) -> int:
        """Articles the share cap costs this country-year."""
        return self.uncapped - self.target


class GroupPlan(BaseModel):
    """One worker: sources sharing a host, fetched one request at a time."""

    model_config = ConfigDict(extra="forbid")

    sources: list[str]
    pages: int
    seconds: float


class PoolPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    generated: date
    depth: str | None  # the depth JSON the counts come from
    countries: list[str]
    since: int
    until: int
    per_year: int
    max_source_share: float
    include_partial_paywall: bool
    cap_exempt_thin: bool = False  # thin country-years (expected < threshold) had no share cap
    thin_threshold: int = THIN_THRESHOLD
    delays: dict[str, float]  # per source: the effective per-host delay assumed
    years: list[CountryYearPlan]
    groups: list[GroupPlan]
    pages: int
    archive_seconds: float  # the margin for archived fallbacks (one archive host)
    hours: float  # the slowest group, plus the archive margin


def write_plan(plan: PoolPlan, path: Path = DEFAULT_PLAN) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(plan.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return path


def load_plan(path: Path) -> PoolPlan:
    return PoolPlan.model_validate_json(Path(path).read_text(encoding="utf-8"))


def newest_depth(depth_dir: Path) -> Path:
    """The most recently written depth JSON in ``depth_dir``."""
    found = sorted(Path(depth_dir).glob("*.json"), key=lambda p: (p.stat().st_mtime, p.name))
    if not found:
        raise FileNotFoundError(f"no depth JSON in {depth_dir}")
    return found[-1]


# -- allocation -------------------------------------------------------------------------------


def _allocate(total: int, weights: Mapping[K, float], caps: Mapping[K, int]) -> dict[K, int]:
    """Split ``total`` in proportion to ``weights``, none above its cap: what a capped key
    cannot take goes to the others (an exact water-fill, then rounded by largest remainder,
    ties broken by a stable hash of the key, so no key, such as January, is always favoured).
    The sum is below ``total`` only when every key is full."""
    keys = [k for k in weights if weights[k] > 0 and caps[k] > 0]
    fixed: dict[K, float] = {}
    share: dict[K, float] = {}
    while True:
        free = [k for k in keys if k not in fixed]
        rest = total - sum(fixed.values())
        weight = sum(weights[k] for k in free)
        share = {k: rest * weights[k] / weight for k in free} if weight > 0 else {}
        over = [k for k in free if share[k] >= caps[k]]
        if not over:
            break
        fixed.update({k: float(caps[k]) for k in over})
    real = {**share, **fixed}
    out = {k: 0 for k in weights}
    out.update({k: math.floor(v + 1e-9) for k, v in real.items()})
    left = min(total, sum(caps[k] for k in keys)) - sum(out.values())
    by_remainder = sorted(keys, key=lambda k: (-round(real.get(k, 0.0) - out[k], 9), _tie(k)))
    for k in by_remainder:
        if left <= 0:
            break
        if out[k] < caps[k]:
            out[k] += 1
            left -= 1
    return out


def _tie(key: object) -> bytes:
    return hashlib.blake2b(str(key).encode("utf-8"), digest_size=8).digest()


# -- candidates (shared by plan and collection) -----------------------------------------------


def is_held(row: UrlRecord) -> bool:
    """Already a pool article: OK, opinion-type, with a document."""
    return (
        row.status is FetchStatus.OK
        and row.genre in OPINION_GENRES
        and row.doc_id is not None
        and row.text_sha256 is not None
    )


def is_reparse(row: UrlRecord) -> bool:
    """A held page reset to PENDING (``semval index reset --include-ok``): it keeps its document
    id and text hash until the pool parses it again from the HTTP cache, into the same
    document. The pool treats it as held: first in its month, no try spent."""
    return (
        row.status is FetchStatus.PENDING
        and row.genre in OPINION_GENRES
        and row.doc_id is not None
        and row.text_sha256 is not None
    )


def is_fetchable(row: UrlRecord) -> bool:
    """May still give a pool article: never fetched, transient under the limit, an OK page
    not judged non-opinion (read again from the cache), or a gone page with an archive
    attempt due."""
    match row.status:
        case FetchStatus.PENDING:
            return True
        case FetchStatus.TRANSIENT:
            return row.attempts < MAX_TRANSIENT_ATTEMPTS
        case FetchStatus.OK:
            return row.genre is None or row.genre in OPINION_GENRES
        case FetchStatus.GONE:
            tries = row.archive_tries
            return not row.archived and tries is not None and tries < MAX_ARCHIVE_TRIES
    return False


def is_candidate(row: UrlRecord, rules: UrlRules, opaque: bool) -> bool:
    """An opinion URL by the URL rules (any article URL of an opaque source, or a
    ``genre_from_page`` URL: its genre is judged after the fetch) that is held or may still be
    fetched."""
    candidate, opinion = rules.classify(row.url)
    if not (candidate if opaque else opinion is True or rules.from_page(row.url)):
        return False
    return is_held(row) or is_fetchable(row)


def is_approx(row: UrlRecord) -> bool:
    """Is the row's pool day an estimate (no page date; an approximate discovery date)?"""
    return row.page_date is None and row.date_kind in APPROX_KINDS


def pool_day(row: UrlRecord) -> date:
    day = row.page_date or row.date
    assert day is not None  # dated_urls returns dated URLs only
    return day


def is_pool_source(src: Source, include_partial_paywall: bool) -> bool:
    """Open, with a crawl block, and free; or a partial paywall, when the run includes those
    or the source has its own exception (``pool_partial_paywall``)."""
    paywalled = include_partial_paywall or src.pool_partial_paywall
    allowed = USABLE_ACCESS | ({PARTIAL_PAYWALL} if paywalled else set())
    return is_open(src) and src.access in allowed and src.crawl is not None


# -- plan -------------------------------------------------------------------------------------


def _yield(src: Source, bucket: Bucket, loss: float) -> float:
    assert src.crawl is not None
    share = 1.0
    if src.crawl.opaque_urls and bucket.sampled:
        share = bucket.sampled_opinion / bucket.sampled
    return (1 - loss) * share


def _delay(src: Source, delays: Mapping[str, float]) -> float:
    assert src.crawl is not None
    return max(MIN_DELAY_FLOOR_S, src.crawl.min_delay_s or 0.0, delays.get(src.id, 0.0))


def plan_pool(
    report: DepthReport,
    registry: Sequence[Source],
    index: UrlIndex,
    *,
    countries: Sequence[str],
    since: int,
    until: int,
    per_year: int = 300,
    max_source_share: float = 0.4,
    include_partial_paywall: bool = False,
    cap_exempt_thin: bool = False,
    delays: Mapping[str, float] | None = None,
    depth_path: str | None = None,
    generated: date | None = None,
) -> PoolPlan:
    """The pool plan (see the module docstring). ``delays``: known robots Crawl-delays per
    source id; otherwise the source's ``min_delay_s`` or the 5 s floor. ``cap_exempt_thin``:
    no global share cap for a country-year whose expected count is under ``THIN_THRESHOLD``
    (a source's own ``max_pool_share`` still holds). No request is made."""
    delays = delays or {}
    by_id = {s.id: s for s in registry}
    used: list[Source] = []
    for entry in report.sources:
        src = by_id.get(entry.id)
        if entry.status != "ok" or entry.country not in countries or src is None:
            continue
        if is_pool_source(src, include_partial_paywall):
            used.append(src)
    depth = {s.id: s for s in report.sources}
    counts: dict[str, dict[int, Counter[int]]] = {}  # source -> year -> month -> candidates
    held: dict[str, dict[int, Counter[int]]] = {}  # source -> year -> month -> held
    approx: dict[str, Counter[int]] = {}  # source -> year -> approximately dated candidates
    for src in used:
        assert src.crawl is not None
        rules, opaque = UrlRules(src.crawl), src.crawl.opaque_urls
        counts[src.id], held[src.id], approx[src.id] = {}, {}, Counter()
        for row in index.dated_urls(src.id, date(since, 1, 1), date(until, 12, 31)):
            if is_candidate(row, rules, opaque):
                day = pool_day(row)
                counts[src.id].setdefault(day.year, Counter())[day.month] += 1
                held[src.id].setdefault(day.year, Counter())[day.month] += is_held(
                    row
                ) or is_reparse(row)
                approx[src.id][day.year] += is_approx(row)

    years: list[CountryYearPlan] = []
    for country in countries:
        for year in range(since, until + 1):
            years.append(_plan_country_year(
                country, year, [s for s in used if s.country == country], depth, counts, held,
                approx, per_year, max_source_share, cap_exempt_thin,
            ))  # fmt: skip
    planned = [s for s in used if any(s.id in cy.sources for cy in years)]
    pages: Counter[str] = Counter()
    for cy in years:
        for sid, sy in cy.sources.items():
            pages[sid] += sy.pages
    source_delays = {s.id: _delay(s, delays) for s in planned}
    # an archive-only source's pages are all fetched from the archive host, not its own
    gone = {s.id for s in planned if s.crawl is not None and s.crawl.archive_only}
    groups = [
        GroupPlan(
            sources=[s.id for s in g],
            pages=sum(pages[s.id] for s in g),
            seconds=sum(pages[s.id] * source_delays[s.id] for s in g if s.id not in gone),
        )
        for g in host_groups(planned)
    ]
    total = sum(pages.values())
    archived = sum(pages[sid] for sid in gone)
    archive_pages = math.ceil(ARCHIVE_SHARE * (total - archived)) + archived
    archive_s = archive_pages * ARCHIVE_REQUESTS * MIN_DELAY_FLOOR_S
    slowest = max((g.seconds for g in groups), default=0.0)
    return PoolPlan(
        generated=generated or date.today(), depth=depth_path, countries=list(countries),
        since=since, until=until, per_year=per_year, max_source_share=max_source_share,
        include_partial_paywall=include_partial_paywall, cap_exempt_thin=cap_exempt_thin,
        delays=source_delays, years=years,
        groups=groups, pages=total, archive_seconds=archive_s,
        hours=round((slowest + archive_s) / 3600, 2),
    )  # fmt: skip


def _month_supply(per_month: Counter[int], held: Counter[int], y: float) -> dict[int, int]:
    """Articles each month can give: held candidates at 1, fetchable ones at the yield."""
    weights = {m: held[m] + (per_month[m] - held[m]) * y for m in MONTHS}
    usable = math.floor(sum(weights.values()) + 1e-9)
    return _allocate(usable, weights, dict.fromkeys(MONTHS, usable))


def _capped(
    target: int, expected: Mapping[str, float], base: Mapping[str, int], share: Mapping[str, float]
) -> dict[str, int]:
    """The allocation in which no source is above its ``share`` of what is planned: re-allocate
    with ``cap = floor(share x planned)`` until ``planned`` stops changing (it only falls, so
    this ends; with fewer than ``1 / share`` sources it ends at 0)."""
    planned = target
    while True:
        alloc = _allocate(target, expected, {
            k: min(v, math.floor(share[k] * planned + 1e-9)) for k, v in base.items()
        })  # fmt: skip
        new = sum(alloc.values())
        if new >= planned:
            return alloc
        planned = new


def _plan_country_year(
    country: str,
    year: int,
    sources: list[Source],
    depth: Mapping,
    counts: Mapping[str, Mapping[int, Counter[int]]],
    held: Mapping[str, Mapping[int, Counter[int]]],
    approx: Mapping[str, Counter[int]],
    per_year: int,
    max_source_share: float,
    cap_exempt_thin: bool,
) -> CountryYearPlan:
    expected: dict[str, float] = {}
    yields: dict[str, float] = {}
    losses: dict[str, float] = {}
    month_caps: dict[str, dict[int, int]] = {}
    for src in sources:
        entry = depth[src.id]
        bucket = entry.years.get(year)
        if bucket is None or not bucket.opinion:
            continue
        loss = entry.loss.rate if entry.loss is not None else ASSUMED_LOSS
        losses[src.id], yields[src.id] = loss, _yield(src, bucket, loss)
        expected[src.id] = bucket.opinion * (1 - loss)
        month_caps[src.id] = _month_supply(
            counts[src.id].get(year, Counter()), held[src.id].get(year, Counter()), yields[src.id]
        )
    total_expected = sum(expected.values())
    target = min(per_year, math.floor(total_expected + 1e-9))
    base = {
        sid: min(math.floor(e + 1e-9), sum(month_caps[sid].values())) for sid, e in expected.items()
    }
    free = _allocate(target, expected, base)
    exempt = cap_exempt_thin and total_expected < THIN_THRESHOLD
    own = {
        s.id: s.crawl.max_pool_share for s in sources
        if s.id in expected and s.crawl is not None and s.crawl.max_pool_share is not None
    }  # fmt: skip
    # a thin-year exemption lifts the global cap only; a source's own cap always holds
    shares = {sid: min(own.get(sid, 1.0), 1.0 if exempt else max_source_share) for sid in expected}
    alloc = _capped(target, expected, base, shares)
    plans: dict[str, SourceYearPlan] = {}
    for sid, n in alloc.items():
        months = _allocate(n, dict.fromkeys(MONTHS, 1.0), month_caps[sid])
        n_held = sum(held[sid].get(year, Counter()).values())
        have = min(n_held, n)
        y = yields[sid]
        plans[sid] = SourceYearPlan(
            expected=round(expected[sid], 2), loss=losses[sid], yield_rate=round(y, 4),
            candidates=sum(counts[sid].get(year, Counter()).values()),
            approx=approx[sid][year], held=n_held,
            target=n, max_share=own[sid] if own.get(sid, 1.0) < max_source_share else None,
            months={m: k for m, k in months.items() if k},
            pages=math.ceil((n - have) / y - 1e-9) if n > have and y > 0 else 0,
        )  # fmt: skip
    planned = sum(alloc.values())
    return CountryYearPlan(
        country=country, year=year, expected=round(total_expected, 2), target=planned,
        uncapped=sum(free.values()), cap_exempt=exempt, thin=planned < THIN_THRESHOLD,
        sources=plans,
    )  # fmt: skip


def _cap_cell(s: SourceYearPlan) -> str:
    return f" [cap {s.max_share:.0%}]" if s.max_share is not None else ""


def render_plan(plan: PoolPlan) -> str:
    """A compact text table: per country-year, then the totals."""
    lines = [(f"{'country-year':<14}{'target':>7}{'expected':>10}{'forgone':>9}  thin  "
             "sources (target/pages, ~share of candidates dated approximately)")]  # fmt: skip
    for cy in plan.years:
        srcs = ", ".join(f"{sid} {s.target}/{s.pages}{_approx_cell(s)}{_cap_cell(s)}"
                         for sid, s in cy.sources.items() if s.target)  # fmt: skip
        thin = ("THIN" if cy.thin else "") + ("*" if cy.cap_exempt else "")
        lines.append(f"{cy.country} {cy.year:<9}{cy.target:>7}{cy.expected:>10.0f}"
                     f"{cy.forgone:>9}  {thin:<5} {srcs or '-'}")  # fmt: skip
    lines.append("")
    by_country: dict[str, Counter[str]] = {}
    pages: Counter[str] = Counter()
    for cy in plan.years:
        for sid, s in cy.sources.items():
            by_country.setdefault(cy.country, Counter())[sid] += s.target
            pages[sid] += s.pages
    for country, per_source in by_country.items():
        total = sum(per_source.values()) or 1
        for sid, n in per_source.most_common():
            lines.append(f"{country} {sid}: target {n} ({n / total:.0%} of {country}), "
                         f"pages {pages[sid]}, delay {plan.delays.get(sid, 0):.0f} s")  # fmt: skip
    targets = sum(cy.target for cy in plan.years)
    forgone = sum(cy.forgone for cy in plan.years)
    exempt = "on (* = no cap)" if plan.cap_exempt_thin else "off"
    lines.append(f"share cap {plan.max_source_share:.0%} (a source's own lower cap, shown as "
                 f"[cap n%], also holds in thin years): forgoes {forgone} articles in all "
                 f"(planned {targets} vs {targets + forgone} uncapped); "
                 f"thin-year exemption {exempt}")  # fmt: skip
    candidates = sum(s.candidates for cy in plan.years for s in cy.sources.values())
    approx = sum(s.approx for cy in plan.years for s in cy.sources.values())
    if approx:
        lines.append(f"approximate dates: {approx} of {candidates} candidates "
                     f"({approx / candidates:.0%}) are dated only by their child sitemap's "
                     "sampled article (sampled_child) or their first archive capture; they are "
                     "used to pick candidates, while each page's own date decides its year "
                     "(a page of another year counts there, and this year draws another)")  # fmt: skip
    thin = sum(cy.thin for cy in plan.years)
    lines.append(f"total: target {targets}, pages {plan.pages}, thin country-years {thin}, "
                 f"workers {len(plan.groups)}, hours {plan.hours:.1f} "
                 f"(archive margin {plan.archive_seconds / 3600:.1f} h)")  # fmt: skip
    return "\n".join(lines)


def _approx_cell(s: SourceYearPlan) -> str:
    """`` ~N%``: the share of the source-year's candidates dated only approximately."""
    if not s.approx or not s.candidates:
        return ""
    return f" ~{s.approx / s.candidates:.0%}"
