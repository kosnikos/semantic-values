"""Weights for the tagging sample: which share of a country-year each source should get.

A weighting scheme turns the pool and the source registry into a ``Weights`` object (target
shares per source, per country-year). Schemes are registered by name and configured by setup
files in ``data/weights/<name>.yaml``, so a new rule (by political lean, by readership) is one
more scheme or one more setup file; allocation, the draw and tagging do not change.

Shares are targets. Availability and the per-source cap are applied later, by ``allocate``
(``weighted_sample.py``).
"""

from collections import defaultdict
from collections.abc import Callable, Mapping
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal, Protocol

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from semval.sampling.sample import SampleManifest
from semval.sources import PoliticalLean, Source, SourceCategory
from semval.units import Document

WEIGHTS_DIR = Path("data/weights")
SHARE_TOLERANCE = 1e-9

CountryYear = tuple[str, int]


def cy_key(cy: CountryYear) -> str:
    return f"{cy[0]}:{cy[1]}"


class SchemeName(StrEnum):
    GROUP_MIX = "group_mix"
    PROPORTIONAL = "proportional"
    EQUAL = "equal"


class Within(StrEnum):
    """How a group's share is split among its sources."""

    EQUAL = "equal"
    PROPORTIONAL = "proportional"


# The registry fields a group mix may group by, and the values each may take.
GROUP_ATTRIBUTES: dict[str, type[StrEnum]] = {
    "category": SourceCategory,
    "lean": PoliticalLean,
}


class PoolView:
    """The pool by country-year and source. The year is the document's own date."""

    def __init__(self, name: str, docs: Mapping[CountryYear, Mapping[str, list[Document]]]):
        self.name = name
        self._docs = docs

    @classmethod
    def from_manifest(cls, manifest: SampleManifest) -> "PoolView":
        docs: dict[CountryYear, dict[str, list[Document]]] = defaultdict(lambda: defaultdict(list))
        for d in manifest.documents:
            if d.date is None:
                raise ValueError(f"pool document {d.id} has no date")
            docs[(d.country, d.date.year)][d.source_id].append(d)
        frozen = {
            cy: {sid: sorted(ds, key=lambda d: d.id) for sid, ds in by_source.items()}
            for cy, by_source in docs.items()
        }
        return cls(manifest.name, frozen)

    def country_years(self) -> list[CountryYear]:
        return sorted(self._docs)

    def available(self, cy: CountryYear) -> dict[str, int]:
        return {sid: len(ds) for sid, ds in sorted(self._docs.get(cy, {}).items())}

    def documents(self, cy: CountryYear, source_id: str) -> list[Document]:
        return list(self._docs.get(cy, {}).get(source_id, []))


class Weights(BaseModel):
    """Target shares per source for each country-year (keys ``"<country>:<year>"``)."""

    model_config = ConfigDict(extra="forbid")

    scheme: str
    setup: str
    params: dict[str, Any]  # free-form: a composed scheme may nest setups here later
    pool: str
    shares: dict[str, dict[str, float]]
    group_of: dict[str, str] = Field(default_factory=dict)  # source_id -> group, if grouped
    notes: dict[str, list[str]] = Field(default_factory=dict)
    # What allocation needs from the scheme, so allocation never reads scheme params.
    target_mix: dict[str, float] = Field(default_factory=dict)  # group -> share; {} = no groups
    max_source_share: float = Field(default=0.4, gt=0, le=1)
    mix_limited_threshold: float = Field(default=0.15, gt=0, le=1)

    @model_validator(mode="after")
    def _shares_are_distributions(self) -> "Weights":
        for key, shares in self.shares.items():
            if any(v < 0 for v in shares.values()):
                raise ValueError(f"{key}: negative share")
            if shares and abs(sum(shares.values()) - 1.0) > SHARE_TOLERANCE:
                raise ValueError(f"{key}: shares sum to {sum(shares.values())}, not 1")
        return self


class WeightingScheme(Protocol):
    def assign_weights(self, pool: PoolView, registry: Mapping[str, Source]) -> Weights: ...


class WeightsSetup(BaseModel):
    """A named scheme configuration, ``data/weights/<name>.yaml``."""

    model_config = ConfigDict(extra="forbid")

    name: str
    scheme: str  # a registered scheme name (built-ins: SchemeName); checked by build_scheme
    params: dict[str, Any] = Field(default_factory=dict)


SchemeFactory = Callable[[WeightsSetup], WeightingScheme]
_SCHEMES: dict[str, SchemeFactory] = {}


def register_scheme(name: str, factory: SchemeFactory) -> None:
    if name in _SCHEMES:
        raise ValueError(f"weighting scheme {name!r} is already registered")
    _SCHEMES[name] = factory


def known_schemes() -> list[str]:
    return sorted(_SCHEMES)


def build_scheme(setup: WeightsSetup) -> WeightingScheme:
    try:
        factory = _SCHEMES[setup.scheme]
    except KeyError:
        raise ValueError(
            f"unknown weighting scheme {setup.scheme!r}; known: {', '.join(known_schemes())}"
        ) from None
    return factory(setup)


