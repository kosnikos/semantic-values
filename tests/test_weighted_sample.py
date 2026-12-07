import collections
from pathlib import Path

import pytest

from semval.sampling.sample import doc_text_path, write_manifest
from semval.sampling.weighted_sample import Allocation, allocate, check_texts, draw
from semval.sampling.weights import PoolView, SchemeName, Weights, WeightsSetup, build_scheme
from weighting_fixtures import pool, registry

KEY = "GB:2010"
MIX = {"national_daily": 0.55, "commentary": 0.20, "culture_magazine": 0.15, "regional_other": 0.10}


def weights(shares: dict[str, float], group_of: dict[str, str] | None = None) -> Weights:
    return Weights(
        scheme="t",
        setup="t",
        params={},
        pool="pool-test",
        shares={KEY: shares},
        group_of=group_of or {},
        target_mix=MIX if group_of else {},
    )


def run(shares, counts, group_of=None, n=50, cap=0.4, threshold=0.15) -> Allocation:
    view = PoolView.from_manifest(pool(counts))
    return allocate(weights(shares, group_of), view, n, cap, threshold)


def test_counts_sum_to_n_and_respect_availability():
    a = run({"a": 0.5, "b": 0.3, "c": 0.2}, {"a": 100, "b": 100, "c": 3}, cap=1.0)
    c = a.counts[KEY]
    assert sum(c.values()) == 50
    assert c["c"] == 3
    assert KEY not in a.short


def test_hard_cap_leaves_year_short():
    a = run({"a": 0.5, "b": 0.5}, {"a": 100, "b": 100})
    assert a.counts[KEY] == {"a": 20, "b": 20}
    assert a.short[KEY] == 10
    assert any("short by 10" in n for n in a.notes[KEY])


def test_equal_water_filling_tiny_source():
    groups = {"t": "commentary", "x": "commentary", "y": "commentary", "nd": "national_daily"}
    # The commentary group's target is 21 of 50, split equally: 7 each.
    shares = {"t": 0.14, "x": 0.14, "y": 0.14, "nd": 0.58}
    a = run(shares, {"t": 1, "x": 100, "y": 100, "nd": 100}, groups, cap=0.6)
    c = a.counts[KEY]
    assert c["t"] == 1
    assert c["x"] == 10
    assert c["y"] == 10
    assert c["nd"] == 29


def test_spill_same_group_first():
    groups = {"a": "national_daily", "b": "national_daily", "c": "commentary"}
    a = run({"a": 0.7, "b": 0.1, "c": 0.2}, {"a": 100, "b": 100, "c": 100}, groups)
    c = a.counts[KEY]
    assert c["a"] == 20  # capped from 35
    assert c["b"] == 20  # took a's 15 excess first (5 + 15)
    assert c["c"] == 10


def test_mix_limited_flag_at_threshold():
    groups = {"a": "national_daily", "c": "commentary"}
    setup = {"attribute": "category", "shares": {"national_daily": 0.5, "commentary": 0.5}}
    view_counts = {"a": 100, "c": 100}

    def realised(nd: int) -> Allocation:
        w = Weights(
            scheme="t",
            setup="t",
            params=setup,
            pool="p",
            shares={KEY: {"a": nd / 100, "c": 1 - nd / 100}},
            group_of=groups,
            target_mix=setup["shares"],
        )
        return allocate(w, PoolView.from_manifest(pool(view_counts)), 100, 1.0, 0.15)

    assert KEY not in realised(64).mix_limited
    assert KEY in realised(65).mix_limited  # 0.65 - 0.50 = 0.15: at the threshold is flagged


def test_largest_remainder_ties_by_source_id():
    a = run({"b": 0.5, "a": 0.5}, {"a": 100, "b": 100}, n=3, cap=1.0)
    assert a.counts[KEY] == {"a": 2, "b": 1}


def _sample(seed: int, counts=None):
    counts = counts or {"a": 120, "b": 120}
    manifest = pool(counts)
    view = PoolView.from_manifest(manifest)
    alloc = run({"a": 0.5, "b": 0.5}, counts, cap=1.0, n=48)
    return draw(alloc, view, seed, "s", manifest)


def test_same_seed_same_sample(tmp_path: Path):
    p1 = write_manifest(_sample(7), tmp_path / "one")
    p2 = write_manifest(_sample(7), tmp_path / "two")
    assert p1.read_bytes() == p2.read_bytes()


def test_other_seed_differs():
    assert [d.id for d in _sample(7).documents] != [d.id for d in _sample(8).documents]


def test_months_spread():
    s = _sample(3)
    months = collections.Counter(d.date.month for d in s.documents if d.source_id == "a")
    assert sum(months.values()) == 24
    assert set(months.values()) == {2}


def test_months_spread_with_a_thin_month():
    manifest = pool({"a": 23}, months=12)  # months 1..11 get 2 documents, month 12 gets 1
    view = PoolView.from_manifest(manifest)
    alloc = allocate(weights({"a": 1.0}), view, 20, 1.0, 0.15)
    months = collections.Counter(
        d.date.month for d in draw(alloc, view, 1, "s", manifest).documents
    )
    assert sum(months.values()) == 20
    assert max(months.values()) - min(months.values()) <= 1


def test_draw_manifest_fields():
    s = _sample(1)
    assert s.per_country == 0
    assert s.requests == 0
    assert s.stats == {KEY: {"a": 24, "b": 24}}
    keys = [(d.country, d.date.year, d.source_id, d.id) for d in s.documents]
    assert keys == sorted(keys)


def test_check_texts_lists_missing(tmp_path: Path):
    s = _sample(1)
    first, *rest = s.documents
    for d in rest:
        path = doc_text_path(tmp_path, d.id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")
    assert check_texts(s, tmp_path) == [first.id]


def test_group_mix_end_to_end_flags_missing_category():
    cats = {"nd": "national_daily", "co": "commentary"}
    view = PoolView.from_manifest(pool({"nd": 7, "co": 200}))
    setup = WeightsSetup(
        name="m", scheme=SchemeName.GROUP_MIX, params={"attribute": "category", "shares": MIX}
    )
    w = build_scheme(setup).assign_weights(view, registry(cats))
    a = allocate(w, view, 50, 0.4, 0.15)
    assert a.counts[KEY]["nd"] == 7
    assert a.short[KEY] == 23  # co is capped at 20
    assert KEY in a.mix_limited
    assert a.target_mix[KEY]["culture_magazine"] == pytest.approx(0.15)
