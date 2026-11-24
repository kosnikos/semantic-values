# Source Expansion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Many more Greek and UK opinion sources, found and read by a generic config-driven crawler (method 2) and by web-archive indexes (method 3). Each method's yield is measured per source and year (2005–now), with no URL fetched twice. The plan ends with an owner-approved collection run.

**Architecture:**
- One persistent URL index (SQLite, stdlib) records every canonical URL, which discovery methods found it, and its fetch outcome. All fetches go through it.
- Discovery methods are pluggable: sitemap, Wayback CDX and Common Crawl. Each yields `DiscoveredUrl`s.
- A `GenericAdapter` built from a source's `crawl:` config parses pages from JSON-LD and meta tags, with an extraction library for the body. The existing six hand-written adapters keep working, routed through the index.
- A depth command measures yield per source-year. A pool command collects a balanced opinion pool.

**Tech Stack:** Python 3.11, pydantic 2, BeautifulSoup, sqlite3, one main-text extraction library (e.g. `trafilatura`; the implementer checks its licence), pytest with fake transports.

**Spec:** `docs/superpowers/specs/2026-11-24-source-expansion-design.md` (parent: `docs/superpowers/specs/2026-11-18-semantic-values-design.md` §3 source-use rule, §5 step 5).

## Global Constraints

- **Source-use rule (parent §3):**
  - Obey robots.txt for our user-agent `semval-research/0.1 (+https://github.com/kosnikos/semantic-values)` and `Crawl-delay`, with a default of 5 s per host. Only one request at a time per host.
  - Skip `"isAccessibleForFree": false` pages. Never circumvent bot challenges or paywalls.
  - Use only sources that are usable and not opted out (`is_open`). Archive hosts (web.archive.org, index.commoncrawl.org) follow the same rules.
- **Opinion only:** the pool holds only `Genre` opinion, columns, letters and editorial. News URLs may be counted, never fetched for the pool.
- **Fetch once:** a canonical URL is requested at most once, ever, across sources, methods and runs.
  - The only exceptions are transient failures (5xx, timeout, connection error), retried up to 3 times on later runs.
  - Permanent outcomes are never retried: 404/410, not free, challenge, robots-disallowed, out of scope, wrong genre.
- **Paid API calls:** none in this plan.
- **Ask before collecting:** the live pool collection run (Task 9) needs the owner's explicit go-ahead. Depth runs (Tasks 5–7) are allowed.
- **No raw article text or titles committed.** Text, titles, the HTTP cache and the URL index stay git-ignored: `data/raw/`, `data/index/`. Committed outputs are references with title and text hashes, counts and reports.
- **Typing:** closed reused strings are `StrEnum`/`Literal`, e.g. `DiscoveryMethod`, `FetchStatus`, `Genre`.
- **Commands:**
  - Tests: `.venv/Scripts/python.exe -m pytest -q`. Lint: `.venv/Scripts/python.exe -m ruff check .` and `ruff format --check .`.
  - Never run `uv run`/`uv sync`. Adding the extraction dependency is done by the controller.
  - Tests never touch the network; they use fake transports.
- **Branch:** `feat/source-expansion` only. Commit trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **The same article under different addresses** (http/https, `www.`, AMP or mobile, `utm_*`, a fragment, a trailing slash, a `rel=canonical` pointing elsewhere): one index entry and one request. Tests: `test_canonical_variants_collapse` and `test_rel_canonical_merges_after_fetch` (Task 1).
2. **A run killed mid-way:** the rerun resumes without re-requesting any URL already recorded, including URLs fetched by the old `semval sample` (backfill). Tests: `test_rerun_requests_nothing_twice` (Task 1) and `test_backfill_marks_cached_urls_fetched` (Task 1).
3. **Bad sitemaps** (gzip, nested indexes, malformed XML, a 50k-URL file, a sitemap disallowed by robots): parsed or skipped with a log line, never a crash. Tests: `test_sitemap_gzip_and_index`, `test_malformed_sitemap_skipped` and `test_disallowed_sitemap_not_requested` (Task 2).
4. **Archive host throttling** (429/503 from web.archive.org): back off and record the attempt as transient, with no hammering. Test: `test_archive_429_backs_off_and_marks_transient` (Task 6).
5. **Dates:** a sitemap `lastmod` that is a modification date is not used as the year when the page or URL gives the publication date. A page with no date is not counted in any year. Tests: `test_publication_date_beats_lastmod` (Task 2) and `test_undated_page_not_counted` (Task 5).

