# Weighted tagging sample: design

Date: 2026-12-07. Status: draft for owner approval (thin-year rule decided 2026-12-07).

## Intent

From the article pool (`data/pool/pool-v0.yaml`, 12,681 references, Greece and UK, 2005–2026)
draw **50 articles per country-year** (44 country-years, 2,200 articles) for value tagging. The
blog posts compare values across years and between countries. So a year's number should stand
for a mix of voices that stays **stable from year to year**. It should not mirror whatever each
archive happened to supply. Otherwise a change in the source mix can look like a change in values.

How sources are weighted is **a central, swappable part of the pipeline** (owner, 2026-12-07).
The first rule is a fixed mix by source category. Later rules will weight by political lean and
by readership. Adding a rule must not touch the allocation, the draw or the tagger.

## Goals

- A `Weights` object: target shares per source for each country-year, with its provenance.
- A `WeightingScheme` interface, `assign_weights(...) -> Weights`, with schemes registered by
  name and set up in small files, like taggers (`data/taggers/<name>.yaml`).
- Allocation of whole article counts from the weights, and a reproducible draw.
- A standard sample file, so `semval tag --sample <name>` works unchanged.
- Registry fields for a source's **category** (filled now) and **political lean** (made room
  for now, filled later).

## Non-goals

- Weighting by readership or circulation (backlog; it becomes one more scheme).
- Filling in political lean values (the field exists; values are a later owner task).
- Weighting tag results after tagging. This design weights the *draw*; post-stratification of
  results is a later option, and the stored `Weights` make it possible.
- Any paid tagging run. The draw is free; tagging needs the owner's approval of its cost.

## Anti-goals

