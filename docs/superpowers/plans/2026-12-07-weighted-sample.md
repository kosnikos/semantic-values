# Weighted Tagging Sample Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Draw 50 articles per country-year from the pool using a swappable weighting component.
The default scheme is a fixed category mix; years that cannot match the mix are flagged.

**Architecture:**
- The registry gains a `category` field (filled) and a `lean` field (empty for now).
- A weighting scheme, chosen by name and set up in a file, turns the pool and the registry into
  a `Weights` object: shares per source for each country-year.
- `allocate` turns the shares into whole counts. It respects availability and the hard 40% cap,
  and computes the realised mix and the `mix_limited` flags.
- `draw` picks documents spread over months, with a fixed seed. It writes a standard sample file
  plus a weights file.

**Tech Stack:** Python 3.12, pydantic v2, PyYAML, pytest, ruff.

**Spec:** `docs/superpowers/specs/2026-12-07-weighted-sample-design.md`

## Global Constraints

- Python. Every component sits behind a swappable interface. Enums (`StrEnum`) for reused
  strings: `SourceCategory`, `PoliticalLean`, `SchemeName`, `Within`.
- Owner's category shares: `national_daily` 0.55, `commentary` 0.20, `culture_magazine` 0.15,
  `regional_other` 0.10.
- `max_source_share` defaults to 0.4 and is hard: a year comes up short rather than relaxing it.
- `mix_limited_threshold` defaults to 0.15 (an absolute difference in share, in any group).
- The default seed is 20261207. The same pool, setup, `n` and seed give a byte-identical sample
  file.
- Never commit raw article text or titles: sample and weights files hold references and numbers
  only.
- Tests are offline. Use `.venv/Scripts/python.exe -m pytest -q` from the repo root, and run
  `ruff check` and `ruff format`. Never run `uv run`, `uv sync` or `uv add`.
- The pool file `data/pool/pool-v0.yaml` has the `SampleManifest` shape. Load it with
  `semval.tagging.runfiles.load_sample("pool-v0", Path("data/pool"))`.

## Review Focus

1. **A group with a single tiny source.** For example, culture in GB 2007 is one document. The
   source gives its 1 document, and the rest spills to other groups. No crash, and nothing is
   double counted.
2. **A country-year where every source hits the 20 cap before n.** It comes up short, and this
   is reported. No infinite loop.
3. **Rounding.** The counts in every country-year sum exactly to `n` whenever availability
   allows. Largest remainder; ties broken by source id.
4. **Determinism across runs and platforms.** No set or dict iteration order leaks into the
   draw; sort before shuffling with `random.Random(seed)`.
5. **A registry source in the pool without a category.** It is a clear load-time or
   scheme-time error that names the source, not a silent drop.

---

### Task 1: Registry category and lean

**Files:**
- Modify: `src/semval/sources.py` (the `Source` model).
- Modify: `data/sources/sources.yaml` (the 37 pooled rows).
- Test: `tests/test_sources.py` or the existing registry test file.

**Interfaces:**
- Produces:
  - `class SourceCategory(StrEnum)`: `NATIONAL_DAILY="national_daily"`,
    `COMMENTARY="commentary"`, `CULTURE_MAGAZINE="culture_magazine"`,
    `REGIONAL_OTHER="regional_other"`.
  - `class PoliticalLean(StrEnum)`: `LEFT`, `CENTRE_LEFT`, `CENTRE`, `CENTRE_RIGHT`, `RIGHT`,
    `MIXED`, `NONE`, with snake_case values.
  - On `Source`: `category: SourceCategory | None = None` and `lean: PoliticalLean | None = None`.
    `None` means not assessed.

- [ ] **Step 1: Write the failing tests.**
  - `test_pooled_sources_have_a_category`: load the registry and `pool-v0`, and assert that
    every pooled `source_id` has a non-None `category`.
  - `test_category_assignment`: spot-check that `gr-capital` and `gb-mirror` are
    `national_daily`, `gb-conversation-uk` is `commentary`, `gb-the-voice` is
    `culture_magazine`, and `gb-evening-standard` is `regional_other`.
  - `test_bad_category_rejected`: a row with `category: tabloid` fails validation.
  - `test_lean_optional`: every row loads with no `lean`.
