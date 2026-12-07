"""Source registry model and coverage matrix.

Source-agnostic: every archive is described by data (YAML), not code.
"""

import re
from datetime import date
from enum import StrEnum
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator

from semval.sampling.crawl_config import CrawlConfig

AccessLevel = Literal["free", "free_registration", "partial_paywall", "paywall", "restricted"]

# "restricted" (reading-room or on-site only) is deliberately not usable.
USABLE_ACCESS: frozenset[AccessLevel] = frozenset({"free", "free_registration"})

# How a year bound was established: verified = a page states it; window = our own
# cut-off; observed = oldest page seen / ongoing; unknown = notes say unverified.
YearBasis = Literal["verified", "window", "observed", "unknown"]

SOURCE_ID_PATTERN = re.compile(r"^[a-z][a-z0-9-]*$")

# ISO 639-1 two-letter language codes.
ISO_639_1 = frozenset(
    "aa ab ae af ak am an ar as av ay az ba be bg bh bi bm bn bo br bs ca ce ch co cr cs cu cv "  # noqa: SIM905
    "cy da de dv dz ee el en eo es et eu fa ff fi fj fo fr fy ga gd gl gn gu gv ha he hi ho hr "
    "ht hu hy hz ia id ie ig ii ik io is it iu ja jv ka kg ki kj kk kl km kn ko kr ks ku kv kw "
    "ky la lb lg li ln lo lt lu lv mg mh mi mk ml mn mr ms mt my na nb nd ne ng nl nn no nr nv "
    "ny oc oj om or os pa pi pl ps pt qu rm rn ro ru rw sa sc sd se sg si sk sl sm sn so sq sr "
    "ss st su sv sw ta te tg th ti tk tl tn to tr ts tt tw ty ug uk ur uz ve vi vo wa wo xh yi "
    "yo za zh zu".split()
)

PERIODS: list[tuple[str, int, int | None]] = [
    ("1940-1969", 1940, 1969),
    ("1970-1989", 1970, 1989),
    ("1990-2004", 1990, 2004),
    ("2005-now", 2005, None),
]

V0_COUNTRIES = ["FR", "NL", "BE", "LU", "DE", "AT", "CH", "IT", "GR", "ES", "PT", "GB"]

# ISO 3166-1 alpha-2 codes for Europe, plus US.
ISO_COUNTRIES = frozenset(
    ["AD", "AL", "AM", "AT", "AZ", "BA", "BE", "BG", "BY", "CH", "CY", "CZ", "DE", "DK", "EE", "ES", "FI", "FO", "FR", "GB", "GE", "GI", "GR", "HR", "HU", "IE", "IS", "IT", "LI", "LT", "LU", "LV", "MC", "MD", "ME", "MK", "MT", "NL", "NO", "PL", "PT", "RO", "RS", "RU", "SE", "SI", "SK", "SM", "TR", "UA", "VA", "XK", "US"]
)  # fmt: skip

Tri = Literal["yes", "no", "unknown"]

RestrictionScope = Literal[
    "none", "ai_training_only", "crawler_block_only", "copyright_boilerplate",
    "tdm_all", "all_reuse", "unknown",
]  # fmt: skip

# Scopes that do not exclude a source under the source-use rule (spec section 3).
# copyright_boilerplate = generic "no copying/republication except a personal copy",
# silent on automated use, analysis or AI; treated as open (owner may flip this).
# unknown = not yet verified; counts as open until checked (listed under open questions).
OPEN_SCOPES: frozenset[RestrictionScope] = frozenset({
    "none", "ai_training_only", "crawler_block_only", "copyright_boilerplate", "unknown",
})  # fmt: skip

# Extra scopes treated as open in a given jurisdiction. UK CDPA s.29A(5): any contract
# term restricting non-commercial research TDM copies is unenforceable, whatever its wording.
JURISDICTION_OPEN_SCOPES: dict[str, frozenset[RestrictionScope]] = {
    "GB": frozenset({"tdm_all", "all_reuse"}),
}

# Legal basis of each jurisdiction override, shown in the coverage report.
JURISDICTION_OVERRIDE_BASIS: dict[str, str] = {"GB": "CDPA s.29A"}

# Access methods the jurisdiction overrides never apply to: the UK route is free public
# websites, not contract-bound APIs (spec section 3, source-use rule).
AccessMethod = Literal["api", "bulk", "scrape", "manual"]

OVERRIDE_EXCLUDED_ACCESS_METHODS: frozenset[AccessMethod] = frozenset({"api"})

SourceType = Literal[
    "newspaper_archive", "national_library", "web_archive", "news_api",
    "forum", "book_archive", "magazine", "other",
]  # fmt: skip

# Source types kept in the registry as records but left out of coverage (spec section 3:
# forums are out of scope for v0). Matches source_type only, not genres.
EXCLUDED_SOURCE_TYPES: frozenset[SourceType] = frozenset({"forum"})


class SourceCategory(StrEnum):
    """The kind of voice a source is, for weighting the tagging sample (spec 2026-12-07)."""

    NATIONAL_DAILY = "national_daily"
    COMMENTARY = "commentary"  # commentary and political sites
    CULTURE_MAGAZINE = "culture_magazine"  # culture, ideas, lifestyle
    REGIONAL_OTHER = "regional_other"