- A sample whose source mix drifts with archive availability.
- One source dominating a country-year (no source above 40% of the year's 50).
- A rule hard-wired into the draw, so that changing it means rewriting code.
- A draw that cannot be repeated exactly.

## Approaches considered

- **A. Proportional to the pool.** Simplest. But the mix shifts with archive availability:
  GR 2009 is 40% To Vima, GR 2020 has no source above about 20%. Rejected as the default; kept as
  a comparison scheme.
- **B. Equal per source.** Every voice counts the same, but a niche magazine weighs as much as
  a national daily. Kept as a comparison scheme.
- **C. Fixed category mix (chosen by the owner).** Target shares per source category, the same
  every year. Steady over time, and it prepares for later weighting by lean and reach.

## Decided by the owner

- Approach C. The categories and shares, the same in both countries:

  | Category | Share |
  |---|---|
  | `national_daily` | 55% |
  | `commentary` (commentary and political sites) | 20% |
  | `culture_magazine` (culture, ideas, lifestyle) | 15% |
  | `regional_other` (regional papers and other) | 10% |

- Political sites form their own category (`commentary`).
- The rule is a modifiable component: a weights object and `assign_weights` functions.
- Registry room for political lean (for example left, centre-right), for weighting later.

## Design

### Registry fields (`data/sources/sources.yaml`, the source model in `src/semval/sources.py`)

- `category: SourceCategory | None`. A `StrEnum` with `national_daily`, `commentary`,
  `culture_magazine` and `regional_other`. It is required for every source in the pool. The
  assignment is in the table below; the implementer sets it on every pooled row.
- `lean: PoliticalLean | None`. A `StrEnum` with `left`, `centre_left`, `centre`,
  `centre_right`, `right`, `mixed` and `none` (no clear lean). It stays unset for now. The
  `None` value means "not yet assessed", which is different from `none`.
- Both are validated at load. The registry test checks that every source in the pool has a
  category.

Category assignment (pooled sources):

| Category | Greece | UK |
|---|---|---|
| `national_daily` | Ta Nea, To Vima, EfSyn, Rizospastis, Eleftheros Typos, Dimokratia, Estia, Capital, in.gr | Guardian, Mirror |
| `commentary` | Liberal, Protagon, OT | ConservativeHome, LabourList, Left Foot Forward, spiked, CapX, PoliticalBetting, Slugger O'Toole, Bella Caledonia, The Conversation UK |
| `culture_magazine` | LiFO, HuffPost GR | The Quietus, Line of Best Fit, Little White Lies, Loud and Quiet, New Humanist, Studio International, The Voice |
| `regional_other` | Chaniotika Nea, Eleftheria Larissas | Evening Standard, WalesOnline, Ekklesia |

Marked as my call (the owner can move any row): Capital and in.gr count as national dailies.
Capital is a national business paper and in.gr is a national news portal of the same publisher
as To Vima. The Conversation UK counts as commentary (academics' opinion pieces). The Voice is
the UK's Black weekly; it counts as culture because its pooled pieces are columns and
interviews.

### Weights (`src/semval/sampling/weights.py`)

```
Weights:
  scheme: str                 # registered scheme name
  setup: str                  # setup file name, e.g. "category-mix-v1"
  params: dict                # the setup's parameters, copied in for provenance
  pool: str                   # pool name the weights were computed on
  shares: {(country, year): {source_id: float}}   # each country-year sums to 1
  notes: {(country, year): list[str]}             # e.g. "culture_magazine empty: 15% spilled"
```

It is saved as YAML next to the sample (`data/samples/weights/<name>.yaml`) and loaded back for
audit or for post-stratification later.

### Schemes (`WeightingScheme` protocol)

```
assign_weights(pool: PoolView, registry: Registry, params) -> Weights
```

- `PoolView` gives the per-country-year availability: for each source, the number of pooled
  documents, and the document records.
- Schemes are registered by name in a scheme registry (the same pattern as the tagger-kind
  registry). A setup file `data/weights/<name>.yaml` names the scheme and its parameters.

Schemes built now:

- **`group_mix`**, the general form of approach C. Its parameters:
  - `attribute`: the registry field to group by (`category` now; `lean` later).
  - `shares`: target share per group value.
  - `within`: how a group's share is split among its sources, `equal` (default) or
    `proportional` to the pooled count.
  - `max_source_share`: default 0.4.

  The default setup is `data/weights/category-mix-v1.yaml`, with `attribute: category` and the
  owner's shares. A lean mix later is just another setup file with `attribute: lean`.

- **`proportional`** (approach A) and **`equal`** (approach B), for comparison.

Composition, for later (not built now, but the interface must allow it): a `product` scheme that
multiplies the shares from two schemes and renormalises. For example, category mix × lean
balance. Because `Weights` are plain per-source shares, this needs no change elsewhere. Now, the
only requirement is that `params` is free-form (a nested setup can later go inside it); no
nested-scheme field is added.

**Empty or thin groups: fill and flag (owner, 2026-12-07).** The sample always draws `n` per
country-year.
- When a group has no source in a country-year, or too few documents for its share, the missing
  part goes to the other groups in proportion to their shares.
- The sample records each country-year's **realised mix** (share per group).
- A country-year whose realised share in any group differs from the target by more than
  `mix_limited_threshold` (default 0.15, that is 15 percentage points) is marked
  **`mix_limited`**, so charts and posts can show or caveat it.
- In pool v0 this is expected for UK 2005 (7 national-daily documents, all Mirror; the
  Guardian starts in 2006) and Greece 2005–2008 (no commentary sources). Smaller gaps, such as a
  few missing regional articles, fill silently and are recorded in the notes.

**`within: equal` (my call).** "Equal" is water-filling: each source in the group gets the same
count, except that a source with fewer documents gives all it has, and the rest is shared
equally among the group's other sources. A tiny source therefore never takes more than it has.
`proportional` remains available per setup.

### Allocation (`allocate(weights, pool, n) -> {(country, year): {source_id: int}}`)

- It turns shares into whole counts summing to `n` (default 50) with the largest-remainder
  method.
- It respects availability: a source gets at most its pooled count, and at most
  `max_source_share × n`.
- A shortfall is handed out again in this order: first to the same group's other sources, then
  to the other groups by their shares. This repeats until `n` is reached or the pool runs out.
- The per-source cap is **hard** (my call). If the cap and `n` conflict, the country-year comes
  up short and is reported, rather than the cap being relaxed. This is not expected in pool v0:
  the thinnest year, GR 2005, has three sources able to give 20 each.
- A country-year that cannot reach `n` is reported and takes what exists.
- Allocation is deterministic and needs no seed.
- **Year key (my call):** the document's `date` in the pool, which is the page's own date
  (collect already filed every document under its real year). All 44 country-years are drawn,
  including partial 2026.

### Draw (`draw(counts, pool, seed) -> sample`)

- Within each source-year it picks documents spread across months (my call). It runs
  round-robin over the months that have documents, in calendar order starting from a
  seed-chosen month, with each month's documents shuffled by the seed. Testable property: within
  a source-year, the counts of any two months differ by at most 1 unless the smaller month ran
  out of documents.
- The pool is already free of duplicate texts and URLs: collect rejects duplicate text by hash.
  No further de-duplication is needed.
- No genre quota (my call). Genres come in as the pool has them, which is mostly opinion. The
  sample file records the genre counts.
- The default seed is fixed (`--seed`, default 20261207). The same pool, setup, `n` and seed
  always give the same sample.

### Command and output

```
semval sample-weighted --pool pool-v0 --weights category-mix-v1 --per-year 50 \
    --seed 20261207 --name weighted-v0
```

- It writes `data/samples/weighted-v0.yaml`, in the standard `SampleManifest` format (references
  only).
- In that file, `per_country` is 0, `since`/`until` are the pool's, `requests` is 0, and
  `stats` holds the allocated count per source, keyed `<country>:<year>`.
- The texts of all pooled documents are already in the local raw store (`data/raw/docs/`), so
  tagging can read them. The command checks that every drawn document's text is present, and
  fails listing any that are missing.
- It writes `data/samples/weights/weighted-v0.yaml`. This file holds the shares, the realised
  mix per country-year, the `mix_limited` flags and the notes.
- It prints a per-country-year table: allocated count per category and per source, spills and
  notes.
- It makes no network requests: it reads only the committed pool.
- `--dry-run` prints the table only.

## Constraints

- Python. Every component sits behind a swappable interface; enums are used for reused strings
  (`SourceCategory`, `PoliticalLean`, the scheme names).
- No raw article text or titles in committed files.
- Tests are offline. The draw runs against the pool file only.

## Left to the builder

- Module layout inside `src/semval/sampling/`, and where the scheme registry lives.
- The exact `PoolView` shape.
- Test design beyond the cases named here. Required tests:
  - shares sum to 1;
  - the empty-group spill;
  - the per-source cap;
  - allocation never exceeds availability and sums to `n`;
  - the same seed gives the same sample;
  - the months are spread;
  - an unknown scheme or a bad setup is rejected;
  - every pooled source has a category;
  - the `mix_limited` flag is set at the threshold;
  - `equal` water-filling with a tiny source;
  - the hard cap leaves a year short rather than being relaxed.
- My calls, which the builder may settle differently if needed:
  - `PoolView` reads only the pool YAML;
  - scheme names are an enum;
  - `lean` is optional at load.