def load_weights_setup(name: str, dir: Path = WEIGHTS_DIR) -> WeightsSetup:
    path = Path(dir) / f"{name}.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    setup = WeightsSetup(**data)
    if setup.name != name:
        raise ValueError(f"{path}: name {setup.name!r} does not match the file name")
    return setup


def save_weights(w: Weights, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = w.model_dump(mode="json")
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")


def load_weights(path: Path) -> Weights:
    return Weights(**yaml.safe_load(Path(path).read_text(encoding="utf-8")))


def _normalise(shares: dict[str, float]) -> dict[str, float]:
    total = sum(shares.values())
    return {k: v / total for k, v in shares.items()} if total > 0 else shares


# --- schemes ---------------------------------------------------------------------------


class SimpleParams(BaseModel):
    """Parameters common to schemes without groups."""

    model_config = ConfigDict(extra="forbid")

    max_source_share: float = Field(default=0.4, gt=0, le=1)
    mix_limited_threshold: float = Field(default=0.15, gt=0, le=1)


class GroupMixParams(SimpleParams):
    attribute: Literal["category", "lean"]
    shares: dict[str, float]
    within: Within = Within.EQUAL

    @model_validator(mode="after")
    def _valid_shares(self) -> "GroupMixParams":
        allowed = {v.value for v in GROUP_ATTRIBUTES[self.attribute]}
        if bad := sorted(set(self.shares) - allowed):
            raise ValueError(f"unknown {self.attribute} values {bad}; allowed: {sorted(allowed)}")
        if any(v <= 0 for v in self.shares.values()):
            raise ValueError("group shares must be positive")
        if abs(sum(self.shares.values()) - 1.0) > 1e-6:
            raise ValueError(f"group shares sum to {sum(self.shares.values())}, not 1")
        return self


class _Proportional:
    def __init__(self, setup: WeightsSetup):
        self.setup = setup
        self.params = SimpleParams(**setup.params)

    def _share(self, available: dict[str, int]) -> dict[str, float]:
        return _normalise({sid: float(n) for sid, n in available.items()})

    def assign_weights(self, pool: PoolView, registry: Mapping[str, Source]) -> Weights:
        shares = {cy_key(cy): self._share(pool.available(cy)) for cy in pool.country_years()}
        return Weights(
            scheme=self.setup.scheme,
            setup=self.setup.name,
            params=self.setup.params,
            pool=pool.name,
            shares=shares,
            max_source_share=self.params.max_source_share,
            mix_limited_threshold=self.params.mix_limited_threshold,
        )


class _Equal(_Proportional):
    def _share(self, available: dict[str, int]) -> dict[str, float]:
        return {sid: 1 / len(available) for sid in available}


class _GroupMix:
    def __init__(self, setup: WeightsSetup):
        self.setup = setup
        self.params = GroupMixParams(**setup.params)

    def _group(self, sid: str, registry: Mapping[str, Source]) -> str:
        source = registry.get(sid)
        value = getattr(source, self.params.attribute) if source else None
        if value is None:
            raise ValueError(f"source {sid} has no {self.params.attribute} in the registry")
        return str(value)

    def assign_weights(self, pool: PoolView, registry: Mapping[str, Source]) -> Weights:
        p = self.params
        shares: dict[str, dict[str, float]] = {}
        notes: dict[str, list[str]] = {}
        group_of: dict[str, str] = {}
        for cy in pool.country_years():
            available = pool.available(cy)
            members: dict[str, list[str]] = defaultdict(list)
            for sid in available:
                group_of[sid] = self._group(sid, registry)
                members[group_of[sid]].append(sid)
            if unknown := sorted(set(members) - set(p.shares)):
                raise ValueError(f"{cy_key(cy)}: groups {unknown} have no share in the setup")
            present = {g: s for g, s in p.shares.items() if members.get(g)}
            cy_notes = [
                f"{g} empty: {s:.2f} spilled" for g, s in p.shares.items() if g not in present
            ]
            group_share = _normalise(present)
            cy_shares: dict[str, float] = {}
            for g, gs in group_share.items():
                sids = members[g]
                if p.within is Within.PROPORTIONAL:
                    total = sum(available[s] for s in sids)
                    cy_shares.update({s: gs * available[s] / total for s in sids})
                else:
                    cy_shares.update({s: gs / len(sids) for s in sids})
            shares[cy_key(cy)] = dict(sorted(cy_shares.items()))
            if cy_notes:
                notes[cy_key(cy)] = cy_notes
        return Weights(
            scheme=self.setup.scheme,
            setup=self.setup.name,
            params=self.setup.params,
            pool=pool.name,
            shares=shares,
            group_of=dict(sorted(group_of.items())),
            notes=notes,
            target_mix=dict(p.shares),
            max_source_share=p.max_source_share,
            mix_limited_threshold=p.mix_limited_threshold,
        )


register_scheme(SchemeName.GROUP_MIX, _GroupMix)
register_scheme(SchemeName.PROPORTIONAL, _Proportional)
register_scheme(SchemeName.EQUAL, _Equal)