class PoliticalLean(StrEnum):
    """A source's political lean; NONE = no clear lean. Unset (None) = not yet assessed."""

    LEFT = "left"
    CENTRE_LEFT = "centre_left"
    CENTRE = "centre"
    CENTRE_RIGHT = "centre_right"
    RIGHT = "right"
    MIXED = "mixed"
    NONE = "none"


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    country: str
    source_type: SourceType
    url: HttpUrl
    access: AccessLevel
    year_start: int
    year_start_basis: YearBasis
    year_end: int | None
    year_end_basis: YearBasis
    languages: list[str]
    genres: list[
        Literal["opinion", "letters", "columns", "interview", "news", "forum", "books", "other"]
    ]
    access_method: AccessMethod
    licence: str
    tdm_opt_out: Tri
    restriction_scope: RestrictionScope
    llm_api_allowed: Tri
    per_text_publish_allowed: Tri
    text_quality: Literal["born_digital", "ocr_good", "ocr_poor", "unknown"]
    volume_estimate: str
    verified_on: date
    evidence_urls: list[HttpUrl] = Field(min_length=1)
    notes: str = ""
    crawl: CrawlConfig | None = None  # generic-crawler settings; None = no generic adapter
    # The owner's exception to the v0 partial-paywall rule, for this source only: its free
    # pages may go into the pool without --include-partial-paywall (pages served as not free
    # are skipped as always). Only for partial_paywall sources.
    pool_partial_paywall: bool = False
    # Weighting attributes for the tagging sample (None = not assessed).
    category: SourceCategory | None = None
    lean: PoliticalLean | None = None

    @field_validator("id")
    @classmethod
    def _id_slug(cls, v: str) -> str:
        if not SOURCE_ID_PATTERN.match(v):
            raise ValueError(f"id must match {SOURCE_ID_PATTERN.pattern}: {v!r}")
        return v

    @field_validator("languages")
    @classmethod
    def _languages(cls, v: list[str]) -> list[str]:
        bad = [code for code in v if code not in ISO_639_1]
        if bad:
            raise ValueError(f"not ISO 639-1 language codes: {bad}")
        return v

    @field_validator("country")
    @classmethod
    def _country(cls, v: str) -> str:
        code = v.strip().upper()
        if code == "UK":
            raise ValueError("use GB for the United Kingdom")
        if code not in ISO_COUNTRIES:
            raise ValueError(f"unknown ISO 3166-1 alpha-2 country code: {v!r}")
        return code

    @model_validator(mode="after")
    def _years(self) -> "Source":
        if self.year_end is not None and self.year_end < self.year_start:
            raise ValueError("year_end must be >= year_start")
        if self.pool_partial_paywall and self.access != "partial_paywall":
            raise ValueError("pool_partial_paywall is only for partial_paywall sources")
        return self


def load_sources(path: Path) -> list[Source]:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or []
    if not isinstance(raw, list):
        # ValueError, like the other registry errors: the file content is malformed.
        kind = type(raw).__name__
        raise ValueError(f"{path}: top level must be a list of sources, got {kind}")  # noqa: TRY004
    sources = [Source(**entry) for entry in raw]
    seen: set[str] = set()
    for s in sources:
        if s.crawl is not None:
            _check_regexes(s.id, s.crawl)
        if s.id in seen:
            raise ValueError(f"duplicate source id: {s.id}")
        seen.add(s.id)
    return sources


def _check_regexes(source_id: str, crawl: CrawlConfig) -> None:
    """ValueError naming the source if any crawl regex does not compile."""
    patterns = [("include", p) for p in crawl.include] + [("exclude", p) for p in crawl.exclude]
    patterns += [("sitemap_exclude", p) for p in crawl.sitemap_exclude]
    if crawl.url_date_regex is not None:
        patterns.append(("url_date_regex", crawl.url_date_regex))
    patterns += [("genre_rules", rule.pattern) for rule in crawl.genre_rules]
    patterns += [("genre_from_page", p) for p in crawl.genre_from_page]
    for field, pattern in patterns:
        try:
            re.compile(pattern)
        except re.error as err:
            raise ValueError(
                f"source {source_id}: bad regex in crawl.{field}: {pattern!r} ({err})"
            ) from err
    excludes = [re.compile(p) for p in crawl.sitemap_exclude]
    for spec in crawl.sitemap_ranges:
        sample = spec.template.replace("{n}", str(spec.start))
        if spec.end is None and spec.numbered and any(p.search(sample) for p in excludes):
            raise ValueError(
                f"source {source_id}: open sitemap range {spec.template!r} matches its own "
                "crawl.sitemap_exclude, so it would never be read"
            )


def is_open(source: Source) -> bool:
    """True if the source's restriction scope does not exclude it in its jurisdiction.

    Jurisdiction overrides do not apply to access methods in OVERRIDE_EXCLUDED_ACCESS_METHODS.
    """
    allowed = OPEN_SCOPES
    if source.access_method not in OVERRIDE_EXCLUDED_ACCESS_METHODS:
        allowed = allowed | JURISDICTION_OPEN_SCOPES.get(source.country, frozenset())
    return source.restriction_scope in allowed


def coverage_matrix(
    sources: list[Source], countries: list[str], current_year: int, open_only: bool = False
) -> dict[str, dict[str, list[str]]]:
    """Country -> period label -> ids of usable sources overlapping that period.

    Source types in EXCLUDED_SOURCE_TYPES are always dropped. With open_only, sources
    whose restriction scope excludes them are dropped too.
    """
    matrix: dict[str, dict[str, list[str]]] = {
        c: {label: [] for label, _, _ in PERIODS} for c in countries
    }
    for s in sources:
        if s.access not in USABLE_ACCESS or s.country not in matrix:
            continue
        if s.source_type in EXCLUDED_SOURCE_TYPES:
            continue
        if open_only and not is_open(s):
            continue
        s_end = current_year if s.year_end is None else s.year_end
        for label, p_start, p_end in PERIODS:
            end = current_year if p_end is None else p_end
            if s.year_start <= end and s_end >= p_start:
                matrix[s.country][label].append(s.id)
    return matrix