---

### Task 1: URL canonicalisation and the URL index

**Files:**
- Create: `src/semval/sampling/urls.py`, `src/semval/sampling/index.py`, `tests/test_urls.py`, `tests/test_url_index.py`
- Modify: `src/semval/sampling/sample.py` (route `_try_url` fetches through the index), `src/semval/cli.py` (`semval index backfill`), `.gitignore` (`data/index/`)

**Interfaces:**
- **`canonical_url(url: str) -> str`** does the following:
  - lowercases the scheme and host, and makes https the canonical scheme;
  - drops `www.`, `m.` and `amp.` host prefixes;
  - drops `/amp` and `/amp/` path suffixes and `?output=amp`;
  - drops `utm_*`, `fbclid`, `gclid`, `mc_cid`, `mc_eid` and `ref` query parameters, and the fragment;
  - removes a trailing slash, except on the root;
  - sorts the remaining query parameters.
- **`class DiscoveryMethod(StrEnum)`**: `LISTING`, `SITEMAP`, `WAYBACK`, `COMMONCRAWL`, `BACKFILL`.
- **`class FetchStatus(StrEnum)`**: `PENDING`, `OK`, `GONE` (404/410), `NOT_FREE`, `CHALLENGE`, `ROBOTS`, `TRANSIENT`, `OUT_OF_SCOPE`, `WRONG_GENRE`, `PARSE_ERROR`, `TOO_SHORT`, `DUPLICATE_TEXT`. Every status except `PENDING` and `TRANSIENT` is permanent.
- **`UrlIndex(path=Path("data/index/urls.sqlite"))`** has these methods:
  - `add(url, source_id, method, date=None) -> str`: returns the canonical URL and records the method, keeping every method that found the URL.
  - `should_fetch(canonical) -> bool`.
  - `record(canonical, status, *, doc_id=None, text_sha256=None, page_date=None, genre=None, alias_of=None)`. `TRANSIENT` increments `attempts`, and `should_fetch` is False once attempts reach 3.
  - `text_seen(sha) -> str | None`: the canonical URL that holds this text.
  - `methods_by_source_year(source_id) -> dict[int, Counter[frozenset[DiscoveryMethod]]]`, which feeds Task 7.
- **`IndexedFetcher(fetcher: PoliteFetcher, index: UrlIndex)`**:
  - `.get(url) -> FetchResult | None` returns None, without a request, when `should_fetch` is False.
  - It records `GONE`, `NOT_FREE`, `CHALLENGE`, `ROBOTS` and `TRANSIENT` from the fetch outcome.
  - When a page declares a `rel=canonical` that canonicalises differently, the original is recorded as `alias_of` it, and the target is never fetched again.
- **`backfill(index, cache_dir=Path("data/raw/http"), raw_dir=Path("data/raw"), samples_dir=Path("data/samples"))`**:
  - Every URL in the HTTP cache metadata and every document URL in committed samples is marked `OK`, with method `BACKFILL`.
  - Their text hashes are recorded where a raw text exists.

- [ ] **Step 1: Write failing tests:**
  - `test_canonical_variants_collapse`: eight variants of one article URL give one string.
  - `test_query_params_kept_and_sorted`.
  - `test_rerun_requests_nothing_twice`: a fake transport counts requests; two passes over the same URLs give one request per URL.
  - `test_transient_retried_up_to_three_times`.
  - `test_permanent_status_never_retried`.
  - `test_methods_accumulate`.
  - `test_rel_canonical_merges_after_fetch`.
  - `test_duplicate_text_detected`.
  - `test_backfill_marks_cached_urls_fetched`, using a temp cache dir and sample.
  - `test_sample_collection_uses_index`: the existing `collect_sample`, run twice with the same fake site, requests each article once.