- [ ] **Step 2: Run them and confirm they fail.**
- [ ] **Step 3: Add the enums and fields, and set `category` on the 37 pooled rows.** Use the
  spec's category table. Add the line `notes` += "category set 2026-12-07 (weighted-sample
  design)" only if the row's notes convention allows; otherwise skip it.
- [ ] **Step 4: Run the full suite; it passes. Run ruff check and ruff format.**
- [ ] **Step 5: Commit:** `feat: source category and political lean in the registry`.

### Task 2: Weights, schemes and setups

**Files:**
- Create: `src/semval/sampling/weights.py`, holding `Weights`, `PoolView`, the scheme protocol,
  the scheme registry and the three schemes.
- Create: `data/weights/category-mix-v1.yaml`, `data/weights/proportional.yaml` and
  `data/weights/equal.yaml`.
- Test: `tests/test_weights.py`.

**Interfaces:**
- Consumes: `Source.category` and `Source.lean` from Task 1; `SampleManifest`.
- Produces:
  - `CountryYear = tuple[str, int]`.
  - `class PoolView`:
    - built by `PoolView.from_manifest(m: SampleManifest)`;
    - `.country_years() -> list[CountryYear]`, sorted;
    - `.available(cy) -> dict[str, int]`, the source_id to document count map;
    - `.documents(cy, source_id) -> list[Document]`, sorted by id.

    The year is `doc.date.year`; documents with no date raise `ValueError`.
  - `class Weights(BaseModel)`:
    - fields `scheme: str`, `setup: str`, `params: dict[str, Any]`, `pool: str`,
      `shares: dict[str, dict[str, float]]`, `group_of: dict[str, str]` and
      `notes: dict[str, list[str]]`;
    - `shares` and `notes` are keyed `"<country>:<year>"`;
    - `group_of` maps source_id to its group value, empty for schemes without groups;
    - a validator checks that each country-year's shares sum to 1 within 1e-9 and are all
      >= 0.
  - `class WeightingScheme(Protocol)`:
    `def assign_weights(self, pool: PoolView, registry: Mapping[str, Source]) -> Weights`.
  - `class SchemeName(StrEnum)`: `GROUP_MIX="group_mix"`, `PROPORTIONAL="proportional"`,
    `EQUAL="equal"`.
  - `register_scheme(name: str, factory: Callable[[WeightsSetup], WeightingScheme])`.
    Registering the same name twice raises `ValueError`.
  - `build_scheme(setup: WeightsSetup) -> WeightingScheme`. An unknown scheme raises
    `ValueError`, listing the known names.
  - `class WeightsSetup(BaseModel)`, with `extra="forbid"`:
    - fields `name: str`, `scheme: SchemeName`, `params: dict[str, Any] = {}`;
    - `load_weights_setup(name: str, dir: Path = Path("data/weights")) -> WeightsSetup`.
  - The group_mix params model, `GroupMixParams`, with `extra="forbid"`:
    - fields `attribute: Literal["category", "lean"]`, `shares: dict[str, float]`,
      `within: Within = Within.EQUAL`, `max_source_share: float = 0.4` and
      `mix_limited_threshold: float = 0.15`;
    - the shares must be positive and sum to 1, and each key must be a valid value of the
      attribute's enum.
  - `save_weights(w: Weights, path: Path)` and `load_weights(path: Path) -> Weights`, as YAML.

**The scheme semantics, which `allocate` refines in Task 3:**
- **group_mix.** First, group the available sources of each country-year by
  `registry[sid].<attribute>`. A pooled source whose attribute is None raises `ValueError`
  naming it. A group with no available source gives its share to the present groups in
  proportion to their shares; add a note `"<group> empty: <share> spilled"`. Then split each
  group's share among its sources: equally for `within=equal`, by available count for
  `proportional`. `Weights.group_of` is filled. The shares are targets: availability and the cap
  are enforced in `allocate`, not here.
