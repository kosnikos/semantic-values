from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from semval.sampling.weights import (
    PoolView,
    SchemeName,
    Weights,
    WeightsSetup,
    build_scheme,
    load_weights,
    load_weights_setup,
    register_scheme,
    save_weights,
)
from weighting_fixtures import pool, registry

MIX = {
    "national_daily": 0.55,
    "commentary": 0.20,
    "culture_magazine": 0.15,
    "regional_other": 0.10,
}
CATS = {
    "nd-a": "national_daily",
    "nd-b": "national_daily",
    "co-a": "commentary",
    "cm-a": "culture_magazine",
    "ro-a": "regional_other",
}


def group_mix(**params) -> WeightsSetup:
    return WeightsSetup(
        name="mix-test",
        scheme=SchemeName.GROUP_MIX,
        params={"attribute": "category", "shares": MIX, **params},
    )


def assign(setup: WeightsSetup, counts: dict[str, int], cats=CATS) -> Weights:
    return build_scheme(setup).assign_weights(PoolView.from_manifest(pool(counts)), registry(cats))


@pytest.mark.parametrize(
    "setup",
    [
        group_mix(),
        WeightsSetup(name="p", scheme=SchemeName.PROPORTIONAL),
        WeightsSetup(name="e", scheme=SchemeName.EQUAL),
    ],
)
def test_shares_sum_to_one(setup):
    w = assign(setup, {"nd-a": 30, "nd-b": 10, "co-a": 20, "cm-a": 5, "ro-a": 3})
    assert sum(w.shares["GB:2010"].values()) == pytest.approx(1.0)
    assert all(v >= 0 for v in w.shares["GB:2010"].values())


def test_group_mix_equal_within_group():
    w = assign(group_mix(), {"nd-a": 30, "nd-b": 10, "co-a": 20, "cm-a": 5, "ro-a": 3})
    s = w.shares["GB:2010"]
    assert s["nd-a"] == pytest.approx(0.275)
    assert s["nd-b"] == pytest.approx(0.275)
    assert s["co-a"] == pytest.approx(0.20)
    assert w.group_of["nd-b"] == "national_daily"


def test_group_mix_proportional_within_group():
    w = assign(group_mix(within="proportional"), {"nd-a": 30, "nd-b": 10, "co-a": 20})
    s = w.shares["GB:2010"]
    assert s["nd-a"] / s["nd-b"] == pytest.approx(3.0)


def test_group_mix_empty_group_spills_proportionally():
    w = assign(group_mix(), {"nd-a": 30, "co-a": 20, "ro-a": 3})
    s = w.shares["GB:2010"]
    assert s["nd-a"] == pytest.approx(0.55 / 0.85)
    assert s["co-a"] == pytest.approx(0.20 / 0.85)
    assert s["ro-a"] == pytest.approx(0.10 / 0.85)
    assert any("culture_magazine empty" in n for n in w.notes["GB:2010"])


def test_group_mix_missing_category_raises():
    with pytest.raises(ValueError, match="nd-x"):
        assign(group_mix(), {"nd-x": 3}, cats={"nd-x": None})


def test_proportional_and_equal():
    counts = {"nd-a": 30, "co-a": 10}
    p = assign(WeightsSetup(name="p", scheme=SchemeName.PROPORTIONAL), counts)
    e = assign(WeightsSetup(name="e", scheme=SchemeName.EQUAL), counts)
    assert p.shares["GB:2010"] == pytest.approx({"nd-a": 0.75, "co-a": 0.25})
    assert e.shares["GB:2010"] == pytest.approx({"nd-a": 0.5, "co-a": 0.5})


def test_unknown_scheme_rejected():
    with pytest.raises(ValueError, match="unknown weighting scheme"):
        build_scheme(WeightsSetup(name="x", scheme="lottery"))


def test_weights_carry_target_mix_and_limits():
    w = assign(group_mix(max_source_share=0.3), {"nd-a": 30, "co-a": 20})
    assert w.target_mix == MIX
    assert w.max_source_share == 0.3
    assert w.mix_limited_threshold == 0.15
    p = assign(WeightsSetup(name="p", scheme=SchemeName.PROPORTIONAL), {"nd-a": 30})
    assert p.target_mix == {}
    assert p.max_source_share == 0.4


def test_new_scheme_plugs_in_without_other_changes():
    from semval.sampling.weighted_sample import allocate

    class Flat:
        def __init__(self, setup):
            self.setup = setup

        def assign_weights(self, pool, registry):
            shares = {f"{c}:{y}": {"nd-a": 0.5, "co-a": 0.5} for c, y in pool.country_years()}
            return Weights(
                scheme=self.setup.scheme,
                setup=self.setup.name,
                params=self.setup.params,
                pool=pool.name,
                shares=shares,
                group_of={"nd-a": "x", "co-a": "y"},
                target_mix={"x": 0.5, "y": 0.5},
                max_source_share=1.0,
            )

    register_scheme("flat-test", Flat)
    setup = WeightsSetup(name="flat", scheme="flat-test", params={"nested": {"scheme": "equal"}})
    view = PoolView.from_manifest(pool({"nd-a": 30, "co-a": 30}))
    w = build_scheme(setup).assign_weights(view, registry(CATS))
    a = allocate(w, view, 50)
    assert a.counts["GB:2010"] == {"co-a": 25, "nd-a": 25}
    assert a.target_mix["GB:2010"] == {"x": 0.5, "y": 0.5}


@pytest.mark.parametrize(
    "params",
    [
        {"attribute": "category", "shares": {**MIX, "national_daily": 0.45}},  # sums to 0.9
        {"attribute": "category", "shares": {**MIX, "tabloid": 0.0}},
        {"attribute": "category", "shares": MIX, "colour": "red"},
        {"attribute": "lean", "shares": {"left": 0.5, "national_daily": 0.5}},
        {"attribute": "category", "shares": MIX, "max_source_share": 0},
    ],
)
def test_bad_setup_rejected(params):
    with pytest.raises((ValidationError, ValueError)):
        build_scheme(WeightsSetup(name="bad", scheme=SchemeName.GROUP_MIX, params=params))


def test_weights_roundtrip(tmp_path: Path):
    w = assign(group_mix(), {"nd-a": 30, "co-a": 20})
    path = tmp_path / "w.weights.yaml"
    save_weights(w, path)
    assert load_weights(path) == w
    assert "documents" not in yaml.safe_load(path.read_text(encoding="utf-8"))


def test_weights_must_sum_to_one():
    with pytest.raises(ValidationError):
        Weights(scheme="x", setup="x", params={}, pool="p", shares={"GB:2010": {"a": 0.5}})


def test_register_twice_raises():
    with pytest.raises(ValueError, match="already registered"):
        register_scheme(SchemeName.EQUAL, lambda setup: None)


def test_category_mix_v1_setup_loads():
    setup = load_weights_setup("category-mix-v1")
    assert setup.scheme == SchemeName.GROUP_MIX
    assert setup.params["attribute"] == "category"
    assert setup.params["shares"] == MIX
    assert setup.params.get("within", "equal") == "equal"
    build_scheme(setup)


def test_pool_view_years_and_documents():
    view = PoolView.from_manifest(pool({"nd-a": 3, "co-a": 2}))
    assert view.country_years() == [("GB", 2010)]
    assert view.available(("GB", 2010)) == {"co-a": 2, "nd-a": 3}
    ids = [d.id for d in view.documents(("GB", 2010), "nd-a")]
    assert ids == sorted(ids)