- [ ] **Step 2:** FAIL → **Step 3:** implement → **Step 4:** full suite and ruff PASS.
- [ ] **Step 5: Commit** `feat: canonical URLs and a persistent URL index; fetch once`.

### Task 2: Sitemap discovery

**Files:**
- Create: `src/semval/sampling/discovery/__init__.py`, `src/semval/sampling/discovery/sitemaps.py`, `tests/test_sitemaps.py`, `tests/fixtures/sitemaps/*` (synthetic XML, including one gzipped)
- Modify: `src/semval/sampling/fetch.py` (bytes access for gzip, if the transport needs it)

**Interfaces:**
- **`DiscoveredUrl`** is a frozen dataclass with `url: str`, `date: date | None`, `date_kind: Literal["published", "modified", "url_path", "none"]` and `method: DiscoveryMethod`.
- **`class Discovery(Protocol)`**: `discover(source: Source, config: CrawlConfig, fetcher: PoliteFetcher, since: date, until: date) -> Iterator[DiscoveredUrl]`.
- **`SitemapDiscovery`** implements `Discovery`:
  - **Start points:** `config.sitemaps`, or else the robots.txt `Sitemap:` lines.
  - **Walking:** it walks `<sitemapindex>` recursively, and skips child sitemaps whose own date or name (e.g. `sitemap-2009-03.xml`) is outside the window.
  - **Formats:** it reads `<urlset>` with `<lastmod>` and `<news:publication_date>`, and handles `.gz`.
  - **Filtering:** it applies `config.include` and `config.exclude` regexes to the URL.
  - **Date order:** news publication date first, then a date in the URL path (`config.url_date_regex` or the common `/YYYY/MM/DD/` and `/YYYY-MM-DD` forms), then `lastmod` as `modified`.
  - **Bad input:** malformed XML is logged and skipped. A sitemap disallowed by robots is not requested.
  - **Caching:** sitemap documents go in the same HTTP cache. A `refresh` flag re-fetches sitemaps only, never articles.

- [ ] **Step 1: Write failing tests:**
  - `test_sitemap_gzip_and_index`.
  - `test_child_sitemaps_outside_window_skipped`.
  - `test_include_exclude_filters`.
  - `test_publication_date_beats_lastmod`.
  - `test_url_path_date_parsed`.
  - `test_malformed_sitemap_skipped`.
  - `test_disallowed_sitemap_not_requested`.
  - `test_robots_sitemap_lines_used_when_no_config`.
- [ ] **Step 2:** FAIL → **Step 3:** implement → **Step 4:** PASS.
- [ ] **Step 5: Commit** `feat: sitemap discovery`.

### Task 3: Crawl config and the generic adapter

**Files:**
- Create: `src/semval/sampling/crawl_config.py`, `src/semval/sampling/adapters/generic.py`, `tests/test_generic_adapter.py`, `tests/fixtures/pages/*` (synthetic HTML with JSON-LD)
- Modify: `src/semval/sources.py` (`Source.crawl: CrawlConfig | None = None`), `src/semval/sampling/adapters/__init__.py` (an `adapters_for(registry)` that merges the hand-written `ADAPTERS` with a `GenericAdapter` for each source that has `crawl:` and no hand-written adapter), `pyproject.toml` (the extraction dependency; the controller installs it)

**Interfaces:**
- **`CrawlConfig`** (pydantic, `extra="forbid"`) has these fields:
  - `sitemaps: list[HttpUrl] = []`;
  - `include: list[str]` and `exclude: list[str] = []` (regexes on the path);
  - `url_date_regex: str | None`;
  - `genre_rules: list[GenreRule]`, where each rule has `pattern` (a regex on the URL path or JSON-LD `articleSection`) and `genre` (`Genre` or `"other"`);
  - `opaque_urls: bool = False` (True means URLs do not reveal the section; see Task 5);
  - `language: str | None`;
  - `min_delay_s: float | None`.