- **proportional.** Each source's share is its available count divided by the country-year
  total.
- **equal.** Each source gets 1 divided by the number of sources.
- `params` is copied into `Weights.params`, free-form, so that a composed scheme can nest a
  setup later.

- [ ] **Step 1: Write the failing tests.**
  - `test_shares_sum_to_one` (all three schemes).
  - `test_group_mix_empty_group_spills_proportionally`: a fixture pool with no culture source
    in a year. The other groups scale by 1/(1 - 0.15), and a note is present.
  - `test_group_mix_missing_category_raises`.
  - `test_unknown_scheme_rejected`.
  - `test_bad_setup_rejected`: shares summing to 0.9, an unknown group key, or an extra field.
  - `test_weights_roundtrip` (save and load).
  - `test_register_twice_raises`.
  - `test_category_mix_v1_setup_loads`: the four owner shares, attribute `category`, within
    `equal`.
- [ ] **Step 2: Run them and confirm they fail.**
- [ ] **Step 3: Implement `weights.py` and the three setup files.**
- [ ] **Step 4: Run the full suite; it passes. Run ruff.**
- [ ] **Step 5: Commit:** `feat: weights object and swappable weighting schemes`.

### Task 3: Allocation and draw

**Files:**
- Create: `src/semval/sampling/weighted_sample.py`.
- Test: `tests/test_weighted_sample.py`.

**Interfaces:**
- Consumes: `Weights`, `PoolView`, `GroupMixParams` (for `max_source_share` and
  `mix_limited_threshold`; schemes without groups use the defaults), `SampleManifest`,
  `doc_text_path`.
- Produces:
  - `class Allocation(BaseModel)`:
    - fields `n: int`, `counts: dict[str, dict[str, int]]`, `realised_mix`,
      `target_mix`, `mix_limited: list[str]`, `short: dict[str, int]` and
      `notes: dict[str, list[str]]`;
    - `counts` is keyed `"C:Y"` and then by source_id;
    - `realised_mix` and `target_mix` are `dict[str, dict[str, float]]`, keyed `"C:Y"` and then
      by group, and are empty for schemes without groups;
    - `mix_limited` is a sorted list of `"C:Y"` keys;
    - `short` maps `"C:Y"` to the number of articles missing below `n`.
  - `allocate(w: Weights, pool: PoolView, n: int, max_source_share: float,
    mix_limited_threshold: float) -> Allocation`.
  - `draw(alloc: Allocation, pool: PoolView, seed: int, name: str, pool_manifest:
    SampleManifest) -> SampleManifest`.
  - `check_texts(sample: SampleManifest, raw_dir: Path) -> list[str]`, which returns the ids
    whose text file is missing.

**The allocation algorithm, per country-year:**
- `cap = floor(max_source_share * n)`, and `limit[s] = min(available[s], cap)`.
- Start from the ideal `share[s] * n`, clipped to `limit[s]`.
- Redistribute the clipped excess:
  - first among the same group's sources that are still under their limit, by their shares
    (equally if the shares are zero);
  - then among the other groups' sources that are under their limit, by their shares.
  - Repeat until nothing changes or the sum reaches `n`.
- Convert to integers by the largest remainder. Ties go to the smaller source id. Never exceed
  `limit[s]`.
- `short` is `n` minus the sum when the sum is positive.
- `realised_mix[g]` is the group's count divided by the sum.
- `target_mix` is the setup's shares, before the empty-group spill.
- A country-year is `mix_limited` if any group's |realised - target| > threshold.
- Notes are copied from the weights; add `"short by K"` when short.
- **Water-filling check:** `within=equal` with sources of 1, 100 and 100 documents in one group
  with a group target of 21 gives 1, 10 and 10.

**The draw, per source-year with count k:**
- Bucket the documents by month (1–12, sorted by id within a month).
- Shuffle each bucket with `random.Random(f"{seed}:{cy}:{sid}")`. Seed by string, which is
  stable.
- Choose the start month as `rng.randrange(12)` and take documents round-robin over the months
  in calendar order from there, skipping empty months, until there are k.
