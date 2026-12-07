# Source Expansion and Article Pool — Design

Date: 2026-11-24
Status: draft for owner approval
Parent: `docs/superpowers/specs/2026-11-18-semantic-values-design.md` (work order step 5, the thin slice)

## 1. Intent

The first end-to-end slice covers Greece and the UK, 2005–now, yearly. It tags **50 articles per country per year**. A chart page with value and stance dropdowns comes after a tagging run the owner approves; it is not part of this design.

Fifty articles a year are only as good as the pool they are drawn from. Today we have crawlers for just six sources (Guardian, Evening Standard, The Conversation; To Vima, Ta Nea, EfSyn), and some of those start late. For example, Greece before 2008 rests on Ta Nea alone.

The owner wants:
- **Many more sources:** many more candidates and many more crawlers.
- **A large pool:** many more than 50 articles per country-year, so the 50 can be drawn across sources and months.
- **No duplicate fetches.**

**Owner, 2026-11-24:** "do both 2 and 3. Start with 2 and when done implement 3 and measure how much each adds. Be careful not to fetch duplicate urls."
- Method 2 is a generic crawler configured per source (sitemaps + structured data + text extraction).
- Method 3 is web-archive indexes (Internet Archive, Common Crawl) for URL discovery.

## 2. Goals, non-goals, anti-goals

**Goals**

1. **Candidate research.** A broad desk search for Greek and UK newspaper and magazine sources, especially for opinion, columns, letters and editorials.
   - Each candidate is assessed under the source-use rule (parent §3) and added to `data/sources/sources.yaml` with evidence.
   - Aim for at least 15 new candidates per country assessed, usable or not. Record why the excluded ones are excluded.
2. **Generic crawler (method 2).** A config-driven adapter. Adding a source is a config block, not code.
   - **Discovery:** the site's sitemaps (from robots.txt `Sitemap:` lines or explicit URLs), walked through sitemap indexes and filtered by URL patterns for opinion-type sections.
   - **Parsing:** publication date, title, author and section from JSON-LD (existing `jsonld.py`), with meta-tag fallbacks. The body comes from JSON-LD `articleBody` when present, else a main-text extraction library.
   - **Hand-written adapters:** the existing six keep working. New hand-written adapters are only for sites the generic one cannot handle; record why.
3. **Archive-depth check (free, no article fetches beyond a small parse check).**
   - For every crawlable source: the number of opinion-type article URLs per year, 2005–now, from method 2.
   - Then the same from method 3. Report: per source and year, URLs found by sitemaps, by archive indexes only, and by both.
   - Output: `docs/research/archive-depth.md` (regenerable by a command).
4. **Archive-index discovery (method 3).** Discovery from the Internet Archive CDX API and the Common Crawl URL index, per source domain and URL pattern.
   - The text is fetched politely from the live site.
   - If the live page is gone (404/410), the archived copy is fetched from the Internet Archive instead, recorded as such.
5. **No duplicates.** One URL index for the whole pool:
   - **Canonical URLs:** lowercased scheme and host; `www.` and the `amp`/mobile variants folded; tracking parameters (`utm_*`, `fbclid`, `gclid` …) and fragments dropped; trailing slash normalised; `rel=canonical` from the page honoured once fetched.
   - **Fetch once:** a canonical URL is fetched at most once, ever, across sources, discovery methods and re-runs, unless a re-fetch is explicitly asked for.
   - **Content duplicates:** the same text under two URLs (syndication, URL changes) is detected by a normalised-text hash, and only the first is kept in the pool.
6. **Article pool (collection, owner-gated).**
   - Fetch and parse candidate articles into a pool: references plus local raw text, balanced across sources and months per country-year, up to a target size.
   - **The owner approves the collection run** (sources, target size, estimated hours) before it starts.
   - Later, the 50-per-year tagging sample is drawn from the pool, stratified by source. That is the next design.

**Non-goals**
- Tagging, aggregation, the chart page and the survey check. That is the next design, after the owner approves a tagging run.
- Countries other than GR/GB, and years before 2005.
- Forums (out of scope for v0).

**Anti-goals** (failure even if it "works")
- Breaking the source-use rule: robots.txt for our user-agent, Crawl-delay or the default 5 s per host, `isAccessibleForFree: false` skipped, no bot-challenge circumvention, no paywall circumvention, honest user-agent, TDM reservations honoured.
- Committing raw article text or titles. Only references, title hashes and counts are committed, as today.
- A pool dominated by one source, or by one month of a year.
- Hammering archive.org or Common Crawl. Their own rate limits and robots rules apply, with one request at a time per host.

## 3. Constraints