- **`GenericAdapter(source, config)`** implements `SourceAdapter`:
  - `list_candidates` uses `SitemapDiscovery`.
  - **Parsing:** the title, date, section and author come from JSON-LD `NewsArticle`/`Article`/`OpinionNewsArticle`/`Report`, then from `og:`/`article:published_time` meta tags. The body is JSON-LD `articleBody` when it has at least `MIN_TEXT_CHARS` characters, otherwise the extraction library's main text.
  - **Genre:** `OpinionNewsArticle` → `Genre.OPINION`; otherwise the first matching `genre_rules` entry; otherwise `"other"`.
  - **Errors:** it raises `ParseError` when it finds no date and no body.
- **`load_sources`** validates `crawl:`, and every regex compiles; a bad regex raises `ValueError` naming the source.

- [ ] **Step 1: Write failing tests:**
  - `test_jsonld_article_parsed`.
  - `test_meta_fallback_parsed`.
  - `test_extractor_used_when_no_article_body` (a fixture with the body only in HTML).
  - `test_opinion_type_maps_to_opinion`.
  - `test_genre_rules_from_url_and_section`.
  - `test_news_page_is_other`.
  - `test_bad_regex_rejected_at_load`.
  - `test_adapters_for_prefers_handwritten`.
  - `test_existing_registry_still_loads`, run on the real `data/sources/sources.yaml`.
- [ ] **Step 2:** FAIL → **Step 3:** implement → **Step 4:** PASS.
- [ ] **Step 5: Commit** `feat: crawl config and generic adapter`.

### Task 4: Candidate research and crawl configs (desk research and light probing)

**Files:**
- Modify: `data/sources/sources.yaml`, `docs/research/sources.md` (GR and GB sections), and `docs/research/coverage.md` (regenerate with `semval coverage --year 2026`)

**What this task does:**
1. **Find candidates.** Search the web for Greek and UK newspapers and magazines with free opinion, column, letters or editorial content online since 2005 or later.
   - Starting list for Greece: Kathimerini's free part, Proto Thema, in.gr, LiFO, Avgi, Naftemporiki, Capital.gr, Documento, iefimerida, Eleftheros Typos, News247, HuffPost Greece, Kathimerini English.
   - Starting list for the UK: The Spectator, New Statesman, HuffPost UK, Metro, Express, The Herald, The Scotsman, Irish News, Belfast Telegraph, Morning Star, Big Issue, CapX, Spiked, The Critic, Byline Times, The National.
   - Assess **at least 15 new candidates per country**.
2. **Assess each one against the source-use rule.** For every candidate, record: terms, any TDM reservation, robots.txt for our user-agent, paywall and `isAccessibleForFree` behaviour, and the earliest year (with its basis). Add the source as a registry row with `evidence_urls`. Excluded sources get their reason in `notes`.
3. **Write crawl configs.** For each usable, open candidate, probe robots.txt and the sitemap index (a few requests per host, through `PoliteFetcher`), then write a `crawl:` block (sitemaps, include patterns for opinion sections, genre rules, `opaque_urls`).
   - Check it on 3 article pages per source with the generic adapter, through the index, so the pages count toward the pool.
   - A source whose pages the generic adapter cannot parse is listed as "needs hand-written adapter", with the reason.

**Note:** the controller dispatches this task to an implementer with web search and fetch tools. Probes must go through `PoliteFetcher` and the index, never through raw HTTP.

- [ ] **Step 1:** candidate list and assessment in the registry; `pytest -q` passes (the registry tests).
- [ ] **Step 2:** crawl configs and the 3-page parse checks; a table of results goes in the report file.
- [ ] **Step 3: Commit** `data: Greek and UK opinion source candidates with crawl configs`.

### Task 5: Depth command (method 2) and the first depth run

