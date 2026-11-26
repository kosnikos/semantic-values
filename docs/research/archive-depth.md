# Archive depth

Opinion-type article URLs per year, found by discovery method(s) sitemap, listing, paged, from 2005-01-01 to 2026-11-26. Generated 2026-11-26 by `semval depth`; the counts are in `data/depth/2026-11-26-sitemap+listing+paged.json`, and `semval depth --report-only data/depth/2026-11-26-sitemap+listing+paged.json` regenerates this page from them.

How to read the numbers:

- **All URLs**: distinct article URLs (by canonical URL) the source's sitemaps (and day listings, paginated listings, archives) list with a date in that year. News URLs are counted here, never fetched for the pool.
- **Opinion URLs**: those whose URL path passes the source's `include` and `genre_rules`.
- **`~n` is an estimate.** Either the source has more than 24 dated sitemaps of one series in a year, so an evenly spread sample of them was read and the counts scaled up; or its URLs do not name the section (opaque URLs, or no URL classified as opinion that year), so up to 5 pages that year were fetched, judged by the source's adapter, and the opinion count is the year's URLs times the opinion share (the *Sampled* column, opinion/judged).
- **`?`**: an estimate was needed, but no sampled page could be judged.
- **Listing**: for a source whose hand-written adapter has a day listing (one page per day), 24 day pages per year, evenly spread, are read; each URL on them is dated by the date in its URL path if it has one, else by its listing day (date kind `listing`, below a date in the URL path, above a sitemap's period); a page whose URLs are all dated more than a day away from the day asked for is another day's listing (a redirect) and counts 0. The year's counts are scaled by the days in the year (up to the end of the window) over the days read, marked `~` when fewer days were read. A day with no listing (404) counts 0; three failed day pages in a row stop the source's listing (**error**); the year it stopped in is then not scaled (*YYYY unscaled* in the cell): its listing URLs count once each, a floor rather than an estimate of the year, and later years are not read. The cell gives the distinct URLs found and the days read; `n/a`: the adapter has no day listing. A URL found by a sitemap and a listing counts once.
- **Paged listing**: for a source whose hand-written adapter has a paginated section listing (page 1 newest, the last page oldest), the last page is found (pages 1, 2, 4, 8, ... then bisection; or the first page wholly older than the window), then the pages holding each year by binary search on page dates (a page's date is the median date of its items); 12 pages per year, evenly spread over the year's range, are read. Each URL on them is dated by the date in its URL path if it has one, else by the date the listing shows (date kind `listing`). The year's counts are scaled by the pages in the year's range over the pages read, marked `~` when fewer were read. A URL with no date at all is counted undated (*N undated* in the cell). Three failed pages in a row stop the source's paged listing (**error**); a year cut short is not scaled (*YYYY unscaled*), a floor rather than an estimate. The cell gives the distinct URLs found and the pages read (searches included); `n/a`: the adapter has no paginated listing. A URL found by several methods counts once.
- **Dated by**: a URL with no date of its own takes the period its archive sitemap is named for (date kind `sitemap`; for example `sitemap-articles-2009-03-05.xml` or `?yyyy=2009&mm=03`), counted as exact. A URL in a child sitemap with no dates at all takes the date of one article fetched from that child (date kind `sampled_child`): its year is an estimate, marked `~`. In a numbered series of children (`post-sitemap1.xml`, `post-sitemap2.xml`, ...), whose order (oldest or newest first, shown per source) the sampled dates tell, a child's URLs take the midpoint between its sampled date and the next child's (the last child: its neighbour's span again, up to the window end), since the sampled article is the child's first. That date is recorded on the child's URLs in the URL index (never over a better date), so the pool plan can pick them as candidates; it stays approximate, and the plan shows the share of each source-year's candidates dated this way. Any page fetched (now or earlier, by depth or the pool) puts its URL in the year of its own date.
- **Archive URLs** (when an archive method ran): the URLs the Wayback Machine (`wayback`) and Common Crawl (`commoncrawl`) capture indexes hold under the source's `archive_prefixes`, which pass its `include`/`exclude` rules; `n/a` means the source has no archive prefixes; **robots**, **challenge** or **transient** mean the archive host refused or stayed overloaded, so a later run resumes; **error** means some of its queries failed (or Common Crawl's crawl list could not be read), so the count is incomplete. Common Crawl is asked for no crawl(s) per year, so it adds URLs Wayback missed rather than covering everything.
- **first capture**: a URL that only an archive found, with no date in its URL path, is dated by its earliest capture in either archive (date kind `first_capture`). That is an upper bound on its publication date, usually within days for news, so its year is an estimate, marked `~`. A date from a sitemap, a day or paged listing, the URL path or the page itself always wins over it.
- **undated**: URLs with no publication date in the sitemap or the URL path (a sitemap `lastmod` is not a publication date). They are in no year.
- **partial paywall**: the source's articles are partly paywalled. Its URLs are counted; any page it serves as not free is skipped. The *free access* columns leave these sources out.
- **no sitemap**: no usable sitemap, so not measured by this method.
- **Method comparison**: opinion URLs found by the site's own index only (*site index only*: its sitemaps, day listings and/or paginated listings; the JSON key is `sitemap`), by the archives only (*archive only*: wayback and/or commoncrawl) or by both. *Archive gain* is the archive-only count, and that count as a share of the URLs the site index found (site index only + both); `n/a` when the site index found none. It is over the sources an archive method answered (status ok for at least one archive method): **not measured** when it answered none of a country's sources, **partly measured (k of n sources)** when it answered some, the gain then being over those k only. The note under the table names why the others were not answered. `~` marks an estimate (a scaled or sampled count; the split is scaled the same way). `–` means the JSON predates the comparison. A split scaled from a sample of more than a few thousand URLs is marked `~` too, even where the count itself is exact. The methods of a URL are all those the URL index has recorded, including earlier runs.
- **Expected loss**: the share of a source's fetched opinion-URL pages that never reach the pool (not free, gone, challenge, robots, parse error, too short, wrong genre, duplicate text; transient failures are not counted). It comes from the pages already fetched (parse checks, samples, child dating). With fewer than 5 such pages the country's median is used (*country median*); with no data at all, 30% (*assumed*).
- **Thin country-years**: *expected fetchable* = for the free sources, opinion URLs times (1 - expected loss), summed; estimates at face value, undated URLs never. Under 50 is thin. A country-year at the edge of a partial window, or in a country with no measured source, can look thin for that reason alone. Partial-paywall sources are shown but not counted, since they are not yet approved for the pool; the *with partial-paywall sources* figure shows what they would add.

## Totals by country and year

| Year | GR opinion | GR opinion (free access) | GR all URLs | GB opinion | GB opinion (free access) | GB all URLs |
|---|---|---|---|---|---|---|
| 2005 | ~5,329 | ~5,329 | ~55,384 | ~8,749 | ~7,582 | ~156,830 |
| 2006 | ~5,834 | ~5,834 | ~67,786 | ~15,413 | ~14,498 | ~208,146 |
| 2007 | ~5,853 | ~5,853 | ~83,602 | ~17,649 | ~17,087 | ~251,116 |
| 2008 | ~6,765 | ~6,765 | ~116,437 | ~19,181 | ~18,022 | ~261,434 |
| 2009 | ~10,848 | ~10,848 | ~162,444 | ~21,658 | ~19,177 | ~261,097 |
| 2010 | ~11,274 | ~11,274 | ~184,915 | ~22,512 | ~19,076 | ~284,948 |
| 2011 | ~19,939 | ~19,939 | ~190,497 | ~21,229 | ~18,428 | ~322,942 |
| 2012 | ~26,177 | ~26,177 | ~199,643 | ~20,629 | ~19,068 | ~359,066 |
| 2013 | ~39,540 | ~39,540 | ~255,923 | ~22,226 | ~21,326 | ~312,899 |
| 2014 | ~13,929 | ~13,929 | ~226,680 | ~26,963 | ~26,374 | ~321,536 |
| 2015 | ~21,618 | ~21,618 | ~304,661 | ~25,313 | ~24,870 | ~389,269 |
| 2016 | ~30,464 | ~30,464 | ~383,532 | ~25,315 | ~24,177 | ~406,710 |
| 2017 | ~25,440 | ~25,440 | ~423,739 | ~25,600 | ~23,181 | ~542,159 |
| 2018 | ~43,343 | ~43,343 | ~443,320 | ~22,803 | ~19,733 | ~540,361 |
| 2019 | ~38,746 | ~38,746 | ~470,330 | ~23,167 | ~20,455 | ~551,999 |
| 2020 | ~38,805 | ~38,805 | ~460,244 | ~25,682 | ~22,361 | ~581,690 |
| 2021 | ~40,486 | ~40,486 | ~497,432 | ~24,011 | ~20,377 | ~663,747 |
| 2022 | ~25,956 | ~25,956 | ~464,988 | ~25,920 | ~21,591 | ~750,452 |
| 2023 | ~22,470 | ~22,470 | ~442,394 | ~23,353 | ~18,936 | ~671,598 |
| 2024 | ~24,942 | ~24,942 | ~399,525 | ~21,993 | ~17,692 | ~654,287 |
| 2025 | ~27,804 | ~27,804 | ~469,717 | ~21,779 | ~17,103 | ~630,188 |
| 2026 | ~29,673 | ~29,673 | ~493,915 | ~18,188 | ~14,182 | ~511,805 |
| undated | ~1,356 | ~1,356 | 19,416 | ~230 | ~230 | 78,417 |

## Method comparison

Opinion URLs by the methods that found them, all open and partial-paywall sources.

| Year | GR site index only | GR archive only | GR both | GR total | GR archive gain | GB site index only | GB archive only | GB both | GB total | GB archive gain |
|---|---|---|---|---|---|---|---|---|---|---|
| 2005 | ~5,329 | ~0 | ~0 | ~5,329 | not measured | ~8,749 | ~0 | ~0 | ~8,749 | not measured |
| 2006 | ~5,834 | ~0 | ~0 | ~5,834 | not measured | ~15,413 | ~0 | ~0 | ~15,413 | not measured |
| 2007 | ~5,853 | ~0 | ~0 | ~5,853 | not measured | ~17,649 | ~0 | ~0 | ~17,649 | not measured |
| 2008 | ~6,765 | ~0 | ~0 | ~6,765 | not measured | ~19,181 | ~0 | ~0 | ~19,181 | not measured |
| 2009 | ~10,848 | ~0 | ~0 | ~10,848 | not measured | ~21,658 | ~0 | ~0 | ~21,658 | not measured |
| 2010 | ~11,274 | ~0 | ~0 | ~11,274 | not measured | ~22,512 | ~0 | ~0 | ~22,512 | not measured |
| 2011 | ~19,939 | ~0 | ~0 | ~19,939 | not measured | ~21,229 | ~0 | ~0 | ~21,229 | not measured |
| 2012 | ~26,177 | ~0 | ~0 | ~26,177 | not measured | ~20,629 | ~0 | ~0 | ~20,629 | not measured |
| 2013 | ~39,540 | ~0 | ~0 | ~39,540 | not measured | ~22,226 | ~0 | ~0 | ~22,226 | not measured |
| 2014 | ~13,929 | ~0 | ~0 | ~13,929 | not measured | ~26,963 | ~0 | ~0 | ~26,963 | not measured |
| 2015 | ~21,618 | ~0 | ~0 | ~21,618 | not measured | ~25,313 | ~0 | ~0 | ~25,313 | not measured |
| 2016 | ~30,464 | ~0 | ~0 | ~30,464 | not measured | ~25,315 | ~0 | ~0 | ~25,315 | not measured |
| 2017 | ~25,440 | ~0 | ~0 | ~25,440 | not measured | ~25,600 | ~0 | ~0 | ~25,600 | not measured |
| 2018 | ~43,343 | ~0 | ~0 | ~43,343 | not measured | ~22,803 | ~0 | ~0 | ~22,803 | not measured |
| 2019 | ~38,746 | ~0 | ~0 | ~38,746 | not measured | ~23,167 | ~0 | ~0 | ~23,167 | not measured |
| 2020 | ~38,805 | ~0 | ~0 | ~38,805 | not measured | ~25,682 | ~0 | ~0 | ~25,682 | not measured |
| 2021 | ~40,486 | ~0 | ~0 | ~40,486 | not measured | ~24,011 | ~0 | ~0 | ~24,011 | not measured |
| 2022 | ~25,956 | ~0 | ~0 | ~25,956 | not measured | ~25,920 | ~0 | ~0 | ~25,920 | not measured |
| 2023 | ~22,470 | ~0 | ~0 | ~22,470 | not measured | ~23,353 | ~0 | ~0 | ~23,353 | not measured |
| 2024 | ~24,942 | ~0 | ~0 | ~24,942 | not measured | ~21,993 | ~0 | ~0 | ~21,993 | not measured |
| 2025 | ~27,804 | ~0 | ~0 | ~27,804 | not measured | ~21,779 | ~0 | ~0 | ~21,779 | not measured |
| 2026 | ~29,673 | ~0 | ~0 | ~29,673 | not measured | ~18,188 | ~0 | ~0 | ~18,188 | not measured |
| all years | ~515,235 | ~0 | ~0 | ~515,235 | not measured | ~479,333 | ~0 | ~0 | ~479,333 | not measured |

No archive method ran, so the archive gain is not measured.

## Thin country-years

No country-year is thin: each is expected to give 50 or more.

## Sources

| Source | Country | Access | Adapter | Status | Sitemaps read | Opinion URLs | All URLs | Listing | Paged listing | Expected loss |
|---|---|---|---|---|---|---|---|---|---|---|
| [gb-guardian-website](#gb-guardian-website) | GB | free | hand-written | ok | 2 | ~148,706 | ~149,154 | ok 9,796 URLs (528 days) | n/a | 46% |
| [gb-independent](#gb-independent) | GB | partial_paywall (**partial paywall**) | generic | ok | 606 | ~12,660 | ~2,028,186 | n/a | n/a | 15% (country median) |
| [gb-inews](#gb-inews) | GB | partial_paywall (**partial paywall**) | generic | ok | 265 | ~22,243 | ~240,104 | n/a | n/a | 15% (country median) |
| [gb-evening-standard](#gb-evening-standard) | GB | free | hand-written | ok | 239 | ~5,694 | ~1,035,277 | n/a | n/a | 50% |
| [gb-conversation-uk](#gb-conversation-uk) | GB | free | hand-written | ok | 16 | 49,325 | 49,325 | n/a | n/a | 48% |
| [gb-unherd](#gb-unherd) | GB | partial_paywall (**partial paywall**) | generic | ok | 29 | ~11,128 | ~22,198 | n/a | n/a | 15% (country median) |
| [gb-mirror](#gb-mirror) | GB | partial_paywall (**partial paywall**) | generic | ok | 264 | ~7,240 | 2,291,458 | n/a | n/a | 15% (country median) |
| [gb-metro](#gb-metro) | GB | free | generic | ok | 402 | ~0 | ~993,588 | n/a | n/a | 15% (country median) |
| [gb-express](#gb-express) | GB | partial_paywall (**partial paywall**) | generic | ok | 835 | 766 | 1,473,235 | n/a | n/a | 67% |
| [gb-capx](#gb-capx) | GB | free | generic | ok | 13 | ~10,986 | ~10,989 | n/a | n/a | 0% |
| [gb-spiked](#gb-spiked) | GB | free | generic | ok | 28 | ~24,435 | 24,436 | n/a | n/a | 15% (country median) |
| [gb-labourlist](#gb-labourlist) | GB | free | generic | ok | 38 | 36,102 | 36,106 | n/a | n/a | 67% |
| [gb-walesonline](#gb-walesonline) | GB | free | generic | ok | 265 | ~2,310 | 1,042,376 | n/a | n/a | 15% (country median) |
| [gb-conservativehome](#gb-conservativehome) | GB | free | generic | ok | 64 | ~56,783 | 56,784 | n/a | n/a | 15% (country median) |
| [gb-politicalbetting](#gb-politicalbetting) | GB | free | generic | ok | 12 | 20,504 | 20,504 | n/a | n/a | 15% (country median) |
| [gb-slugger-otoole](#gb-slugger-otoole) | GB | free | hand-written | ok | 47 | ~40,887 | 40,907 | n/a | n/a | 15% (country median) |
| [gb-left-foot-forward](#gb-left-foot-forward) | GB | free | generic | ok | 27 | ~1,005 | 25,208 | n/a | n/a | 0% |
| [gb-bella-caledonia](#gb-bella-caledonia) | GB | free | generic | ok | 11 | 9,178 | 9,178 | n/a | n/a | 15% (country median) |
| [gb-the-quietus](#gb-the-quietus) | GB | free | generic | ok | 36 | ~4,809 | ~34,827 | n/a | n/a | 0% |
| [gb-line-of-best-fit](#gb-line-of-best-fit) | GB | free | generic | ok | 177 | ~3,038 | ~87,185 | n/a | n/a | 0% |
| [gb-new-humanist](#gb-new-humanist) | GB | free | hand-written | ok | 4 | ~3,518 | ~3,708 | n/a | n/a | 6% |
| [gb-ekklesia](#gb-ekklesia) | GB | free | hand-written | ok | 7 | ~4,883 | ~4,885 | n/a | n/a | 25% |
| [gb-premier-christianity](#gb-premier-christianity) | GB | free | hand-written | ok | 1 | 0 | 0 | n/a | n/a | 15% (country median) |
| [gb-little-white-lies](#gb-little-white-lies) | GB | free | hand-written | ok | 20 | ~561 | ~9,454 | n/a | n/a | 15% (country median) |
| [gb-the-white-review](#gb-the-white-review) | GB | free | hand-written | ok | 1 | ~496 | ~506 | n/a | n/a | 15% (country median) |
| [gb-the-voice](#gb-the-voice) | GB | free | generic | ok | 19 | ~520 | 17,293 | n/a | n/a | 15% (country median) |
| [gb-loud-and-quiet](#gb-loud-and-quiet) | GB | free | generic | ok | 1 | ~706 | ~707 | n/a | n/a | 15% (country median) |
| [gb-studio-international](#gb-studio-international) | GB | free | generic | ok | 4 | ~1,080 | ~5,118 | n/a | n/a | 0% |
| [gr-tovima-website](#gr-tovima-website) | GR | free | hand-written | ok | 967 | ~55,423 | ~802,241 | n/a | n/a | 10% |
| [gr-tanea-website](#gr-tanea-website) | GR | free | hand-written | ok | 1,638 | 96,782 | 1,349,871 | n/a | n/a | 19% |
| [gr-efsyn-website](#gr-efsyn-website) | GR | free | hand-written | ok | 500 | ~49,674 | ~494,275 | n/a | n/a | 19% |
| [gr-rizospastis-website](#gr-rizospastis-website) | GR | free | hand-written | ok | 0 | ~33,867 | ~33,867 | ok 2,231 URLs (528 days) | n/a | 0% (country median) |
| [gr-protagon](#gr-protagon) | GR | free | hand-written | ok | 259 | ~30,005 | ~257,467 | n/a | n/a | 18% |
| [gr-eleftherostypos](#gr-eleftherostypos) | GR | free | generic | ok | 517 | ~20,196 | ~507,438 | n/a | n/a | 0% |
| [gr-capital](#gr-capital) | GR | free | generic | ok | 265 | ~25,709 | 1,134,751 | n/a | n/a | 0% (country median) |
| [gr-huffpost-gr](#gr-huffpost-gr) | GR | free | generic | ok | 152 | ~1,929 | ~298,967 | n/a | n/a | 0% |
| [gr-dimokratia](#gr-dimokratia) | GR | free | generic | ok | 347 | ~14,386 | ~172,603 | n/a | n/a | 0% |
| [gr-estia](#gr-estia) | GR | free | generic | ok | 86 | ~5,703 | ~15,043 | n/a | n/a | 0% |
| [gr-ot](#gr-ot) | GR | free | generic | ok | 232 | ~7,428 | 230,103 | n/a | n/a | 0% (country median) |
| [gr-liberal](#gr-liberal) | GR | free | generic | ok | 132 | ~26,343 | ~620,695 | n/a | n/a | 0% |
| [gr-in-gr](#gr-in-gr) | GR | free | hand-written | ok | 4 | ~19,703 | ~22,493 | n/a | ok 6,883 URLs (350 pages) | 0% (country median) |
| [gr-lifo](#gr-lifo) | GR | free | hand-written | ok | 0 | ~8,765 | ~9,972 | n/a | ok 5,152 URLs (315 pages) | 0% (country median) |
| [gr-eleftheria-larissa](#gr-eleftheria-larissa) | GR | free | generic | ok | 428 | ~23,420 | ~426,183 | n/a | n/a | 5% |
| [gr-haniotika-nea](#gr-haniotika-nea) | GR | free | generic | ok | 179 | ~97,258 | ~440,555 | n/a | n/a | 0% |
| [gr-eleftherotypia](#gr-eleftherotypia) | GR | free | hand-written | **no sitemap** | 0 | 0 | 0 | n/a | n/a | 0% (country median) |

## gb-guardian-website

The Guardian website (theguardian.com) (GB, free, hand-written adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2006 | ~8,136 | ~8,136 |  |  | ~8,136 | ~0 | ~0 |
| 2007 | ~10,463 | ~10,463 |  |  | ~10,463 | ~0 | ~0 |
| 2008 | ~10,873 | ~10,873 |  |  | ~10,873 | ~0 | ~0 |
| 2009 | ~7,741 | ~7,741 |  |  | ~7,741 | ~0 | ~0 |
| 2010 | ~7,924 | ~7,924 |  |  | ~7,924 | ~0 | ~0 |
| 2011 | ~6,920 | ~6,920 |  |  | ~6,920 | ~0 | ~0 |
| 2012 | ~7,838 | ~7,838 |  |  | ~7,838 | ~0 | ~0 |
| 2013 | ~9,064 | ~9,064 |  |  | ~9,064 | ~0 | ~0 |
| 2014 | ~8,456 | ~8,456 |  |  | ~8,456 | ~0 | ~0 |
| 2015 | ~7,771 | ~7,771 |  |  | ~7,771 | ~0 | ~0 |
| 2016 | ~7,976 | ~7,976 |  |  | ~7,976 | ~0 | ~0 |
| 2017 | ~8,365 | ~8,365 |  |  | ~8,365 | ~0 | ~0 |
| 2018 | ~6,829 | ~6,829 |  |  | ~6,829 | ~0 | ~0 |
| 2019 | ~6,220 | ~6,220 |  |  | ~6,220 | ~0 | ~0 |
| 2020 | ~6,161 | ~6,161 |  |  | ~6,161 | ~0 | ~0 |
| 2021 | ~5,505 | ~5,505 |  |  | ~5,505 | ~0 | ~0 |
| 2022 | ~5,292 | ~5,292 |  |  | ~5,292 | ~0 | ~0 |
| 2023 | ~5,338 | ~5,338 |  |  | ~5,338 | ~0 | ~0 |
| 2024 | ~3,309 | ~3,309 |  |  | ~3,309 | ~0 | ~0 |
| 2025 | ~4,684 | ~4,684 |  |  | ~4,684 | ~0 | ~0 |
| 2026 | ~4,289 | ~3,841 |  |  | ~3,841 | ~0 | ~0 |
| undated | 0 | 0 |  |  | – | – | – |

## gb-independent

The Independent website (independent.co.uk) (GB, partial_paywall, generic adapter). **partial paywall**

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2005 | ~53,062 | ~1,110 |  | 53,062 sitemap | ~1,110 | ~0 | ~0 |
| 2006 | ~42,872 | ~806 |  | 42,872 sitemap | ~806 | ~0 | ~0 |
| 2007 | ~22,341 | ~395 |  | 22,341 sitemap | ~395 | ~0 | ~0 |
| 2008 | ~48,083 | ~778 |  | 48,083 sitemap | ~778 | ~0 | ~0 |
| 2009 | ~62,674 | ~897 |  | 62,674 sitemap | ~897 | ~0 | ~0 |
| 2010 | ~83,555 | ~1,004 |  | 83,555 sitemap | ~1,004 | ~0 | ~0 |
| 2011 | ~83,737 | ~1,110 |  | 83,737 sitemap | ~1,110 | ~0 | ~0 |
| 2012 | ~81,267 | ~1,083 |  | 81,267 sitemap | ~1,083 | ~0 | ~0 |
| 2013 | ~86,170 | ~821 |  | 86,170 sitemap | ~821 | ~0 | ~0 |
| 2014 | ~74,095 | ~517 |  | 74,095 sitemap | ~517 | ~0 | ~0 |
| 2015 | ~86,322 | ~426 |  | 86,322 sitemap | ~426 | ~0 | ~0 |
| 2016 | ~72,712 | ~366 |  | 72,712 sitemap | ~366 | ~0 | ~0 |
| 2017 | ~71,388 | ~395 |  | 71,388 sitemap | ~395 | ~0 | ~0 |
| 2018 | ~62,491 | ~289 |  | 62,476 sitemap | ~289 | ~0 | ~0 |
| 2019 | ~63,267 | ~365 |  | 63,267 sitemap | ~365 | ~0 | ~0 |
| 2020 | ~82,396 | ~168 |  | 82,396 sitemap | ~168 | ~0 | ~0 |
| 2021 | ~140,647 | ~380 |  | 140,647 sitemap | ~380 | ~0 | ~0 |
| 2022 | ~176,143 | ~395 |  | 176,143 sitemap | ~395 | ~0 | ~0 |
| 2023 | ~145,878 | ~426 |  | 145,878 sitemap | ~426 | ~0 | ~0 |
| 2024 | ~136,762 | ~305 |  | 136,762 sitemap | ~305 | ~0 | ~0 |
| 2025 | ~137,149 | ~335 |  | 137,149 sitemap | ~335 | ~0 | ~0 |
| 2026 | ~139,746 | ~289 |  | 139,222 sitemap; ~200 child sample | ~289 | ~0 | ~0 |
| undated | 75,429 | ? | 0/0 |  | – | – | – |

## gb-inews

The i Paper (inews.co.uk) (GB, partial_paywall, generic adapter). **partial paywall**

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2016 | ~8,563 | ~753 |  | 8,563 sitemap | ~753 | ~0 | ~0 |
| 2017 | ~16,121 | ~1,612 |  | 16,121 sitemap | ~1,612 | ~0 | ~0 |
| 2018 | ~24,060 | ~1,855 |  | 24,060 sitemap | ~1,855 | ~0 | ~0 |
| 2019 | ~24,272 | ~1,490 |  | 24,272 sitemap | ~1,490 | ~0 | ~0 |
| 2020 | ~25,772 | ~2,135 |  | 25,772 sitemap | ~2,135 | ~0 | ~0 |
| 2021 | ~30,690 | ~2,114 |  | 30,690 sitemap | ~2,114 | ~0 | ~0 |
| 2022 | ~30,554 | ~2,738 |  | 30,554 sitemap | ~2,738 | ~0 | ~0 |
| 2023 | ~29,763 | ~2,661 |  | 29,763 sitemap | ~2,661 | ~0 | ~0 |
| 2024 | ~22,128 | ~2,669 |  | 22,128 sitemap | ~2,669 | ~0 | ~0 |
| 2025 | ~15,908 | ~2,357 |  | 15,908 sitemap | ~2,357 | ~0 | ~0 |
| 2026 | ~12,273 | ~1,859 |  | 12,273 sitemap | ~1,859 | ~0 | ~0 |
| undated | 0 | 0 |  |  | – | – | – |

## gb-evening-standard

Evening Standard (standard.co.uk, incl. Comment) (GB, free, hand-written adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2005 | 8,221 | ~0 | 0/5 | 8,221 sitemap | ~0 | ~0 | ~0 |
| 2006 | 12,566 | ~0 | 0/5 | 12,566 sitemap | ~0 | ~0 | ~0 |
| 2007 | 27,084 | ~0 | 0/5 | 27,084 sitemap | ~0 | ~0 | ~0 |
| 2008 | 30,095 | ~0 | 0/5 | 30,095 sitemap | ~0 | ~0 | ~0 |
| 2009 | 31,079 | ~0 | 0/5 | 31,079 sitemap | ~0 | ~0 | ~0 |
| 2010 | 20,937 | 13 |  | 20,937 sitemap | 13 | 0 | 0 |
| 2011 | 19,677 | 19 |  | 19,677 sitemap | 19 | 0 | 0 |
| 2012 | 112,970 | 31 |  | 112,935 sitemap | 31 | 0 | 0 |
| 2013 | 57,729 | 47 |  | 57,729 sitemap | 47 | 0 | 0 |
| 2014 | 45,481 | 17 |  | 45,481 sitemap | 17 | 0 | 0 |
| 2015 | 43,220 | ~0 | 0/5 | 43,220 sitemap | ~0 | ~0 | ~0 |
| 2016 | 52,462 | 11 |  | 52,462 sitemap | 11 | 0 | 0 |
| 2017 | 52,297 | 1 |  | 52,297 sitemap | 1 | 0 | 0 |
| 2018 | 51,687 | 4 |  | 51,687 sitemap | 4 | 0 | 0 |
| 2019 | 51,907 | 2 |  | 51,907 sitemap | 2 | 0 | 0 |
| 2020 | 51,543 | 93 |  | 51,543 sitemap | 93 | 0 | 0 |
| 2021 | 55,304 | 923 |  | 55,304 sitemap | 923 | 0 | 0 |
| 2022 | 70,347 | 1,393 |  | 70,347 sitemap | 1,393 | 0 | 0 |
| 2023 | 74,752 | 1,327 |  | 74,752 sitemap | 1,327 | 0 | 0 |
| 2024 | 67,820 | 1,193 |  | 67,820 sitemap | 1,193 | 0 | 0 |
| 2025 | 59,455 | 488 |  | 59,455 sitemap | 488 | 0 | 0 |
| 2026 | ~38,644 | ~132 |  | 38,466 sitemap; ~178 child sample | ~132 | ~0 | ~0 |
| undated | 0 | 0 |  |  | – | – | – |

## gb-conversation-uk

The Conversation UK (theconversation.com/uk) (GB, free, hand-written adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2013 | 1,745 | 1,745 |  | 1,745 sitemap | 1,745 | 0 | 0 |
| 2014 | 4,586 | 4,586 |  | 4,586 sitemap | 4,586 | 0 | 0 |
| 2015 | 4,474 | 4,474 |  | 4,474 sitemap | 4,474 | 0 | 0 |
| 2016 | 4,086 | 4,086 |  | 4,086 sitemap | 4,086 | 0 | 0 |
| 2017 | 3,809 | 3,809 |  | 3,809 sitemap | 3,809 | 0 | 0 |
| 2018 | 3,569 | 3,569 |  | 3,569 sitemap | 3,569 | 0 | 0 |
| 2019 | 3,049 | 3,049 |  | 3,049 sitemap | 3,049 | 0 | 0 |
| 2020 | 3,124 | 3,124 |  | 3,124 sitemap | 3,124 | 0 | 0 |
| 2021 | 2,924 | 2,924 |  | 2,924 sitemap | 2,924 | 0 | 0 |
| 2022 | 2,943 | 2,943 |  | 2,943 sitemap | 2,943 | 0 | 0 |
| 2023 | 3,355 | 3,355 |  | 3,355 sitemap | 3,355 | 0 | 0 |
| 2024 | 4,086 | 4,086 |  | 4,086 sitemap | 4,086 | 0 | 0 |
| 2025 | 4,100 | 4,100 |  | 4,100 sitemap | 4,100 | 0 | 0 |
| 2026 | 3,475 | 3,475 |  | 3,475 sitemap | 3,475 | 0 | 0 |
| undated | 0 | 0 |  |  | – | – | – |

## gb-unherd

UnHerd (unherd.com) (GB, partial_paywall, generic adapter). **partial paywall**

Child sitemaps (numbered, by their sampled dates): oldest first; each child's URLs are dated by the midpoint of its sampled date and the next child's.

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2017 | 395 | 395 |  |  | 395 | 0 | 0 |
| 2018 | 896 | 896 |  |  | 896 | 0 | 0 |
| 2019 | 842 | 842 |  |  | 842 | 0 | 0 |
| 2020 | ~2,007 | ~1,005 |  | ~1,001 child sample | ~1,005 | ~0 | ~0 |
| 2021 | ~2,083 | ~1,084 |  | ~998 child sample | ~1,084 | ~0 | ~0 |
| 2022 | ~2,094 | ~1,094 |  | ~999 child sample | ~1,094 | ~0 | ~0 |
| 2023 | ~3,107 | ~1,110 |  | ~1,997 child sample | ~1,110 | ~0 | ~0 |
| 2024 | ~2,934 | ~1,182 |  | ~1,752 child sample | ~1,182 | ~0 | ~0 |
| 2025 | ~3,828 | ~1,863 |  | ~1,965 child sample | ~1,863 | ~0 | ~0 |
| 2026 | ~4,012 | ~1,657 |  | ~2,355 child sample | ~1,657 | ~0 | ~0 |
| undated | 0 | 0 |  |  | – | – | – |

## gb-mirror

Daily Mirror (mirror.co.uk, incl. Opinion and leaders) (GB, partial_paywall, generic adapter). **partial paywall**

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2005 | 38,783 | 57 |  | 38,783 sitemap | 57 | 0 | 0 |
| 2006 | 65,264 | 109 |  | 65,264 sitemap | 109 | 0 | 0 |
| 2007 | 106,500 | 167 |  | 106,500 sitemap | 167 | 0 | 0 |
| 2008 | 90,066 | 381 |  | 90,066 sitemap | 381 | 0 | 0 |
| 2009 | 77,115 | 1,584 |  | 77,115 sitemap | 1,584 | 0 | 0 |
| 2010 | 92,499 | 2,432 |  | 92,499 sitemap | 2,432 | 0 | 0 |
| 2011 | 94,576 | 1,691 |  | 94,576 sitemap | 1,691 | 0 | 0 |
| 2012 | 55,711 | 478 |  | 55,711 sitemap | 478 | 0 | 0 |
| 2013 | 60,824 | 79 |  | 60,824 sitemap | 79 | 0 | 0 |
| 2014 | 89,574 | 72 |  | 89,574 sitemap | 72 | 0 | 0 |
| 2015 | 135,649 | 17 |  | 135,649 sitemap | 17 | 0 | 0 |
| 2016 | 134,225 | 19 |  | 134,225 sitemap | 19 | 0 | 0 |
| 2017 | 117,211 | 1 |  | 117,211 sitemap | 1 | 0 | 0 |
| 2018 | 104,749 | 4 |  | 104,749 sitemap | 4 | 0 | 0 |
| 2019 | 109,160 | 2 |  | 109,160 sitemap | 2 | 0 | 0 |
| 2020 | 108,785 | ~0 | 0/5 | 108,785 sitemap | ~0 | ~0 | ~0 |
| 2021 | 118,584 | 9 |  | 118,584 sitemap | 9 | 0 | 0 |
| 2022 | 136,218 | 1 |  | 136,218 sitemap | 1 | 0 | 0 |
| 2023 | 143,015 | 9 |  | 143,015 sitemap | 9 | 0 | 0 |
| 2024 | 161,537 | 13 |  | 161,537 sitemap | 13 | 0 | 0 |
| 2025 | 145,486 | 48 |  | 145,486 sitemap | 48 | 0 | 0 |
| 2026 | 105,927 | 67 |  | 105,927 sitemap | 67 | 0 | 0 |
| undated | 0 | 0 |  |  | – | – | – |

## gb-metro

Metro (metro.co.uk) (GB, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2011 | ~33,230 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2012 | ~35,121 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2013 | ~45,427 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2014 | ~40,682 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2015 | ~53,396 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2016 | ~71,950 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2017 | ~80,863 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2018 | ~86,125 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2019 | ~90,550 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2020 | ~87,337 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2021 | ~79,860 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2022 | ~82,338 | ~0 | 0/5 | 228 sitemap | ~0 | ~0 | ~0 |
| 2023 | ~71,601 | ~0 | 0/5 | 304 sitemap | ~0 | ~0 | ~0 |
| 2024 | ~55,371 | ~0 | 0/5 | 1,098 sitemap | ~0 | ~0 | ~0 |
| 2025 | ~46,038 | ~0 | 0/5 | 1,414 sitemap | ~0 | ~0 | ~0 |
| 2026 | ~33,699 | ~0 | 0/5 | 232 sitemap | ~0 | ~0 | ~0 |
| undated | 0 | 0 |  |  | – | – | – |

## gb-express

Daily Express (express.co.uk, incl. Comment) (GB, partial_paywall, generic adapter). **partial paywall**

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2017 | 142,620 | 16 |  | 142,620 sitemap | 16 | 0 | 0 |
| 2018 | 160,329 | 26 |  | 160,329 sitemap | 26 | 0 | 0 |
| 2019 | 152,946 | 13 |  | 152,946 sitemap | 13 | 0 | 0 |
| 2020 | 151,440 | 13 |  | 151,440 sitemap | 13 | 0 | 0 |
| 2021 | 160,860 | 47 |  | 160,860 sitemap | 47 | 0 | 0 |
| 2022 | 167,647 | 101 |  | 167,647 sitemap | 101 | 0 | 0 |
| 2023 | 130,913 | 211 |  | 130,913 sitemap | 211 | 0 | 0 |
| 2024 | 139,343 | 132 |  | 139,343 sitemap | 132 | 0 | 0 |
| 2025 | 153,435 | 73 |  | 153,435 sitemap | 73 | 0 | 0 |
| 2026 | 113,702 | 134 |  | 113,202 sitemap | 134 | 0 | 0 |
| undated | 0 | 0 |  |  | – | – | – |

## gb-capx

CapX (capx.co, Centre for Policy Studies) (GB, free, generic adapter)

Child sitemaps (numbered, by their sampled dates): newest first; each child's URLs are dated by the midpoint of its sampled date and the next child's.

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2014 | 1 | 1 |  |  | 1 | 0 | 0 |
| 2015 | ~1,000 | ~999 |  | ~999 child sample | ~999 | ~0 | ~0 |
| 2016 | ~1,000 | ~1,000 |  | ~1,000 child sample | ~1,000 | ~0 | ~0 |
| 2017 | ~1,000 | ~1,000 |  | ~1,000 child sample | ~1,000 | ~0 | ~0 |
| 2018 | ~1,000 | ~1,000 |  | ~1,000 child sample | ~1,000 | ~0 | ~0 |
| 2019 | ~1,997 | ~1,997 |  | ~1,997 child sample | ~1,997 | ~0 | ~0 |
| 2020 | ~1,989 | ~1,988 |  | ~1,989 child sample | ~1,988 | ~0 | ~0 |
| 2021 | ~999 | ~998 |  | ~999 child sample | ~998 | ~0 | ~0 |
| 2022 | ~998 | ~998 |  | ~998 child sample | ~998 | ~0 | ~0 |
| 2023 | ~1,000 | ~1,000 |  | ~999 child sample | ~1,000 | ~0 | ~0 |
| 2024 | 1 | 1 |  |  | 1 | 0 | 0 |
| 2026 | 4 | 4 |  |  | 4 | 0 | 0 |
| undated | 0 | 0 |  |  | – | – | – |

## gb-spiked

spiked (spiked-online.com) (GB, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2005 | 712 | 712 |  |  | 712 | 0 | 0 |
| 2006 | 705 | 705 |  |  | 705 | 0 | 0 |
| 2007 | 933 | 933 |  |  | 933 | 0 | 0 |
| 2008 | 927 | 927 |  |  | 927 | 0 | 0 |
| 2009 | 856 | 856 |  |  | 856 | 0 | 0 |
| 2010 | 868 | 868 |  |  | 868 | 0 | 0 |
| 2011 | 858 | 858 |  |  | 858 | 0 | 0 |
| 2012 | 890 | 890 |  |  | 890 | 0 | 0 |
| 2013 | 934 | 934 |  |  | 934 | 0 | 0 |
| 2014 | 963 | 963 |  |  | 963 | 0 | 0 |
| 2015 | 954 | 954 |  |  | 954 | 0 | 0 |
| 2016 | 1,009 | 1,009 |  |  | 1,009 | 0 | 0 |
| 2017 | 1,212 | 1,212 |  |  | 1,212 | 0 | 0 |
| 2018 | 1,003 | 1,003 |  |  | 1,003 | 0 | 0 |
| 2019 | 1,316 | 1,316 |  |  | 1,316 | 0 | 0 |
| 2020 | 1,726 | 1,726 |  |  | 1,726 | 0 | 0 |
| 2021 | 1,781 | 1,781 |  |  | 1,781 | 0 | 0 |
| 2022 | 1,398 | 1,398 |  |  | 1,398 | 0 | 0 |
| 2023 | 1,394 | 1,394 |  |  | 1,394 | 0 | 0 |
| 2024 | 1,400 | 1,400 |  |  | 1,400 | 0 | 0 |
| 2025 | 1,379 | 1,379 |  |  | 1,379 | 0 | 0 |
| 2026 | 1,217 | 1,217 |  |  | 1,217 | 0 | 0 |
| undated | 1 | ? | 0/0 |  | – | – | – |

## gb-labourlist

LabourList (labourlist.org) (GB, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2009 | 2,142 | 2,141 |  |  | 2,141 | 0 | 0 |
| 2010 | 2,668 | 2,668 |  |  | 2,668 | 0 | 0 |
| 2011 | 2,659 | 2,659 |  |  | 2,659 | 0 | 0 |
| 2012 | 2,325 | 2,325 |  |  | 2,325 | 0 | 0 |
| 2013 | 1,992 | 1,992 |  |  | 1,992 | 0 | 0 |
| 2014 | 2,653 | 2,653 |  |  | 2,653 | 0 | 0 |
| 2015 | 2,812 | 2,812 |  |  | 2,812 | 0 | 0 |
| 2016 | 2,553 | 2,552 |  |  | 2,552 | 0 | 0 |
| 2017 | 2,341 | 2,341 |  |  | 2,341 | 0 | 0 |
| 2018 | 1,502 | 1,502 |  |  | 1,502 | 0 | 0 |
| 2019 | 1,649 | 1,649 |  |  | 1,649 | 0 | 0 |
| 2020 | 2,662 | 2,661 |  |  | 2,661 | 0 | 0 |
| 2021 | 1,767 | 1,767 |  |  | 1,767 | 0 | 0 |
| 2022 | 1,644 | 1,643 |  |  | 1,643 | 0 | 0 |
| 2023 | 1,033 | 1,033 |  |  | 1,033 | 0 | 0 |
| 2024 | 1,225 | 1,225 |  |  | 1,225 | 0 | 0 |
| 2025 | 1,069 | 1,069 |  |  | 1,069 | 0 | 0 |
| 2026 | 1,410 | 1,410 |  |  | 1,410 | 0 | 0 |
| undated | 0 | 0 |  |  | – | – | – |

## gb-walesonline

WalesOnline (walesonline.co.uk, incl. News Opinion) (GB, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2005 | 49,182 | ~0 | 0/5 | 49,182 sitemap | ~0 | ~0 | ~0 |
| 2006 | 72,570 | ~0 | 0/5 | 72,570 sitemap | ~0 | ~0 | ~0 |
| 2007 | 77,669 | ~0 | 0/5 | 77,669 sitemap | ~0 | ~0 | ~0 |
| 2008 | 73,896 | ~0 | 0/5 | 73,896 sitemap | ~0 | ~0 | ~0 |
| 2009 | 68,235 | ~0 | 0/5 | 68,235 sitemap | ~0 | ~0 | ~0 |
| 2010 | 64,698 | ~0 | 0/5 | 64,698 sitemap | ~0 | ~0 | ~0 |
| 2011 | 67,414 | ~0 | 0/5 | 67,414 sitemap | ~0 | ~0 | ~0 |
| 2012 | 46,134 | ~0 | 0/5 | 46,134 sitemap | ~0 | ~0 | ~0 |
| 2013 | 29,664 | 392 |  | 29,637 sitemap | 392 | 0 | 0 |
| 2014 | 32,704 | 598 |  | 32,704 sitemap | 598 | 0 | 0 |
| 2015 | 35,778 | 408 |  | 35,778 sitemap | 408 | 0 | 0 |
| 2016 | 32,970 | 145 |  | 32,970 sitemap | 145 | 0 | 0 |
| 2017 | 28,488 | 78 |  | 28,488 sitemap | 78 | 0 | 0 |
| 2018 | 22,822 | 127 |  | 22,822 sitemap | 127 | 0 | 0 |
| 2019 | 29,111 | 119 |  | 29,111 sitemap | 119 | 0 | 0 |
| 2020 | 36,088 | 74 |  | 36,088 sitemap | 74 | 0 | 0 |
| 2021 | 45,172 | 58 |  | 45,172 sitemap | 58 | 0 | 0 |
| 2022 | 54,070 | 54 |  | 54,070 sitemap | 54 | 0 | 0 |
| 2023 | 45,983 | 67 |  | 45,983 sitemap | 67 | 0 | 0 |
| 2024 | 45,098 | 55 |  | 45,098 sitemap | 55 | 0 | 0 |
| 2025 | 44,026 | 83 |  | 44,026 sitemap | 83 | 0 | 0 |
| 2026 | 40,604 | 52 |  | 40,390 sitemap | 52 | 0 | 0 |
| undated | 0 | 0 |  |  | – | – | – |

## gb-conservativehome

ConservativeHome (conservativehome.com) (GB, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2005 | 123 | 123 |  |  | 123 | 0 | 0 |
| 2006 | 1,442 | 1,442 |  |  | 1,442 | 0 | 0 |
| 2007 | 1,692 | 1,692 |  |  | 1,692 | 0 | 0 |
| 2008 | 1,898 | 1,898 |  |  | 1,898 | 0 | 0 |
| 2009 | 2,604 | 2,604 |  |  | 2,604 | 0 | 0 |
| 2010 | 2,639 | 2,639 |  |  | 2,639 | 0 | 0 |
| 2011 | 3,794 | 3,794 |  |  | 3,794 | 0 | 0 |
| 2012 | 4,240 | 4,240 |  |  | 4,240 | 0 | 0 |
| 2013 | 3,737 | 3,737 |  |  | 3,737 | 0 | 0 |
| 2014 | 3,252 | 3,252 |  |  | 3,252 | 0 | 0 |
| 2015 | 3,124 | 3,124 |  |  | 3,124 | 0 | 0 |
| 2016 | 2,779 | 2,779 |  |  | 2,779 | 0 | 0 |
| 2017 | 2,795 | 2,795 |  |  | 2,795 | 0 | 0 |
| 2018 | 2,836 | 2,836 |  |  | 2,836 | 0 | 0 |
| 2019 | 3,098 | 3,098 |  |  | 3,098 | 0 | 0 |
| 2020 | 2,935 | 2,935 |  |  | 2,935 | 0 | 0 |
| 2021 | 2,586 | 2,586 |  |  | 2,586 | 0 | 0 |
| 2022 | 2,389 | 2,389 |  |  | 2,389 | 0 | 0 |
| 2023 | 2,304 | 2,304 |  |  | 2,304 | 0 | 0 |
| 2024 | 2,360 | 2,360 |  |  | 2,360 | 0 | 0 |
| 2025 | 2,295 | 2,295 |  |  | 2,295 | 0 | 0 |
| 2026 | 1,861 | 1,861 |  |  | 1,861 | 0 | 0 |
| undated | 1 | ? | 0/0 |  | – | – | – |

## gb-politicalbetting

PoliticalBetting.com (politicalbetting.com) (GB, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2005 | 589 | 589 |  |  | 589 | 0 | 0 |
| 2006 | 571 | 571 |  |  | 571 | 0 | 0 |
| 2007 | 814 | 814 |  |  | 814 | 0 | 0 |
| 2008 | 1,095 | 1,095 |  |  | 1,095 | 0 | 0 |
| 2009 | 1,194 | 1,194 |  |  | 1,194 | 0 | 0 |
| 2010 | 1,247 | 1,247 |  |  | 1,247 | 0 | 0 |
| 2011 | 1,075 | 1,075 |  |  | 1,075 | 0 | 0 |
| 2012 | 1,067 | 1,067 |  |  | 1,067 | 0 | 0 |
| 2013 | 1,026 | 1,026 |  |  | 1,026 | 0 | 0 |
| 2014 | 1,064 | 1,064 |  |  | 1,064 | 0 | 0 |
| 2015 | 1,107 | 1,107 |  |  | 1,107 | 0 | 0 |
| 2016 | 1,085 | 1,085 |  |  | 1,085 | 0 | 0 |
| 2017 | 1,039 | 1,039 |  |  | 1,039 | 0 | 0 |
| 2018 | 955 | 955 |  |  | 955 | 0 | 0 |
| 2019 | 1,055 | 1,055 |  |  | 1,055 | 0 | 0 |
| 2020 | 958 | 958 |  |  | 958 | 0 | 0 |
| 2021 | 858 | 858 |  |  | 858 | 0 | 0 |
| 2022 | 890 | 890 |  |  | 890 | 0 | 0 |
| 2023 | 785 | 785 |  |  | 785 | 0 | 0 |
| 2024 | 780 | 780 |  |  | 780 | 0 | 0 |
| 2025 | 638 | 638 |  |  | 638 | 0 | 0 |
| 2026 | 612 | 612 |  |  | 612 | 0 | 0 |
| undated | 0 | 0 |  |  | – | – | – |

## gb-slugger-otoole

Slugger O'Toole (sluggerotoole.com) (GB, free, hand-written adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2005 | 6,158 | 6,158 |  |  | ~6,158 | ~0 | ~0 |
| 2006 | 3,586 | 3,586 |  |  | 3,586 | 0 | 0 |
| 2007 | 3,131 | 3,131 |  |  | 3,131 | 0 | 0 |
| 2008 | 2,987 | 2,987 |  |  | 2,987 | 0 | 0 |
| 2009 | 3,569 | 3,569 |  |  | 3,569 | 0 | 0 |
| 2010 | 3,137 | 3,137 |  |  | 3,137 | 0 | 0 |
| 2011 | 2,421 | 2,421 |  |  | 2,421 | 0 | 0 |
| 2012 | 1,751 | 1,751 |  |  | 1,751 | 0 | 0 |
| 2013 | 1,202 | 1,202 |  |  | 1,202 | 0 | 0 |
| 2014 | 1,449 | 1,449 |  |  | 1,449 | 0 | 0 |
| 2015 | 1,503 | 1,503 |  |  | 1,503 | 0 | 0 |
| 2016 | 1,314 | 1,314 |  |  | 1,314 | 0 | 0 |
| 2017 | 1,324 | 1,324 |  |  | 1,324 | 0 | 0 |
| 2018 | 948 | 948 |  |  | 948 | 0 | 0 |
| 2019 | 960 | 960 |  |  | 960 | 0 | 0 |
| 2020 | 974 | 974 |  |  | 974 | 0 | 0 |
| 2021 | 694 | 694 |  |  | 694 | 0 | 0 |
| 2022 | 852 | 852 |  |  | 852 | 0 | 0 |
| 2023 | 719 | 719 |  |  | 719 | 0 | 0 |
| 2024 | 828 | 828 |  |  | 828 | 0 | 0 |
| 2025 | 861 | 861 |  |  | 861 | 0 | 0 |
| 2026 | 519 | 519 |  |  | 519 | 0 | 0 |
| undated | 20 | ? | 0/0 |  | – | – | – |

## gb-left-foot-forward

Left Foot Forward (leftfootforward.org) (GB, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2009 | 627 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2010 | 2,147 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2011 | 2,210 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2012 | 1,787 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2013 | 1,574 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2014 | 1,369 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2015 | 1,423 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2016 | 1,234 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2017 | 1,060 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2018 | 900 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2019 | 973 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2020 | 999 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2021 | 1,076 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2022 | 1,287 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2023 | 1,537 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2024 | 1,641 | ~656 | 2/5 |  | ~656 | ~0 | ~0 |
| 2025 | 1,747 | ~349 | 1/5 |  | ~349 | ~0 | ~0 |
| 2026 | 1,617 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| undated | 0 | 0 |  |  | – | – | – |

## gb-bella-caledonia

Bella Caledonia (bellacaledonia.org.uk) (GB, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2007 | 6 | 6 |  |  | 6 | 0 | 0 |
| 2008 | 13 | 13 |  |  | 13 | 0 | 0 |
| 2009 | 57 | 57 |  |  | 57 | 0 | 0 |
| 2010 | 142 | 142 |  |  | 142 | 0 | 0 |
| 2011 | 364 | 364 |  |  | 364 | 0 | 0 |
| 2012 | 409 | 409 |  |  | 409 | 0 | 0 |
| 2013 | 509 | 509 |  |  | 509 | 0 | 0 |
| 2014 | 821 | 821 |  |  | 821 | 0 | 0 |
| 2015 | 667 | 667 |  |  | 667 | 0 | 0 |
| 2016 | 730 | 730 |  |  | 730 | 0 | 0 |
| 2017 | 754 | 754 |  |  | 754 | 0 | 0 |
| 2018 | 527 | 527 |  |  | 527 | 0 | 0 |
| 2019 | 559 | 559 |  |  | 559 | 0 | 0 |
| 2020 | 815 | 815 |  |  | 815 | 0 | 0 |
| 2021 | 675 | 675 |  |  | 675 | 0 | 0 |
| 2022 | 395 | 395 |  |  | 395 | 0 | 0 |
| 2023 | 374 | 374 |  |  | 374 | 0 | 0 |
| 2024 | 419 | 419 |  |  | 419 | 0 | 0 |
| 2025 | 442 | 442 |  |  | 442 | 0 | 0 |
| 2026 | 500 | 500 |  |  | 500 | 0 | 0 |
| undated | 0 | 0 |  |  | – | – | – |

## gb-the-quietus

The Quietus (thequietus.com) (GB, free, generic adapter)

Child sitemaps (numbered, by their sampled dates): oldest first; each child's URLs are dated by the midpoint of its sampled date and the next child's.

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2008 | ~1,000 | ~187 |  | ~1,000 child sample | ~187 | ~0 | ~0 |
| 2009 | ~2,001 | ~287 |  | ~2,000 child sample | ~287 | ~0 | ~0 |
| 2010 | ~1,999 | ~410 |  | ~1,999 child sample | ~410 | ~0 | ~0 |
| 2011 | ~1,001 | ~190 |  | ~1,000 child sample | ~190 | ~0 | ~0 |
| 2012 | ~3,000 | ~367 |  | ~2,999 child sample | ~367 | ~0 | ~0 |
| 2013 | ~2,003 | ~251 |  | ~1,999 child sample | ~251 | ~0 | ~0 |
| 2014 | ~3,995 | ~596 |  | ~3,995 child sample | ~596 | ~0 | ~0 |
| 2015 | ~1,003 | ~169 |  | ~1,000 child sample | ~169 | ~0 | ~0 |
| 2016 | ~2,999 | ~356 |  | ~2,998 child sample | ~356 | ~0 | ~0 |
| 2017 | ~2,999 | ~312 |  | ~2,999 child sample | ~312 | ~0 | ~0 |
| 2018 | ~1,998 | ~318 |  | ~1,997 child sample | ~318 | ~0 | ~0 |
| 2019 | ~1,001 | ~95 |  | ~1,000 child sample | ~95 | ~0 | ~0 |
| 2020 | ~2,999 | ~412 |  | ~2,998 child sample | ~412 | ~0 | ~0 |
| 2021 | ~1,000 | ~118 |  | ~999 child sample | ~118 | ~0 | ~0 |
| 2022 | ~1,999 | ~187 |  | ~1,999 child sample | ~187 | ~0 | ~0 |
| 2023 | ~1,000 | ~100 |  | ~1,000 child sample | ~100 | ~0 | ~0 |
| 2024 | 4 | 2 |  |  | 2 | 0 | 0 |
| 2025 | ~1,999 | ~329 |  | ~1,999 child sample | ~329 | ~0 | ~0 |
| 2026 | ~827 | ~123 |  | ~827 child sample | ~123 | ~0 | ~0 |
| undated | 0 | 0 |  |  | – | – | – |

## gb-line-of-best-fit

The Line of Best Fit (thelineofbestfit.com) (GB, free, generic adapter)

Child sitemaps (numbered, by their sampled dates): newest first; each child's URLs are dated by the midpoint of its sampled date and the next child's.

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2006 | ~408 | ~32 |  | ~408 child sample | ~32 | ~0 | ~0 |
| 2007 | ~481 | ~46 |  | ~478 child sample | ~46 | ~0 | ~0 |
| 2008 | ~501 | ~42 |  | ~500 child sample | ~42 | ~0 | ~0 |
| 2009 | ~499 | ~25 |  | ~499 child sample | ~25 | ~0 | ~0 |
| 2010 | ~488 | ~28 |  | ~487 child sample | ~28 | ~0 | ~0 |
| 2011 | ~2,978 | ~127 |  | ~2,978 child sample | ~127 | ~0 | ~0 |
| 2012 | ~4,463 | ~147 |  | ~4,462 child sample | ~147 | ~0 | ~0 |
| 2013 | ~8,908 | ~119 |  | ~8,907 child sample | ~119 | ~0 | ~0 |
| 2014 | ~7,943 | ~140 |  | ~7,942 child sample | ~140 | ~0 | ~0 |
| 2015 | ~6,440 | ~57 |  | ~6,439 child sample | ~57 | ~0 | ~0 |
| 2016 | ~4,966 | ~13 |  | ~4,965 child sample | ~13 | ~0 | ~0 |
| 2017 | ~4,443 | ~29 |  | ~4,442 child sample | ~29 | ~0 | ~0 |
| 2018 | ~4,479 | ~46 |  | ~4,479 child sample | ~46 | ~0 | ~0 |
| 2019 | ~5,944 | ~210 |  | ~5,943 child sample | ~210 | ~0 | ~0 |
| 2020 | ~5,987 | ~258 |  | ~5,987 child sample | ~258 | ~0 | ~0 |
| 2021 | ~5,438 | ~220 |  | ~5,437 child sample | ~220 | ~0 | ~0 |
| 2022 | ~4,958 | ~212 |  | ~4,957 child sample | ~212 | ~0 | ~0 |
| 2023 | ~4,458 | ~255 |  | ~4,457 child sample | ~255 | ~0 | ~0 |
| 2024 | ~3,957 | ~255 |  | ~3,956 child sample | ~255 | ~0 | ~0 |
| 2025 | ~3,479 | ~308 |  | ~3,478 child sample | ~308 | ~0 | ~0 |
| 2026 | ~3,001 | ~239 |  | ~3,000 child sample | ~239 | ~0 | ~0 |
| undated | 2,966 | 230 |  |  | 230 | 0 | 0 |

## gb-new-humanist

New Humanist (newhumanist.org.uk) (GB, free, hand-written adapter)

Child sitemaps (numbered, by their sampled dates): newest first; each child's URLs are dated by the midpoint of its sampled date and the next child's.

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2011 | 1 | ~1 | 1/1 |  | ~1 | ~0 | ~0 |
| 2012 | 1 | ~1 | 1/1 |  | ~1 | ~0 | ~0 |
| 2013 | 306 | ~306 | 5/5 |  | ~306 | ~0 | ~0 |
| 2014 | ~948 | ~758 | 4/5 | ~786 child sample | ~758 | ~0 | ~0 |
| 2015 | 52 | ~52 | 5/5 |  | ~52 | ~0 | ~0 |
| 2016 | 47 | ~47 | 5/5 |  | ~47 | ~0 | ~0 |
| 2017 | 38 | ~38 | 5/5 |  | ~38 | ~0 | ~0 |
| 2018 | 35 | ~35 | 5/5 |  | ~35 | ~0 | ~0 |
| 2019 | 41 | ~41 | 5/5 |  | ~41 | ~0 | ~0 |
| 2020 | 57 | ~57 | 5/5 |  | ~57 | ~0 | ~0 |
| 2021 | 51 | ~51 | 5/5 |  | ~51 | ~0 | ~0 |
| 2022 | ~2,036 | ~2,036 | 5/5 | ~1,994 child sample | ~2,036 | ~0 | ~0 |
| 2023 | 38 | ~38 | 5/5 |  | ~38 | ~0 | ~0 |
| 2024 | 36 | ~36 | 5/5 |  | ~36 | ~0 | ~0 |
| 2025 | 15 | ~15 | 5/5 |  | ~15 | ~0 | ~0 |
| 2026 | 6 | ~6 | 4/4 |  | ~6 | ~0 | ~0 |
| undated | 0 | 0 |  |  | – | – | – |

## gb-ekklesia

Ekklesia (ekklesia.co.uk) (GB, free, hand-written adapter)

Child sitemaps (numbered, by their sampled dates): oldest first; each child's URLs are dated by the midpoint of its sampled date and the next child's.

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2006 | 26 | 26 |  |  | 26 | 0 | 0 |
| 2007 | 2 | 2 |  |  | 2 | 0 | 0 |
| 2012 | 2 | 2 |  |  | 2 | 0 | 0 |
| 2014 | ~999 | ~998 |  | ~998 child sample | ~998 | ~0 | ~0 |
| 2015 | 1 | 1 |  |  | 1 | 0 | 0 |
| 2016 | ~999 | ~999 |  | ~999 child sample | ~999 | ~0 | ~0 |
| 2017 | ~1 | ~0 | 0/1 | ~1 child sample | ~0 | ~0 | ~0 |
| 2019 | 1 | 1 |  |  | 1 | 0 | 0 |
| 2021 | ~868 | ~868 |  | ~82 child sample | ~868 | ~0 | ~0 |
| 2022 | 759 | 759 |  |  | 759 | 0 | 0 |
| 2023 | 737 | 737 |  |  | 737 | 0 | 0 |
| 2024 | 489 | 489 |  |  | 489 | 0 | 0 |
| 2025 | 1 | 1 |  |  | 1 | 0 | 0 |
| undated | 0 | 0 |  |  | – | – | – |

## gb-premier-christianity

Premier Christianity (premierchristianity.com) (GB, free, hand-written adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| undated | 0 | 0 |  |  | – | – | – |

## gb-little-white-lies

Little White Lies (lwlies.com) (GB, free, hand-written adapter)

Child sitemaps (numbered, by their sampled dates): newest first; each child's URLs are dated by the midpoint of its sampled date and the next child's.

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2013 | 1 | 1 |  |  | 1 | 0 | 0 |
| 2014 | ~454 | ~18 |  | ~454 child sample | ~18 | ~0 | ~0 |
| 2015 | ~500 | ~33 |  | ~500 child sample | ~33 | ~0 | ~0 |
| 2016 | ~1,000 | ~74 |  | ~1,000 child sample | ~74 | ~0 | ~0 |
| 2017 | ~1,499 | ~83 |  | ~1,499 child sample | ~83 | ~0 | ~0 |
| 2018 | ~501 | ~28 |  | ~500 child sample | ~28 | ~0 | ~0 |
| 2019 | ~1,000 | ~54 |  | ~1,000 child sample | ~54 | ~0 | ~0 |
| 2020 | ~999 | ~42 |  | ~999 child sample | ~42 | ~0 | ~0 |
| 2021 | ~501 | ~18 |  | ~500 child sample | ~18 | ~0 | ~0 |
| 2022 | ~999 | ~75 |  | ~999 child sample | ~75 | ~0 | ~0 |
| 2023 | ~501 | ~38 |  | ~500 child sample | ~38 | ~0 | ~0 |
| 2024 | ~499 | ~45 |  | ~499 child sample | ~45 | ~0 | ~0 |
| 2025 | ~500 | ~22 |  | ~499 child sample | ~22 | ~0 | ~0 |
| 2026 | ~500 | ~30 |  | ~494 child sample | ~30 | ~0 | ~0 |
| undated | 0 | 0 |  |  | – | – | – |

## gb-the-white-review

The White Review (thewhitereview.org) (GB, free, hand-written adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2013 | 1 | 1 |  |  | 1 | 0 | 0 |
| 2015 | 1 | 1 |  |  | 1 | 0 | 0 |
| 2022 | 1 | 1 |  |  | 1 | 0 | 0 |
| 2024 | ~503 | ~493 |  | ~503 child sample | ~493 | ~0 | ~0 |
| undated | 0 | 0 |  |  | – | – | – |

## gb-the-voice

The Voice (voice-online.co.uk) (GB, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2011 | 27 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2012 | 90 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2013 | 83 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2014 | 45 | 2 |  |  | 2 | 0 | 0 |
| 2015 | 72 | 1 |  |  | 1 | 0 | 0 |
| 2016 | 50 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2017 | 97 | 1 |  |  | 1 | 0 | 0 |
| 2018 | 120 | 6 |  |  | 6 | 0 | 0 |
| 2019 | 1,080 | 29 |  |  | 29 | 0 | 0 |
| 2020 | 3,937 | 83 |  |  | 83 | 0 | 0 |
| 2021 | 2,707 | 97 |  |  | 97 | 0 | 0 |
| 2022 | 2,201 | 74 |  |  | 74 | 0 | 0 |
| 2023 | 2,013 | 72 |  |  | 72 | 0 | 0 |
| 2024 | 1,756 | 59 |  |  | 59 | 0 | 0 |
| 2025 | 1,653 | 39 |  |  | 39 | 0 | 0 |
| 2026 | 1,362 | 57 |  |  | 57 | 0 | 0 |
| undated | 0 | 0 |  |  | – | – | – |

## gb-loud-and-quiet

Loud and Quiet (loudandquiet.com) (GB, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2009 | ~704 | ~703 |  | ~704 child sample | ~703 | ~0 | ~0 |
| 2016 | 1 | 1 |  |  | 1 | 0 | 0 |
| 2019 | 1 | 1 |  |  | 1 | 0 | 0 |
| 2024 | 1 | 1 |  |  | 1 | 0 | 0 |
| undated | 0 | 0 |  |  | – | – | – |

## gb-studio-international

Studio International (studiointernational.com) (GB, free, generic adapter)

Child sitemaps (numbered): no order in their sampled dates; each child's URLs keep its sampled date.

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2014 | 2 | 2 |  |  | 2 | 0 | 0 |
| 2015 | ~2,000 | ~737 |  | ~2,000 child sample | ~737 | ~0 | ~0 |
| 2021 | ~1,117 | ~236 |  | ~1,117 child sample | ~236 | ~0 | ~0 |
| 2025 | 1 | 1 |  |  | 1 | 0 | 0 |
| 2026 | ~1,998 | ~104 |  | ~1,998 child sample | ~104 | ~0 | ~0 |
| undated | 0 | 0 |  |  | – | – | – |

## gr-tovima-website

To Vima website (tovima.gr) (GR, free, hand-written adapter)

Child sitemaps (numbered, by their sampled dates): oldest first; each child's URLs are dated by the midpoint of its sampled date and the next child's.

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2008 | 18,047 | 447 |  |  | 447 | 0 | 0 |
| 2009 | 54,709 | 4,483 |  |  | 4,483 | 0 | 0 |
| 2010 | 59,832 | 4,500 |  |  | 4,500 | 0 | 0 |
| 2011 | 49,804 | 5,174 |  |  | ~5,174 | ~0 | ~0 |
| 2012 | 46,792 | 5,983 |  |  | ~5,983 | ~0 | ~0 |
| 2013 | 48,070 | 4,586 |  |  | 4,586 | 0 | 0 |
| 2014 | 47,699 | 3,922 |  |  | 3,922 | 0 | 0 |
| 2015 | 47,877 | 3,989 |  |  | 3,989 | 0 | 0 |
| 2016 | 42,860 | 3,444 |  |  | 3,444 | 0 | 0 |
| 2017 | 37,961 | 2,773 |  |  | 2,773 | 0 | 0 |
| 2018 | 47,446 | 2,158 |  |  | 2,158 | 0 | 0 |
| 2019 | 61,342 | 1,743 |  |  | 1,743 | 0 | 0 |
| 2020 | 47,296 | 2,169 |  |  | 2,169 | 0 | 0 |
| 2021 | 45,450 | 2,098 |  |  | 2,098 | 0 | 0 |
| 2022 | 37,090 | 1,687 |  |  | 1,687 | 0 | 0 |
| 2023 | 25,719 | 1,091 |  |  | 1,091 | 0 | 0 |
| 2024 | 29,136 | 1,200 |  |  | 1,200 | 0 | 0 |
| 2025 | ~27,839 | ~1,588 |  | ~999 child sample | ~1,588 | ~0 | ~0 |
| 2026 | ~26,957 | ~2,388 |  | ~3,803 child sample | ~2,388 | ~0 | ~0 |
| undated | 315 | ? | 0/0 |  | – | – | – |

## gr-tanea-website

Ta Nea website (tanea.gr) (GR, free, hand-written adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2005 | 36,443 | 3,094 |  |  | 3,094 | 0 | 0 |
| 2006 | 36,900 | 3,018 |  |  | 3,018 | 0 | 0 |
| 2007 | 44,542 | 2,661 |  |  | 2,661 | 0 | 0 |
| 2008 | 51,551 | 2,533 |  |  | 2,533 | 0 | 0 |
| 2009 | 58,328 | 2,127 |  |  | 2,127 | 0 | 0 |
| 2010 | 57,421 | 2,248 |  |  | 2,248 | 0 | 0 |
| 2011 | 52,787 | 2,287 |  |  | 2,287 | 0 | 0 |
| 2012 | 53,357 | 2,379 |  |  | 2,379 | 0 | 0 |
| 2013 | 62,751 | 3,597 |  |  | 3,597 | 0 | 0 |
| 2014 | 64,161 | 3,813 |  |  | 3,813 | 0 | 0 |
| 2015 | 56,242 | 3,668 |  |  | 3,668 | 0 | 0 |
| 2016 | 45,455 | 3,449 |  |  | 3,449 | 0 | 0 |
| 2017 | 45,219 | 4,453 |  |  | 4,453 | 0 | 0 |
| 2018 | 78,963 | 6,456 |  |  | ~6,456 | ~0 | ~0 |
| 2019 | 87,215 | 7,232 |  |  | ~7,232 | ~0 | ~0 |
| 2020 | 79,299 | 7,820 |  |  | ~7,820 | ~0 | ~0 |
| 2021 | 73,961 | 7,394 |  |  | ~7,394 | ~0 | ~0 |
| 2022 | 66,582 | 5,743 |  |  | ~5,743 | ~0 | ~0 |
| 2023 | 72,874 | 5,104 |  |  | ~5,104 | ~0 | ~0 |
| 2024 | 71,122 | 6,060 |  |  | ~6,060 | ~0 | ~0 |
| 2025 | 71,420 | 5,068 |  |  | ~5,068 | ~0 | ~0 |
| 2026 | 83,278 | 6,578 |  |  | ~6,578 | ~0 | ~0 |
| undated | 0 | 0 |  |  | – | – | – |

## gr-efsyn-website

Efimerida ton Syntakton website (efsyn.gr) (GR, free, hand-written adapter)

Child sitemaps (numbered, by their sampled dates): newest first; each child's URLs are dated by the midpoint of its sampled date and the next child's.

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2014 | ~1,899 | ~80 |  | ~1,894 child sample | ~80 | ~0 | ~0 |
| 2015 | ~33,102 | ~3,012 |  | ~33,088 child sample | ~3,012 | ~0 | ~0 |
| 2016 | ~33,701 | ~3,636 |  | ~33,692 child sample | ~3,636 | ~0 | ~0 |
| 2017 | ~38,575 | ~3,882 |  | ~38,561 child sample | ~3,882 | ~0 | ~0 |
| 2018 | ~41,699 | ~4,101 |  | ~41,687 child sample | ~4,101 | ~0 | ~0 |
| 2019 | ~51,451 | ~5,334 |  | ~51,441 child sample | ~5,334 | ~0 | ~0 |
| 2020 | ~52,336 | ~6,314 |  | ~52,327 child sample | ~6,314 | ~0 | ~0 |
| 2021 | ~47,694 | ~4,297 |  | ~47,686 child sample | ~4,297 | ~0 | ~0 |
| 2022 | ~42,613 | ~4,531 |  | ~42,606 child sample | ~4,531 | ~0 | ~0 |
| 2023 | ~38,841 | ~3,902 |  | ~38,833 child sample | ~3,902 | ~0 | ~0 |
| 2024 | ~33,788 | ~3,082 |  | ~33,781 child sample | ~3,082 | ~0 | ~0 |
| 2025 | ~33,830 | ~3,594 |  | ~33,828 child sample | ~3,594 | ~0 | ~0 |
| 2026 | ~44,746 | ~3,909 |  | ~44,745 child sample | ~3,909 | ~0 | ~0 |
| undated | 0 | 0 |  |  | – | – | – |

## gr-rizospastis-website

Rizospastis website archive (rizospastis.gr) (GR, free, hand-written adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2005 | ~2,160 | ~2,160 |  |  | ~2,160 | ~0 | ~0 |
| 2006 | ~2,601 | ~2,601 |  |  | ~2,601 | ~0 | ~0 |
| 2007 | ~2,738 | ~2,738 |  |  | ~2,738 | ~0 | ~0 |
| 2008 | ~2,425 | ~2,425 |  |  | ~2,425 | ~0 | ~0 |
| 2009 | ~2,479 | ~2,479 |  |  | ~2,479 | ~0 | ~0 |
| 2010 | ~1,947 | ~1,947 |  |  | ~1,947 | ~0 | ~0 |
| 2011 | ~2,038 | ~2,038 |  |  | ~2,038 | ~0 | ~0 |
| 2012 | ~2,181 | ~2,181 |  |  | ~2,181 | ~0 | ~0 |
| 2013 | ~1,947 | ~1,947 |  |  | ~1,947 | ~0 | ~0 |
| 2014 | ~1,156 | ~1,156 |  |  | ~1,156 | ~0 | ~0 |
| 2015 | ~1,323 | ~1,323 |  |  | ~1,323 | ~0 | ~0 |
| 2016 | ~1,083 | ~1,083 |  |  | ~1,083 | ~0 | ~0 |
| 2017 | ~1,156 | ~1,156 |  |  | ~1,156 | ~0 | ~0 |
| 2018 | ~1,019 | ~1,019 |  |  | ~1,019 | ~0 | ~0 |
| 2019 | ~1,019 | ~1,019 |  |  | ~1,019 | ~0 | ~0 |
| 2020 | ~1,083 | ~1,083 |  |  | ~1,083 | ~0 | ~0 |
| 2021 | ~836 | ~836 |  |  | ~836 | ~0 | ~0 |
| 2022 | ~1,004 | ~1,004 |  |  | ~1,004 | ~0 | ~0 |
| 2023 | ~1,095 | ~1,095 |  |  | ~1,095 | ~0 | ~0 |
| 2024 | ~839 | ~839 |  |  | ~839 | ~0 | ~0 |
| 2025 | ~913 | ~913 |  |  | ~913 | ~0 | ~0 |
| 2026 | ~825 | ~825 |  |  | ~825 | ~0 | ~0 |
| undated | 0 | 0 |  |  | – | – | – |

## gr-protagon

Protagon (protagon.gr) (GR, free, hand-written adapter)

Child sitemaps (numbered, by their sampled dates): oldest first; each child's URLs are dated by the midpoint of its sampled date and the next child's.

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2009 | ~1,000 | ~338 |  | ~1,000 child sample | ~338 | ~0 | ~0 |
| 2010 | ~3,001 | ~991 |  | ~3,000 child sample | ~991 | ~0 | ~0 |
| 2011 | ~5,999 | ~3,030 |  | ~5,999 child sample | ~3,030 | ~0 | ~0 |
| 2012 | ~6,001 | ~2,803 |  | ~6,000 child sample | ~2,803 | ~0 | ~0 |
| 2013 | ~7,001 | ~2,808 |  | ~6,999 child sample | ~2,808 | ~0 | ~0 |
| 2014 | ~6,999 | ~2,267 |  | ~6,999 child sample | ~2,267 | ~0 | ~0 |
| 2015 | ~6,998 | ~1,503 |  | ~6,998 child sample | ~1,503 | ~0 | ~0 |
| 2016 | ~11,001 | ~1,347 |  | ~11,000 child sample | ~1,347 | ~0 | ~0 |
| 2017 | ~15,999 | ~1,734 |  | ~15,997 child sample | ~1,734 | ~0 | ~0 |
| 2018 | ~18,998 | ~1,551 |  | ~18,997 child sample | ~1,551 | ~0 | ~0 |
| 2019 | ~17,996 | ~1,212 |  | ~17,995 child sample | ~1,212 | ~0 | ~0 |
| 2020 | ~21,000 | ~1,304 |  | ~20,999 child sample | ~1,304 | ~0 | ~0 |
| 2021 | ~20,998 | ~1,174 |  | ~20,998 child sample | ~1,174 | ~0 | ~0 |
| 2022 | ~21,999 | ~1,248 |  | ~21,999 child sample | ~1,248 | ~0 | ~0 |
| 2023 | ~18,998 | ~1,410 |  | ~18,998 child sample | ~1,410 | ~0 | ~0 |
| 2024 | ~18,997 | ~1,384 |  | ~18,997 child sample | ~1,384 | ~0 | ~0 |
| 2025 | ~20,998 | ~1,296 |  | ~20,997 child sample | ~1,296 | ~0 | ~0 |
| 2026 | ~20,485 | ~1,249 |  | ~20,485 child sample | ~1,249 | ~0 | ~0 |
| undated | 12,999 | 1,356 |  |  | 1,356 | 0 | 0 |

## gr-eleftherostypos

Eleftheros Typos (eleftherostypos.gr) (GR, free, generic adapter)

Child sitemaps (numbered, by their sampled dates): oldest first; each child's URLs are dated by the midpoint of its sampled date and the next child's.

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2016 | ~24,920 | ~965 |  | ~24,919 child sample | ~965 | ~0 | ~0 |
| 2017 | ~36,999 | ~1,837 |  | ~36,999 child sample | ~1,837 | ~0 | ~0 |
| 2018 | ~39,000 | ~2,252 |  | ~39,000 child sample | ~2,252 | ~0 | ~0 |
| 2019 | ~38,000 | ~2,028 |  | ~38,000 child sample | ~2,028 | ~0 | ~0 |
| 2020 | ~38,810 | ~1,918 |  | ~38,809 child sample | ~1,918 | ~0 | ~0 |
| 2021 | ~44,196 | ~2,004 |  | ~44,195 child sample | ~2,004 | ~0 | ~0 |
| 2022 | ~47,252 | ~2,180 |  | ~47,251 child sample | ~2,180 | ~0 | ~0 |
| 2023 | ~56,022 | ~2,018 |  | ~56,021 child sample | ~2,018 | ~0 | ~0 |
| 2024 | ~55,970 | ~1,860 |  | ~55,970 child sample | ~1,860 | ~0 | ~0 |
| 2025 | ~60,961 | ~1,843 |  | ~60,961 child sample | ~1,843 | ~0 | ~0 |
| 2026 | ~60,942 | ~1,291 |  | ~60,939 child sample | ~1,291 | ~0 | ~0 |
| undated | 4,366 | ? | 0/0 |  | – | – | – |

## gr-capital

Capital.gr (GR, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2005 | 16,706 | ~0 | 0/5 | 16,198 sitemap | ~0 | ~0 | ~0 |
| 2006 | 28,230 | 160 |  | 28,229 sitemap | 160 | 0 | 0 |
| 2007 | 36,143 | 276 |  | 36,143 sitemap | 276 | 0 | 0 |
| 2008 | 42,443 | 583 |  | 42,442 sitemap | 583 | 0 | 0 |
| 2009 | 43,084 | 1,077 |  | 43,084 sitemap | 1,077 | 0 | 0 |
| 2010 | 47,590 | 819 |  | 47,590 sitemap | 819 | 0 | 0 |
| 2011 | 45,832 | 774 |  | 45,832 sitemap | 774 | 0 | 0 |
| 2012 | 51,286 | 1,063 |  | 51,286 sitemap | 1,063 | 0 | 0 |
| 2013 | 57,430 | 1,395 |  | 57,430 sitemap | 1,395 | 0 | 0 |
| 2014 | 63,690 | 1,399 |  | 63,690 sitemap | 1,399 | 0 | 0 |
| 2015 | 63,711 | 1,935 |  | 63,711 sitemap | 1,935 | 0 | 0 |
| 2016 | 62,917 | 1,676 |  | 62,917 sitemap | 1,676 | 0 | 0 |
| 2017 | 62,553 | 1,666 |  | 62,553 sitemap | 1,666 | 0 | 0 |
| 2018 | 53,826 | 1,745 |  | 53,826 sitemap | 1,745 | 0 | 0 |
| 2019 | 48,359 | 1,659 |  | 48,359 sitemap | 1,659 | 0 | 0 |
| 2020 | 70,523 | 1,603 |  | 70,523 sitemap | 1,603 | 0 | 0 |
| 2021 | 66,982 | 1,303 |  | 66,982 sitemap | 1,303 | 0 | 0 |
| 2022 | 62,406 | 1,205 |  | 62,406 sitemap | 1,205 | 0 | 0 |
| 2023 | 55,194 | 1,306 |  | 55,194 sitemap | 1,306 | 0 | 0 |
| 2024 | 54,203 | 1,344 |  | 54,203 sitemap | 1,344 | 0 | 0 |
| 2025 | 52,534 | 1,407 |  | 52,534 sitemap | 1,407 | 0 | 0 |
| 2026 | 49,109 | 1,314 |  | 48,930 sitemap | 1,314 | 0 | 0 |
| undated | 0 | 0 |  |  | – | – | – |

## gr-huffpost-gr

HuffPost Greece (huffingtonpost.gr) (GR, free, generic adapter)

Child sitemaps (numbered, by their sampled dates): oldest first; each child's URLs are dated by the midpoint of its sampled date and the next child's.

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2011 | 2 | ~0 | 0/2 |  | ~0 | ~0 | ~0 |
| 2014 | 2,840 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2015 | 26,903 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2016 | ~28,954 | ~0 | 0/5 | ~831 child sample | ~0 | ~0 | ~0 |
| 2017 | ~27,895 | ~0 | 0/5 | ~926 child sample | ~0 | ~0 | ~0 |
| 2018 | ~24,570 | ~0 | 0/5 | ~1,008 child sample | ~0 | ~0 | ~0 |
| 2019 | ~21,420 | ~0 | 0/5 | ~2,414 child sample | ~0 | ~0 | ~0 |
| 2020 | ~21,140 | ~0 | 0/5 | ~2,652 child sample | ~0 | ~0 | ~0 |
| 2021 | ~18,370 | ~0 | 0/5 | ~2,010 child sample | ~0 | ~0 | ~0 |
| 2022 | ~22,008 | ~0 | 0/5 | ~1,269 child sample | ~0 | ~0 | ~0 |
| 2023 | ~20,453 | ~0 | 0/5 | ~202 child sample | ~0 | ~0 | ~0 |
| 2024 | ~19,993 | ~0 | 0/5 | ~787 child sample | ~0 | ~0 | ~0 |
| 2025 | ~25,452 | ~626 |  | ~20,969 child sample | ~626 | ~0 | ~0 |
| 2026 | ~38,967 | ~1,303 |  | ~38,873 child sample | ~1,303 | ~0 | ~0 |
| undated | 0 | 0 |  |  | – | – | – |

## gr-dimokratia

Dimokratia (dimokratia.gr) (GR, free, generic adapter)

Child sitemaps (numbered, by their sampled dates): newest first; each child's URLs are dated by the midpoint of its sampled date and the next child's.

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2011 | ~3,498 | ~0 | 0/5 | ~3,497 child sample | ~0 | ~0 | ~0 |
| 2012 | ~6,002 | ~0 | 0/5 | ~6,000 child sample | ~0 | ~0 | ~0 |
| 2013 | ~8,500 | ~0 | 0/5 | ~8,496 child sample | ~0 | ~0 | ~0 |
| 2014 | ~8,001 | ~43 |  | ~7,999 child sample | ~43 | ~0 | ~0 |
| 2015 | ~24,146 | ~409 |  | ~23,996 child sample | ~409 | ~0 | ~0 |
| 2016 | ~17,621 | ~3,400 |  | ~16,988 child sample | ~3,400 | ~0 | ~0 |
| 2017 | ~12,632 | ~887 |  | ~11,995 child sample | ~887 | ~0 | ~0 |
| 2018 | ~8,653 | ~2,874 |  | ~7,997 child sample | ~2,874 | ~0 | ~0 |
| 2019 | ~9,626 | ~2,079 |  | ~8,998 child sample | ~2,079 | ~0 | ~0 |
| 2020 | ~3,440 | ~229 |  | ~3,355 child sample | ~229 | ~0 | ~0 |
| 2021 | ~4,499 | ~403 |  | ~4,499 child sample | ~403 | ~0 | ~0 |
| 2022 | ~4,000 | ~350 |  | ~4,000 child sample | ~350 | ~0 | ~0 |
| 2023 | ~4,998 | ~300 |  | ~4,998 child sample | ~300 | ~0 | ~0 |
| 2024 | ~4,001 | ~257 |  | ~4,000 child sample | ~257 | ~0 | ~0 |
| 2025 | ~13,999 | ~824 |  | ~13,999 child sample | ~824 | ~0 | ~0 |
| 2026 | ~38,987 | ~2,331 |  | ~38,987 child sample | ~2,331 | ~0 | ~0 |
| undated | 0 | 0 |  |  | – | – | – |

## gr-estia

Estia (estianews.gr) (GR, free, generic adapter)

Child sitemaps (numbered, by their sampled dates): newest first; each child's URLs are dated by the midpoint of its sampled date and the next child's.

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2017 | ~79 | ~0 | 0/5 | ~79 child sample | ~0 | ~0 | ~0 |
| 2018 | ~1,399 | ~688 |  | ~1,393 child sample | ~688 | ~0 | ~0 |
| 2019 | ~1,994 | ~1,034 |  | ~1,994 child sample | ~1,034 | ~0 | ~0 |
| 2020 | ~1,620 | ~673 |  | ~1,619 child sample | ~673 | ~0 | ~0 |
| 2021 | ~1,342 | ~494 |  | ~1,342 child sample | ~494 | ~0 | ~0 |
| 2022 | ~1,522 | ~488 |  | ~1,522 child sample | ~488 | ~0 | ~0 |
| 2023 | ~1,879 | ~671 |  | ~1,879 child sample | ~671 | ~0 | ~0 |
| 2024 | ~1,714 | ~614 |  | ~1,713 child sample | ~614 | ~0 | ~0 |
| 2025 | ~1,720 | ~603 |  | ~1,720 child sample | ~603 | ~0 | ~0 |
| 2026 | ~1,774 | ~438 |  | ~1,774 child sample | ~438 | ~0 | ~0 |
| undated | 0 | 0 |  |  | – | – | – |

## gr-ot

OT.gr (Oikonomikos Taxydromos) (GR, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2021 | 38,236 | 1,191 |  |  | 1,191 | 0 | 0 |
| 2022 | 45,453 | 1,933 |  |  | 1,933 | 0 | 0 |
| 2023 | 44,665 | 1,295 |  |  | 1,295 | 0 | 0 |
| 2024 | 35,854 | 997 |  |  | 997 | 0 | 0 |
| 2025 | 34,058 | 1,067 |  |  | 1,067 | 0 | 0 |
| 2026 | 31,836 | 945 |  |  | 945 | 0 | 0 |
| undated | 1 | ? | 0/0 |  | – | – | – |

## gr-liberal

Liberal.gr (GR, free, generic adapter)

Child sitemaps (numbered, by their sampled dates): oldest first; each child's URLs are dated by the midpoint of its sampled date and the next child's.

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2015 | ~5,000 | ~214 |  | ~5,000 child sample | ~214 | ~0 | ~0 |
| 2016 | ~50,001 | ~2,715 |  | ~50,000 child sample | ~2,715 | ~0 | ~0 |
| 2017 | ~60,000 | ~3,428 |  | ~59,999 child sample | ~3,428 | ~0 | ~0 |
| 2018 | ~45,001 | ~3,602 |  | ~45,000 child sample | ~3,602 | ~0 | ~0 |
| 2019 | ~54,997 | ~4,749 |  | ~54,997 child sample | ~4,749 | ~0 | ~0 |
| 2020 | ~55,000 | ~3,482 |  | ~54,999 child sample | ~3,482 | ~0 | ~0 |
| 2021 | ~74,999 | ~2,856 |  | ~74,998 child sample | ~2,856 | ~0 | ~0 |
| 2022 | ~70,003 | ~1,154 |  | ~69,999 child sample | ~1,154 | ~0 | ~0 |
| 2023 | ~62,943 | ~679 |  | 27,944 sitemap; ~34,999 child sample | ~679 | ~0 | ~0 |
| 2024 | 40,755 | 670 |  | 40,755 sitemap | 670 | 0 | 0 |
| 2025 | 52,778 | 1,251 |  | 52,778 sitemap | 1,251 | 0 | 0 |
| 2026 | 49,218 | 1,543 |  | 49,218 sitemap | 1,543 | 0 | 0 |
| undated | 0 | 0 |  |  | – | – | – |

## gr-in-gr

in.gr (GR, free, hand-written adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2005 | 75 | 75 |  |  | 75 | 0 | 0 |
| 2006 | 55 | 55 |  |  | 55 | 0 | 0 |
| 2007 | 129 | 129 |  |  | 129 | 0 | 0 |
| 2008 | 158 | 158 |  |  | 158 | 0 | 0 |
| 2009 | 140 | 140 |  |  | 140 | 0 | 0 |
| 2010 | 194 | 194 |  |  | 194 | 0 | 0 |
| 2011 | ~338 | ~338 |  |  | ~338 | ~0 | ~0 |
| 2012 | ~264 | ~264 |  |  | ~264 | ~0 | ~0 |
| 2013 | 147 | 147 |  |  | 147 | 0 | 0 |
| 2014 | 196 | 196 |  |  | 196 | 0 | 0 |
| 2015 | 256 | 256 |  |  | 256 | 0 | 0 |
| 2016 | 333 | 333 |  |  | 333 | 0 | 0 |
| 2017 | 144 | 144 |  |  | 144 | 0 | 0 |
| 2018 | ~3,017 | ~2,978 |  |  | ~2,978 | ~0 | ~0 |
| 2019 | ~2,529 | ~2,506 |  |  | ~2,506 | ~0 | ~0 |
| 2020 | ~3,096 | ~2,981 |  |  | ~2,981 | ~0 | ~0 |
| 2021 | ~3,014 | ~2,857 |  |  | ~2,857 | ~0 | ~0 |
| 2022 | ~2,722 | ~2,595 |  |  | ~2,595 | ~0 | ~0 |
| 2023 | ~1,910 | ~1,710 |  |  | ~1,710 | ~0 | ~0 |
| 2024 | ~778 | ~651 |  |  | ~651 | ~0 | ~0 |
| 2025 | ~598 | ~484 |  |  | ~484 | ~0 | ~0 |
| 2026 | ~665 | ~512 |  |  | ~512 | ~0 | ~0 |
| undated | 1,735 | ? | 0/0 |  | – | – | – |

## gr-lifo

LiFO (lifo.gr) (GR, free, hand-written adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2007 | 50 | 49 |  |  | 49 | 0 | 0 |
| 2008 | 213 | 213 |  |  | 213 | 0 | 0 |
| 2009 | 204 | 203 |  |  | 203 | 0 | 0 |
| 2010 | 201 | 201 |  |  | 201 | 0 | 0 |
| 2011 | 324 | 323 |  |  | 323 | 0 | 0 |
| 2012 | 385 | 380 |  |  | 380 | 0 | 0 |
| 2013 | 306 | 286 |  |  | 286 | 0 | 0 |
| 2014 | 190 | 185 |  |  | 185 | 0 | 0 |
| 2015 | ~153 | ~132 |  |  | ~132 | ~0 | ~0 |
| 2016 | ~362 | ~302 |  |  | ~302 | ~0 | ~0 |
| 2017 | ~302 | ~219 |  |  | ~219 | ~0 | ~0 |
| 2018 | ~442 | ~291 |  |  | ~291 | ~0 | ~0 |
| 2019 | ~523 | ~407 |  |  | ~407 | ~0 | ~0 |
| 2020 | ~891 | ~799 |  |  | ~799 | ~0 | ~0 |
| 2021 | ~993 | ~733 |  |  | ~733 | ~0 | ~0 |
| 2022 | ~1,020 | ~789 |  |  | ~789 | ~0 | ~0 |
| 2023 | ~977 | ~904 |  |  | ~904 | ~0 | ~0 |
| 2024 | ~998 | ~983 |  |  | ~983 | ~0 | ~0 |
| 2025 | ~773 | ~738 |  |  | ~738 | ~0 | ~0 |
| 2026 | ~665 | ~628 |  |  | ~628 | ~0 | ~0 |
| undated | 0 | 0 |  |  | – | – | – |

## gr-eleftheria-larissa

Eleftheria (eleftheria.gr, Larissa) (GR, free, generic adapter)

Child sitemaps (numbered, by their sampled dates): newest first; each child's URLs are dated by the midpoint of its sampled date and the next child's.

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2008 | ~1,000 | ~166 |  | ~999 child sample | ~166 | ~0 | ~0 |
| 2009 | 3 | 1 |  |  | 1 | 0 | 0 |
| 2010 | ~2,315 | ~374 |  | ~2,313 child sample | ~374 | ~0 | ~0 |
| 2011 | 3 | 1 |  |  | 1 | 0 | 0 |
| 2012 | ~6,001 | ~174 |  | ~5,992 child sample | ~174 | ~0 | ~0 |
| 2013 | ~10,003 | ~867 |  | ~9,992 child sample | ~867 | ~0 | ~0 |
| 2014 | ~19,995 | ~868 |  | ~19,982 child sample | ~868 | ~0 | ~0 |
| 2015 | ~28,995 | ~1,195 |  | ~28,972 child sample | ~1,195 | ~0 | ~0 |
| 2016 | ~32,002 | ~1,650 |  | ~31,978 child sample | ~1,650 | ~0 | ~0 |
| 2017 | ~51,963 | ~3,261 |  | ~51,946 child sample | ~3,261 | ~0 | ~0 |
| 2018 | ~51,973 | ~2,702 |  | ~51,951 child sample | ~2,702 | ~0 | ~0 |
| 2019 | ~43,969 | ~1,766 |  | ~43,946 child sample | ~1,766 | ~0 | ~0 |
| 2020 | ~34,975 | ~2,483 |  | ~34,959 child sample | ~2,483 | ~0 | ~0 |
| 2021 | ~30,982 | ~2,894 |  | ~30,964 child sample | ~2,894 | ~0 | ~0 |
| 2022 | ~17,001 | ~1,049 |  | ~16,987 child sample | ~1,049 | ~0 | ~0 |
| 2023 | ~11,012 | ~985 |  | ~10,995 child sample | ~985 | ~0 | ~0 |
| 2024 | ~8,997 | ~525 |  | ~8,981 child sample | ~525 | ~0 | ~0 |
| 2025 | ~46,993 | ~1,532 |  | ~46,991 child sample | ~1,532 | ~0 | ~0 |
| 2026 | ~28,001 | ~927 |  | ~28,000 child sample | ~927 | ~0 | ~0 |
| undated | 0 | 0 |  |  | – | – | – |

## gr-haniotika-nea

Chaniotika Nea (haniotika-nea.gr, Chania) (GR, free, generic adapter)

Child sitemaps (numbered, by their sampled dates): newest first; each child's URLs are dated by the midpoint of its sampled date and the next child's.

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2008 | ~600 | ~240 | 2/5 | ~600 child sample | ~240 | ~0 | ~0 |
| 2009 | ~2,497 | ~0 | 0/5 | ~2,492 child sample | ~0 | ~0 | ~0 |
| 2010 | ~12,414 | ~0 | 0/5 | ~12,404 child sample | ~0 | ~0 | ~0 |
| 2011 | ~29,872 | ~5,974 | 1/5 | ~29,868 child sample | ~5,974 | ~0 | ~0 |
| 2012 | ~27,374 | ~10,950 | 2/5 | ~27,370 child sample | ~10,950 | ~0 | ~0 |
| 2013 | ~59,768 | ~23,907 | 2/5 | ~59,765 child sample | ~23,907 | ~0 | ~0 |
| 2014 | ~9,854 | ~0 | 0/5 | ~9,844 child sample | ~0 | ~0 | ~0 |
| 2015 | ~9,955 | ~3,982 | 2/5 | ~9,943 child sample | ~3,982 | ~0 | ~0 |
| 2016 | ~32,322 | ~6,464 | 1/5 | ~32,320 child sample | ~6,464 | ~0 | ~0 |
| 2017 | ~32,262 | ~0 | 0/5 | ~32,261 child sample | ~0 | ~0 | ~0 |
| 2018 | ~27,314 | ~10,926 | 2/5 | ~27,311 child sample | ~10,926 | ~0 | ~0 |
| 2019 | ~29,890 | ~5,978 | 1/5 | ~29,890 child sample | ~5,978 | ~0 | ~0 |
| 2020 | ~29,735 | ~5,947 | 1/5 | ~29,735 child sample | ~5,947 | ~0 | ~0 |
| 2021 | ~24,880 | ~9,952 | 2/5 | ~24,879 child sample | ~9,952 | ~0 | ~0 |
| 2022 | ~22,313 | ~0 | 0/5 | ~22,311 child sample | ~0 | ~0 | ~0 |
| 2023 | ~24,814 | ~0 | 0/5 | ~24,813 child sample | ~0 | ~0 | ~0 |
| 2024 | ~22,380 | ~4,476 | 1/5 | ~22,380 child sample | ~4,476 | ~0 | ~0 |
| 2025 | ~24,851 | ~4,970 | 1/5 | ~24,849 child sample | ~4,970 | ~0 | ~0 |
| 2026 | ~17,460 | ~3,492 | 1/5 | ~17,457 child sample | ~3,492 | ~0 | ~0 |
| undated | 0 | 0 |  |  | – | – | – |

## gr-eleftherotypia

Eleftherotypia (enet.gr, Wayback captures only) (GR, free, hand-written adapter). **no sitemap**

Not measured: no sitemap.