- The output is a `SampleManifest` with:
  - `name`, and `since`/`until` from the pool manifest;
  - `per_country=0`, `requests=0`;
  - `stats = alloc.counts`, keyed `"C:Y"` and then source to count;
  - the documents, ordered by (country, year, source_id, id).

- [ ] **Step 1: Write the failing tests.**
  - `test_counts_sum_to_n_and_respect_availability`.
  - `test_hard_cap_leaves_year_short`: 2 sources with 100 documents each and n=50 at cap 0.4
    give 40, so `short` is 10 and it is reported.
  - `test_equal_water_filling_tiny_source` (the 1/100/100 case above).
  - `test_spill_same_group_first`: a group source capped at 20, with the excess going to its
    group sibling before other groups.
  - `test_mix_limited_flag_at_threshold`: realised minus target exactly 0.15 is not flagged;
    0.16 is flagged.
  - `test_same_seed_same_sample` (byte-identical YAML through `write_manifest`), and
    `test_other_seed_differs`.
  - `test_months_spread`: in a source-year with 12 months of 10 documents each, k=24 gives 2
    per month. With an uneven month (1 document), counts differ by at most 1 except for the
    exhausted month.
  - `test_check_texts_lists_missing`.
  - `test_largest_remainder_ties_by_source_id`.
- [ ] **Step 2: Run them and confirm they fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the full suite; it passes. Run ruff.**
- [ ] **Step 5: Commit:** `feat: allocation and seeded month-spread draw`.

### Task 4: `semval sample-weighted` command

**Files:**
- Modify: `src/semval/cli.py`.
- Test: `tests/test_cli_weighted_sample.py`.

**Interfaces:**
- Consumes: everything above.
- Produces: the CLI command

  ```
  semval sample-weighted --pool pool-v0 --weights category-mix-v1 --per-year 50
      --seed 20261207 --name weighted-v0 [--dry-run]
      [--pool-dir data/pool] [--samples-dir data/samples] [--raw-dir data/raw/docs]
      [--sources data/sources/sources.yaml]
  ```

  The defaults are the ones shown.
- What it does:
  1. Load the pool, the registry and the setup.
  2. Build the scheme, then `assign_weights`, then `allocate`, then `draw`.
  3. Run `check_texts`. If any text is missing, print the ids and exit 1.
  4. Unless `--dry-run`, write `<samples-dir>/<name>.yaml` (through `write_manifest`) and
     `<samples-dir>/<name>.weights.yaml`. The weights file holds the `Weights` plus the
     `Allocation` (counts, realised and target mix, `mix_limited`, `short`, notes), plus `seed`
     and `n`.
  5. Print one line per country-year:
     `GB 2005  50  nd 7 co 43 cm 0 ro 0  [mix-limited]  notes…`, where the group short codes
     come from the enum order. Then print totals: documents, the number of mix-limited
     country-years and the short country-years.
- Exit codes: 0 on success, 1 on an error or missing texts.

- [ ] **Step 1: Write the failing tests.**
  - `test_cli_writes_sample_and_weights` (tmp dirs, a small fixture pool, registry and raw
    texts).
  - `test_cli_dry_run_writes_nothing`.
  - `test_cli_missing_text_exits_1`.
  - `test_written_sample_loads_with_load_sample`.
- [ ] **Step 2: Run them and confirm they fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the full suite; it passes. Run ruff.**
- [ ] **Step 5: Commit:** `feat: semval sample-weighted command`.

### Task 5: Draw weighted-v0 (controller)

- [ ] Run `.venv/Scripts/python.exe -m semval sample-weighted --pool pool-v0 --weights
  category-mix-v1 --per-year 50 --name weighted-v0 --dry-run`. Check:
  - 44 country-years;
  - 2,200 documents;
  - UK 2005 and Greece 2005–2008 are flagged mix-limited, as the spec expects;
  - no year is short.
- [ ] Run it without `--dry-run`. Check that the files hold no `title:` or `text` keys.
- [ ] Commit: `data: weighted tagging sample v0 (50 per country-year)`.