**Files:**
- Create: `src/semval/sampling/depth.py`, `tests/test_depth.py`, `docs/research/archive-depth.md` (generated)
- Modify: `src/semval/cli.py` (`semval depth`)

**Interfaces:**
- **Command:** `semval depth --countries GR GB --since 2005-01-01 --until 2026-11-24 --methods sitemap [--sample-per-year 5] [--refresh-sitemaps]`.
- **What it does:**
  - It discovers through the requested methods and adds every URL to the index with its method and date.
  - **Per source-year,** it counts opinion-type URLs: URLs that pass include and genre rules, with dates from the publication date or the URL path.
  - **For `opaque_urls` sources,** and for any source-year where URL rules cannot classify, it fetches up to `--sample-per-year` pages through `IndexedFetcher` to estimate the opinion share and check the dates. The estimate is `count × share`, marked `~`.
  - **Undated URLs** are counted in an "undated" column, not in any year.
  - **Output:** `data/depth/<date>-<methods>.json` (committed; counts only) and `docs/research/archive-depth.md` (country × year totals, then one table per source), which is regenerable from the JSON.
- **The plan's live run:** the controller runs `semval depth --methods sitemap` for GR and GB. This is free and polite, with no owner gate (depth only).

- [ ] **Step 1: Write failing tests:**
  - `test_counts_per_source_year`.
  - `test_opaque_source_uses_sampled_share`.
  - `test_undated_page_not_counted`.
  - `test_report_marks_estimates`.
  - `test_depth_requests_nothing_twice_across_runs`.
- [ ] **Step 2:** FAIL → **Step 3:** implement → **Step 4:** PASS → **Step 5: Commit** `feat: archive depth command (sitemaps)`.
- [ ] **Step 6:** the controller runs it live, then commits `data/depth/*.json` and the report as `data: archive depth (sitemaps), GR GB 2005-now`.

### Task 6: Archive-index discovery (method 3) and the archived-copy fallback

**Files:**
- Create: `src/semval/sampling/discovery/wayback.py`, `src/semval/sampling/discovery/commoncrawl.py`, `tests/test_archive_discovery.py`
- Modify: `src/semval/sampling/index.py` (archived-copy fetch path), `src/semval/sampling/depth.py` (`--methods wayback,commoncrawl`)

**Interfaces:**
- **`WaybackDiscovery`** uses the CDX API: `https://web.archive.org/cdx/search/cdx?url=<host>/<prefix>*&from=YYYY&to=YYYY&output=json&fl=original,timestamp,statuscode,mimetype&filter=statuscode:200&filter=mimetype:text/html&collapse=urlkey`.
  - It pages with `showResumeKey`, and splits per year to keep responses small.
  - The capture timestamp is not a publication date: `date_kind="none"`, unless the URL path has a date.
- **`CommonCrawlDiscovery`** uses the `https://index.commoncrawl.org/collinfo.json` crawl list, then queries each crawl's CDX with `url=<host>/<prefix>*&output=json`.
  - Crawls are limited to the window, and duplicate URLs are collapsed by canonical form.
- **Both:**
  - They are polite: robots.txt of the archive host, at least 5 s between requests, and one in flight.
  - **429/503** → exponential back-off: 30 s, doubling up to 10 min, then stop for that run and record the attempt as transient.
- **Archived-copy fallback:** `IndexedFetcher.get_or_archived(url)`.
  - **When:** the live fetch is `GONE`, the source is `is_open`, and a Wayback capture exists.
  - **What it fetches:** `https://web.archive.org/web/<timestamp>id_/<original>`, the raw capture.
  - **Checks:** the same not-free, challenge and paywall checks as a live page.
  - **Recording:** status `OK` with `archived=True`.

- [ ] **Step 1: Write failing tests:**
  - `test_wayback_cdx_parsed_and_paged`.
  - `test_commoncrawl_crawls_limited_to_window`.
  - `test_archive_429_backs_off_and_marks_transient`.
  - `test_archived_copy_used_only_when_live_gone`.
  - `test_archived_copy_paywall_stub_skipped`.
  - `test_methods_merge_with_sitemap_in_index`.
