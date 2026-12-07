"""The weighted tagging sample: whole counts from weights, then a seeded draw.

``allocate`` turns a ``Weights`` object into article counts per source and country-year. It
never asks a source for more than it has or more than the per-source cap (a hard cap: a year
comes up short rather than relaxing it). A clipped source's excess goes first to its own
group's other sources, then to the other groups by their shares. It records each
country-year's realised mix and flags it ``mix_limited`` when a group is further than the
threshold from its target.

``draw`` picks the documents: per source-year, round-robin over the months, each month shuffled
by a string-seeded RNG, so the same inputs give the same sample on any platform.
"""

import math
import random
from collections import defaultdict
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from semval.sampling.sample import SampleManifest, doc_text_path
from semval.sampling.weights import CountryYear, PoolView, Weights, cy_key
from semval.units import Document

EPS = 1e-9
MAX_ROUNDS = 1000


class Allocation(BaseModel):
    """Counts per country-year (``"<country>:<year>"``) and source, with the realised mix."""

    model_config = ConfigDict(extra="forbid")

    n: int
    counts: dict[str, dict[str, int]]
    realised_mix: dict[str, dict[str, float]] = Field(default_factory=dict)
    target_mix: dict[str, dict[str, float]] = Field(default_factory=dict)
    mix_limited: list[str] = Field(default_factory=list)
    short: dict[str, int] = Field(default_factory=dict)
    notes: dict[str, list[str]] = Field(default_factory=dict)


def _spread(amount: float, among: list[str], share: dict[str, float], x: dict[str, float]) -> None:
    """Add ``amount`` to ``among`` by their shares (equally if all are zero)."""
    total = sum(share[s] for s in among)
    for s in among:
        x[s] += amount * (share[s] / total if total > EPS else 1 / len(among))


def _fill(
    share: dict[str, float], limit: dict[str, int], group: dict[str, str], n: int
) -> dict[str, float]:
    """Real-valued targets: ideal ``share * n``, clipped to limits, excess handed on."""
    x = {s: share[s] * n for s in share}
    for _ in range(MAX_ROUNDS):
        over = {s: x[s] - limit[s] for s in x if x[s] > limit[s] + EPS}
        if not over:
            break
        for s in over:
            x[s] = float(limit[s])
        free = sorted(s for s in x if x[s] < limit[s] - EPS)
        if not free:
            break
        excess_by_group: dict[str, float] = defaultdict(float)
        for s, e in over.items():
            excess_by_group[group[s]] += e
        leftover = 0.0
        for g, e in sorted(excess_by_group.items()):
            siblings = [s for s in free if group[s] == g]
            if siblings:
                _spread(e, siblings, share, x)
            else:
                leftover += e
        if leftover > EPS:
            _spread(leftover, free, share, x)
    return x


def _round(x: dict[str, float], limit: dict[str, int], total: int) -> dict[str, int]:
    """Largest remainder to ``total``, never above a limit; ties go to the smaller id."""
    counts = {s: min(math.floor(v + EPS), limit[s]) for s, v in x.items()}
    remaining = total - sum(counts.values())
    order = sorted(x, key=lambda s: (-(x[s] - math.floor(x[s] + EPS)), s))
    while remaining > 0:
        progressed = False
        for s in order:
            if remaining == 0:
                break
            if counts[s] < limit[s]:
                counts[s] += 1
                remaining -= 1
                progressed = True
        if not progressed:
            break
    return dict(sorted(counts.items()))


def allocate(
    w: Weights,
    pool: PoolView,
    n: int,
    max_source_share: float | None = None,
    mix_limited_threshold: float | None = None,
) -> Allocation:
    """Counts per source. The cap and threshold come from the weights unless overridden."""
    share_cap = w.max_source_share if max_source_share is None else max_source_share
    threshold = w.mix_limited_threshold if mix_limited_threshold is None else mix_limited_threshold
    cap = math.floor(share_cap * n + EPS)
    target_shares = w.target_mix
    alloc = Allocation(n=n, counts={})
    for key, share in sorted(w.shares.items()):
        country, year = key.split(":")
        available = pool.available((country, int(year)))
        share = {s: v for s, v in share.items() if available.get(s, 0) > 0}
        limit = {s: min(available[s], cap) for s in share}
        group = {s: w.group_of.get(s, s) for s in share}
        x = _fill(share, limit, group, n)
        counts = _round(x, limit, min(n, round(sum(x.values()))))
        alloc.counts[key] = counts
        notes = list(w.notes.get(key, []))
        got = sum(counts.values())
        if got < n:
            alloc.short[key] = n - got
            notes.append(f"short by {n - got}")
        if target_shares and got:
            realised: dict[str, float] = defaultdict(float)
            for s, c in counts.items():
                realised[group[s]] += c / got
            alloc.realised_mix[key] = {g: realised.get(g, 0.0) for g in target_shares}
            alloc.target_mix[key] = dict(target_shares)
            if any(
                abs(realised.get(g, 0.0) - t) >= threshold - EPS for g, t in target_shares.items()
            ):
                alloc.mix_limited.append(key)
        if notes:
            alloc.notes[key] = notes
    return alloc


def _pick(docs: list[Document], k: int, rng: random.Random) -> list[Document]:
    """``k`` documents round-robin over the months, from a seed-chosen month."""
    by_month: dict[int, list[Document]] = defaultdict(list)
    for d in sorted(docs, key=lambda d: d.id):
        by_month[d.date.month].append(d)  # type: ignore[union-attr]
    for month in sorted(by_month):
        rng.shuffle(by_month[month])
    start = rng.randrange(12)
    months = [m for m in ((start + i) % 12 + 1 for i in range(12)) if by_month.get(m)]
    picked: list[Document] = []
    while len(picked) < k and months:
        for m in list(months):
            if len(picked) == k:
                break
            picked.append(by_month[m].pop())
            if not by_month[m]:
                months.remove(m)
    return picked


def draw(
    alloc: Allocation, pool: PoolView, seed: int, name: str, pool_manifest: SampleManifest
) -> SampleManifest:
    documents: list[Document] = []
    for key, counts in sorted(alloc.counts.items()):
        country, year = key.split(":")
        cy: CountryYear = (country, int(year))
        for sid, k in sorted(counts.items()):
            if k:
                rng = random.Random(f"{seed}:{cy_key(cy)}:{sid}")
                documents.extend(_pick(pool.documents(cy, sid), k, rng))
    documents.sort(key=lambda d: (d.country, d.date.year, d.source_id, d.id))  # type: ignore[union-attr]
    return SampleManifest(
        name=name,
        since=pool_manifest.since,
        until=pool_manifest.until,
        per_country=0,
        requests=0,
        stats={k: dict(v) for k, v in alloc.counts.items()},
        documents=documents,
    )


def check_texts(sample: SampleManifest, raw_dir: Path) -> list[str]:
    """Ids of drawn documents whose text is not in the raw store."""
    return [d.id for d in sample.documents if not doc_text_path(raw_dir, d.id).exists()]