- **Python, and general and swappable:** discovery methods and parsers sit behind small interfaces, so a new discovery method or parser plugs in without touching the others. Closed reused strings are `StrEnum`/`Literal`.
- **Free:** no paid API calls in this design. The owner asks before any spend.
- **Ask before collecting:** the depth check runs without asking (it is cheap and polite). The pool collection run needs the owner's go-ahead.
- **New dependency allowed:** a maintained main-text extractor, e.g. `trafilatura` (licence checked, Apache-2.0 / GPL-compatible as appropriate). The choice is the builder's.
- **Existing behaviour:** `semval sample` and the existing six adapters keep working; `thin-slice-v0` and `owner-set-v0` stay valid.

## 4. Approaches considered

1. **One hand-written crawler per site** (today's pattern): cleanest text, but about half a day per site and fragile. It does not scale.
2. **Generic config-driven crawler (chosen first).** Sitemaps + JSON-LD + an extraction library; one config block per source.
3. **Web-archive indexes for discovery (chosen second, measured).** It reaches years whose sitemaps are missing or pruned.

The owner chose 2 then 3, measuring the gain of each.

## 5. Decided how

- **Source configuration** lives with the registry: an optional `crawl:` block on a source row in `data/sources/sources.yaml`, or a sibling file keyed by source id (builder's call). It holds:
  - discovery hints (sitemap URLs, URL include/exclude regexes for opinion sections);
  - genre mapping (from URL section or JSON-LD `articleSection` to `Genre`);
  - language;
  - a per-source politeness override if the site's robots.txt asks for more.
- **Discovery methods:** `sitemap` and `archive_index`, with sub-kinds `wayback` and `commoncrawl`. Each yields `(canonical_url, date | None, method)`. The URL index records **every method that found a URL**, which makes the "how much each adds" table exact.
- **Dates:** from the sitemap `lastmod` or news `publication_date`, then the URL path date, then JSON-LD `datePublished` after fetch. A URL without a date before fetch can still be fetched; its year comes from the page.
- **Opinion filter:** URL patterns first (cheap), confirmed by the page's section or JSON-LD after fetch. News reports are kept only when tagged as genre `news` (second tier, parent §3), and are not counted toward the opinion pool.
- **Pool storage:**
  - committed: references (id, source, canonical URL, date, country, language, genre, title hash, text hash, discovery methods);
  - git-ignored: raw text, as today, in `data/raw/`;
  - the URL index is a local file that survives re-runs. Its committed form is the reference list.

## 5a. Owner answers (2026-11-24)

- **Opinion only.**
  - The pool holds only opinion, columns, letters and editorials.
  - News URLs are counted in the depth report but never fetched for the pool.
  - The §5 sentence about keeping news reports is superseded.
- **Thin country-years: first (c), then (a).**
  - A country-year that cannot reach 50 opinion articles after methods 2 and 3 gets targeted work before collection: hand-written adapters, or more candidate sources for that country and those years.
  - Whatever is still short after that is kept and marked as thin. The chart shows the real count and marks the year.

## 5b. Builder's calls (the owner can override)

- **Archived copies** follow the origin site's rules.
  - Only sources that are usable and not opted out get the fallback; this is already the pool's precondition.
  - Each snapshot passes the same not-free, paywall and challenge checks as a live page, and is skipped if it fails.
  - The archive host's own robots.txt and rate limits apply too.
- **The URL index is backfilled.**
  - It starts from every URL already fetched: the HTTP cache, the `data/raw` documents, and the committed sample references.
  - The existing six adapters also go through the index, so nothing is fetched twice by any route.
- **Failed fetches.**
  - **Permanent outcomes are never retried:** not found or gone, not free, bot challenge, robots-disallowed, out of scope.
  - **Transient failures** (5xx, timeouts, connection errors) get up to 3 retries, on later runs.
- **Depth counts.**
  - Where a source's URLs name the section, opinion URLs are counted from the URLs alone.
  - Where they don't (opaque ids), a small fetched sample per source-year estimates the opinion share and checks the dates. Default 5 pages; it is never re-fetched and its pages count toward the pool.
  - The report marks which numbers are counts and which are estimates.
  - Sitemap `lastmod` is not trusted as the publication date when a better date exists.
- **Sequencing.** Method 2 is built and its depth measured; then method 3 is built and measured; then the "how much each adds" table is produced.
  - The thin-year targeted work (5a) follows.
  - Then the owner is asked to approve the collection run.
- **Pool target, proposed at approval time:** up to 300 opinion articles per country-year, no single source above 40% of a country-year, spread across months.

## 6. Left to the builder

- File layout and module names.
- The sitemap and archive client details.
- The text-extraction library.
- The exact canonicalisation rules beyond those listed.
- The depth-check report layout.
- How "balanced across sources and months" is computed for the pool.
- Which candidate sites get a hand-written adapter (only when the generic one fails, with a recorded reason).