- [ ] **Step 2:** FAIL → **Step 3:** implement → **Step 4:** PASS → **Step 5: Commit** `feat: archive-index discovery and archived-copy fallback`.
- [ ] **Step 6:** the controller runs `semval depth --methods sitemap,wayback,commoncrawl` live; the sitemaps are cached, so sitemap work is not repeated. It commits as `data: archive depth (sitemaps + archives)`.

### Task 7: Method comparison and thin-year report

**Files:**
- Modify: `src/semval/sampling/depth.py` (comparison section), `docs/research/archive-depth.md` (regenerated), `tests/test_depth.py`

**What it produces:**
- **Per source and year:** opinion URLs found by sitemap only, by archives only, and by both; plus totals per country-year and the gain from method 3 as a count and a percentage.
- **A "thin country-years" list:** country-years where the estimated fetchable opinion count, after expected losses, is under 50.
  - The expected loss rate comes from the parse checks and the sampled fetches.

- [ ] **Step 1: Write failing tests:**
  - `test_method_gain_table`.
  - `test_thin_years_listed_with_expected_losses`.
- [ ] **Step 2:** FAIL → **Step 3:** implement → **Step 4:** PASS → regenerate the report → **Step 5: Commit** `feat: method comparison and thin-year report`.

### Task 8: Thin-year targeted work

**Files:** decided by the Task 7 report: new registry rows and crawl configs, and `src/semval/sampling/adapters/<source>.py` with tests for any hand-written adapter.

**What it does:** for each thin country-year, in order of shortfall:
1. Look for more sources covering those years: registry candidates not yet configured, or new desk research.
2. Write a hand-written adapter for a valuable source the generic adapter could not parse, following the existing adapter pattern, with fixture tests.
3. Re-run depth for the affected sources only.

**Stop when** every country-year reaches 50, or the remaining options are exhausted. The leftovers are recorded as thin in `archive-depth.md`, which is the owner's (c)-then-(a) rule.

- [ ] **Step 1:** work the list. Each new adapter is its own commit: `feat: <source> adapter`.
- [ ] **Step 2:** re-run depth and regenerate the report. **Commit** `data: archive depth after thin-year work`.

### Task 9: Pool collection command, then STOP for approval

**Files:**
- Create: `src/semval/sampling/pool.py`, `tests/test_pool.py`
- Modify: `src/semval/cli.py` (`semval pool collect`, `semval pool plan`)

**Interfaces:**
- **`semval pool plan --countries GR GB --since 2005 --until 2026 --per-year 300 --max-source-share 0.4`**:
  - prints per country-year the targets per source (spread across months), the pages expected to be fetched (from the loss rates), and the estimated hours from the per-host delays with hosts in parallel;
  - writes `data/pool/plan.json`;
  - makes no article fetches.
- **`semval pool collect --plan data/pool/plan.json`**:
  - **Fetching:** through `IndexedFetcher` (and the archived fallback), with hosts in parallel (one worker per host) and opinion genres only.
  - **Committed output:** `data/pool/pool-v0.yaml`, a `SampleManifest` with references only and per-source-year stats.
  - **Resumable:** it stops and resumes from the index.

- [ ] **Step 1: Write failing tests:**
  - `test_plan_caps_source_share`.
  - `test_plan_spreads_months`.
  - `test_collect_parallel_hosts_sequential_per_host` (with a fake clock).
  - `test_collect_resumes_without_refetch`.
  - `test_pool_manifest_has_no_titles_or_text`.
- [ ] **Step 2:** FAIL → **Step 3:** implement → **Step 4:** PASS → **Step 5: Commit** `feat: pool plan and collection commands`.
- [ ] **Step 6 (controller):** run `semval pool plan`, commit `data/pool/plan.json`, and **STOP**. Show the owner the per-country-year targets, the sources and the estimated hours, and ask for approval before `pool collect`.
