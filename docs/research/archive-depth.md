# Archive depth

Opinion-type article URLs per year, found by discovery method(s) sitemap, listing, from 2005-01-01 to 2026-11-25. Generated 2026-11-25 by `semval depth`; the counts are in `data/depth/2026-11-25-sitemap+listing.json`, and `semval depth --report-only data/depth/2026-11-25-sitemap+listing.json` regenerates this page from them.

How to read the numbers:

- **All URLs**: distinct article URLs (by canonical URL) the source's sitemaps (and day listings, archives) list with a date in that year. News URLs are counted here, never fetched for the pool.
- **Opinion URLs**: those whose URL path passes the source's `include` and `genre_rules`.
- **`~n` is an estimate.** Either the source has more than 24 dated sitemaps of one series in a year, so an evenly spread sample of them was read and the counts scaled up; or its URLs do not name the section (opaque URLs, or no URL classified as opinion that year), so up to 5 pages that year were fetched, judged by the source's adapter, and the opinion count is the year's URLs times the opinion share (the *Sampled* column, opinion/judged).
- **`?`**: an estimate was needed, but no sampled page could be judged.
- **Listing**: for a source whose hand-written adapter has a day listing (one page per day), 24 day pages per year, evenly spread, are read; each URL on them is dated by the date in its URL path if it has one, else by its listing day (date kind `listing`, below a date in the URL path, above a sitemap's period); a page whose URLs are all dated more than a day away from the day asked for is another day's listing (a redirect) and counts 0. The year's counts are scaled by the days in the year (up to the end of the window) over the days read, marked `~` when fewer days were read. A day with no listing (404) counts 0; three failed day pages in a row stop the source's listing (**error**); the year it stopped in is then not scaled (*YYYY unscaled* in the cell): its listing URLs count once each, a floor rather than an estimate of the year, and later years are not read. The cell gives the distinct URLs found and the days read; `n/a`: the adapter has no day listing. A URL found by a sitemap and a listing counts once.
- **Dated by**: a URL with no date of its own takes the period its archive sitemap is named for (date kind `sitemap`; for example `sitemap-articles-2009-03-05.xml` or `?yyyy=2009&mm=03`), counted as exact. A URL in a child sitemap with no dates at all takes the date of one article fetched from that child (date kind `sampled_child`): its year is an estimate, marked `~`. Any page fetched (now or earlier) puts its URL in the year of its own date.
- **Archive URLs** (when an archive method ran): the URLs the Wayback Machine (`wayback`) and Common Crawl (`commoncrawl`) capture indexes hold under the source's `archive_prefixes`, which pass its `include`/`exclude` rules; `n/a` means the source has no archive prefixes; **robots**, **challenge** or **transient** mean the archive host refused or stayed overloaded, so a later run resumes; **error** means some of its queries failed (or Common Crawl's crawl list could not be read), so the count is incomplete. Common Crawl is asked for no crawl(s) per year, so it adds URLs Wayback missed rather than covering everything.
- **first capture**: a URL that only an archive found, with no date in its URL path, is dated by its earliest capture in either archive (date kind `first_capture`). That is an upper bound on its publication date, usually within days for news, so its year is an estimate, marked `~`. A date from a sitemap, a day listing, the URL path or the page itself always wins over it.
- **undated**: URLs with no publication date in the sitemap or the URL path (a sitemap `lastmod` is not a publication date). They are in no year.
- **partial paywall**: the source's articles are partly paywalled. Its URLs are counted; any page it serves as not free is skipped. The *free access* columns leave these sources out.
- **no sitemap**: no usable sitemap, so not measured by this method.
- **Method comparison**: opinion URLs found by the site's own index only (*site index only*: its sitemaps and/or day listings; the JSON key is `sitemap`), by the archives only (*archive only*: wayback and/or commoncrawl) or by both. *Archive gain* is the archive-only count, and that count as a share of the URLs the site index found (site index only + both); `n/a` when the site index found none. It is over the sources an archive method answered (status ok for at least one archive method): **not measured** when it answered none of a country's sources, **partly measured (k of n sources)** when it answered some, the gain then being over those k only. The note under the table names why the others were not answered. `~` marks an estimate (a scaled or sampled count; the split is scaled the same way). `–` means the JSON predates the comparison. A split scaled from a sample of more than a few thousand URLs is marked `~` too, even where the count itself is exact. The methods of a URL are all those the URL index has recorded, including earlier runs.
- **Expected loss**: the share of a source's fetched opinion-URL pages that never reach the pool (not free, gone, challenge, robots, parse error, too short, wrong genre, duplicate text; transient failures are not counted). It comes from the pages already fetched (parse checks, samples, child dating). With fewer than 5 such pages the country's median is used (*country median*); with no data at all, 30% (*assumed*).
- **Thin country-years**: *expected fetchable* = for the free sources, opinion URLs times (1 - expected loss), summed; estimates at face value, undated URLs never. Under 50 is thin. A country-year at the edge of a partial window, or in a country with no measured source, can look thin for that reason alone. Partial-paywall sources are shown but not counted, since they are not yet approved for the pool; the *with partial-paywall sources* figure shows what they would add.

## Totals by country and year

| Year | GR opinion | GR opinion (free access) | GR all URLs | GB opinion | GB opinion (free access) | GB all URLs |
|---|---|---|---|---|---|---|
| 2005 | ~5,254 | ~5,254 | ~55,309 | ~8,692 | ~7,582 | ~118,047 |
| 2006 | ~5,779 | ~5,779 | ~67,731 | ~15,246 | ~14,440 | ~142,448 |
| 2007 | ~5,640 | ~5,640 | ~83,423 | ~17,434 | ~17,039 | ~144,133 |
| 2008 | ~6,109 | ~6,109 | ~116,465 | ~18,571 | ~17,793 | ~169,867 |
| 2009 | ~10,681 | ~10,681 | ~162,203 | ~19,059 | ~18,162 | ~180,778 |
| 2010 | ~10,137 | ~10,137 | ~185,753 | ~19,629 | ~18,625 | ~189,962 |
| 2011 | ~16,535 | ~16,535 | ~187,270 | ~19,201 | ~18,091 | ~224,359 |
| 2012 | ~26,174 | ~26,174 | ~201,261 | ~19,603 | ~18,520 | ~295,799 |
| 2013 | ~28,852 | ~28,852 | ~236,060 | ~21,422 | ~20,601 | ~240,773 |
| 2014 | ~15,978 | ~15,978 | ~230,748 | ~25,357 | ~24,840 | ~218,573 |
| 2015 | ~21,014 | ~21,014 | ~319,872 | ~25,234 | ~24,808 | ~244,540 |
| 2016 | ~25,364 | ~25,364 | ~376,686 | ~23,806 | ~22,687 | ~262,423 |
| 2017 | ~20,208 | ~20,208 | ~381,395 | ~25,136 | ~22,718 | ~415,871 |
| 2018 | ~40,359 | ~40,359 | ~419,242 | ~22,366 | ~19,300 | ~428,479 |
| 2019 | ~31,460 | ~31,460 | ~411,123 | ~21,737 | ~19,027 | ~432,774 |
| 2020 | ~29,543 | ~29,543 | ~410,107 | ~23,841 | ~20,520 | ~458,935 |
| 2021 | ~33,137 | ~33,137 | ~459,193 | ~22,394 | ~18,769 | ~533,482 |
| 2022 | ~20,236 | ~20,236 | ~463,811 | ~21,577 | ~17,249 | ~600,283 |
| 2023 | ~18,913 | ~18,913 | ~432,333 | ~22,103 | ~17,695 | ~518,836 |
| 2024 | ~24,084 | ~24,084 | ~396,035 | ~21,599 | ~17,311 | ~486,504 |
| 2025 | ~19,568 | ~19,568 | ~449,332 | ~21,839 | ~17,211 | ~477,877 |
| 2026 | ~27,091 | ~27,091 | ~476,351 | ~17,510 | ~13,571 | ~398,132 |
| undated | ~0 | ~0 | 4,682 | ~0 | ~0 | 75,451 |

## Method comparison

Opinion URLs by the methods that found them, all open and partial-paywall sources.

| Year | GR site index only | GR archive only | GR both | GR total | GR archive gain | GB site index only | GB archive only | GB both | GB total | GB archive gain |
|---|---|---|---|---|---|---|---|---|---|---|
| 2005 | ~5,254 | ~0 | ~0 | ~5,254 | not measured | ~8,692 | ~0 | ~0 | ~8,692 | not measured |
| 2006 | ~5,779 | ~0 | ~0 | ~5,779 | not measured | ~15,246 | ~0 | ~0 | ~15,246 | not measured |
| 2007 | ~5,640 | ~0 | ~0 | ~5,640 | not measured | ~17,434 | ~0 | ~0 | ~17,434 | not measured |
| 2008 | ~6,109 | ~0 | ~0 | ~6,109 | not measured | ~18,571 | ~0 | ~0 | ~18,571 | not measured |
| 2009 | ~10,681 | ~0 | ~0 | ~10,681 | not measured | ~19,059 | ~0 | ~0 | ~19,059 | not measured |
| 2010 | ~10,137 | ~0 | ~0 | ~10,137 | not measured | ~19,629 | ~0 | ~0 | ~19,629 | not measured |
| 2011 | ~16,535 | ~0 | ~0 | ~16,535 | not measured | ~19,201 | ~0 | ~0 | ~19,201 | not measured |
| 2012 | ~26,174 | ~0 | ~0 | ~26,174 | not measured | ~19,603 | ~0 | ~0 | ~19,603 | not measured |
| 2013 | ~28,852 | ~0 | ~0 | ~28,852 | not measured | ~21,422 | ~0 | ~0 | ~21,422 | not measured |
| 2014 | ~15,978 | ~0 | ~0 | ~15,978 | not measured | ~25,357 | ~0 | ~0 | ~25,357 | not measured |
| 2015 | ~21,014 | ~0 | ~0 | ~21,014 | not measured | ~25,234 | ~0 | ~0 | ~25,234 | not measured |
| 2016 | ~25,364 | ~0 | ~0 | ~25,364 | not measured | ~23,806 | ~0 | ~0 | ~23,806 | not measured |
| 2017 | ~20,208 | ~0 | ~0 | ~20,208 | not measured | ~25,136 | ~0 | ~0 | ~25,136 | not measured |
| 2018 | ~40,359 | ~0 | ~0 | ~40,359 | not measured | ~22,366 | ~0 | ~0 | ~22,366 | not measured |
| 2019 | ~31,460 | ~0 | ~0 | ~31,460 | not measured | ~21,737 | ~0 | ~0 | ~21,737 | not measured |
| 2020 | ~29,543 | ~0 | ~0 | ~29,543 | not measured | ~23,841 | ~0 | ~0 | ~23,841 | not measured |
| 2021 | ~33,137 | ~0 | ~0 | ~33,137 | not measured | ~22,394 | ~0 | ~0 | ~22,394 | not measured |
| 2022 | ~20,236 | ~0 | ~0 | ~20,236 | not measured | ~21,577 | ~0 | ~0 | ~21,577 | not measured |
| 2023 | ~18,913 | ~0 | ~0 | ~18,913 | not measured | ~22,103 | ~0 | ~0 | ~22,103 | not measured |
| 2024 | ~24,084 | ~0 | ~0 | ~24,084 | not measured | ~21,599 | ~0 | ~0 | ~21,599 | not measured |
| 2025 | ~19,568 | ~0 | ~0 | ~19,568 | not measured | ~21,839 | ~0 | ~0 | ~21,839 | not measured |
| 2026 | ~27,091 | ~0 | ~0 | ~27,091 | not measured | ~17,510 | ~0 | ~0 | ~17,510 | not measured |
| all years | ~442,116 | ~0 | ~0 | ~442,116 | not measured | ~453,356 | ~0 | ~0 | ~453,356 | not measured |

No archive method ran, so the archive gain is not measured.

## Thin country-years

No country-year is thin: each is expected to give 50 or more.

## Sources

| Source | Country | Access | Adapter | Status | Sitemaps read | Opinion URLs | All URLs | Listing | Expected loss |
|---|---|---|---|---|---|---|---|---|---|
| [gb-guardian-website](#gb-guardian-website) | GB | free | hand-written | ok | 2 | ~148,654 | ~149,102 | ok 9,793 URLs (528 days) | 46% |
| [gb-independent](#gb-independent) | GB | partial_paywall (**partial paywall**) | generic | ok | 606 | ~12,660 | ~2,028,186 | n/a | 48% (country median) |
| [gb-inews](#gb-inews) | GB | partial_paywall (**partial paywall**) | generic | ok | 265 | ~22,243 | ~240,104 | n/a | 48% (country median) |
| [gb-evening-standard](#gb-evening-standard) | GB | free | hand-written | ok | 239 | ~5,567 | ~1,035,277 | n/a | 50% |
| [gb-conversation-uk](#gb-conversation-uk) | GB | free | hand-written | ok | 16 | 49,325 | 49,325 | n/a | 48% |
| [gb-unherd](#gb-unherd) | GB | partial_paywall (**partial paywall**) | generic | ok | 29 | ~11,128 | ~22,198 | n/a | 48% (country median) |
| [gb-metro](#gb-metro) | GB | free | generic | ok | 402 | ~0 | ~993,588 | n/a | 48% (country median) |
| [gb-express](#gb-express) | GB | partial_paywall (**partial paywall**) | generic | ok | 835 | 766 | 1,473,235 | n/a | 67% |
| [gb-capx](#gb-capx) | GB | free | generic | ok | 13 | ~11,809 | ~11,812 | n/a | 0% |
| [gb-spiked](#gb-spiked) | GB | free | generic | ok | 28 | ~24,435 | 24,436 | n/a | 48% (country median) |
| [gb-labourlist](#gb-labourlist) | GB | free | generic | ok | 38 | 36,102 | 36,106 | n/a | 67% |
| [gb-walesonline](#gb-walesonline) | GB | free | generic | ok | 265 | ~2,310 | 1,042,376 | n/a | 48% (country median) |
| [gb-conservativehome](#gb-conservativehome) | GB | free | generic | ok | 64 | ~56,783 | 56,784 | n/a | 48% (country median) |
| [gb-politicalbetting](#gb-politicalbetting) | GB | free | generic | ok | 12 | 20,504 | 20,504 | n/a | 48% (country median) |
| [gb-slugger-otoole](#gb-slugger-otoole) | GB | free | generic | ok | 47 | ~40,887 | 40,907 | n/a | 48% (country median) |
| [gb-left-foot-forward](#gb-left-foot-forward) | GB | free | generic | ok | 27 | ~1,005 | 25,208 | n/a | 0% |
| [gb-bella-caledonia](#gb-bella-caledonia) | GB | free | generic | ok | 11 | 9,178 | 9,178 | n/a | 48% (country median) |
| [gr-tovima-website](#gr-tovima-website) | GR | free | hand-written | ok | 967 | ~55,423 | ~802,241 | n/a | 10% |
| [gr-tanea-website](#gr-tanea-website) | GR | free | hand-written | ok | 1,637 | 92,700 | 1,349,767 | n/a | 19% |
| [gr-efsyn-website](#gr-efsyn-website) | GR | free | hand-written | ok | 500 | ~47,460 | ~494,275 | n/a | 18% |
| [gr-rizospastis-website](#gr-rizospastis-website) | GR | free | hand-written | ok | 0 | ~33,764 | ~33,764 | ok 2,221 URLs (527 days) | 0% (country median) |
| [gr-eleftherostypos](#gr-eleftherostypos) | GR | free | generic | ok | 517 | ~20,034 | ~507,438 | n/a | 0% |
| [gr-capital](#gr-capital) | GR | free | generic | ok | 265 | ~24,835 | 1,134,751 | n/a | 0% (country median) |
| [gr-huffpost-gr](#gr-huffpost-gr) | GR | free | generic | ok | 152 | ~1,929 | ~298,967 | n/a | 0% |
| [gr-dimokratia](#gr-dimokratia) | GR | free | generic | ok | 347 | ~14,388 | ~172,603 | n/a | 0% |
| [gr-estia](#gr-estia) | GR | free | generic | ok | 86 | ~5,703 | ~15,043 | n/a | 0% |
| [gr-ot](#gr-ot) | GR | free | generic | ok | 232 | ~7,124 | 230,103 | n/a | 0% (country median) |
| [gr-liberal](#gr-liberal) | GR | free | generic | ok | 132 | ~25,087 | ~620,695 | n/a | 0% |
| [gr-eleftheria-larissa](#gr-eleftheria-larissa) | GR | free | generic | ok | 428 | ~23,420 | ~426,183 | n/a | 5% |
| [gr-haniotika-nea](#gr-haniotika-nea) | GR | free | generic | ok | 179 | ~90,249 | ~440,555 | n/a | 0% |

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
| 2026 | ~4,237 | ~3,789 |  |  | ~3,789 | ~0 | ~0 |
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
| 2010 | 20,937 | ~0 | 0/5 | 20,937 sitemap | ~0 | ~0 | ~0 |
| 2011 | 19,677 | ~0 | 0/5 | 19,677 sitemap | ~0 | ~0 | ~0 |
| 2012 | 112,970 | ~0 | 0/5 | 112,935 sitemap | ~0 | ~0 | ~0 |
| 2013 | 57,729 | ~0 | 0/5 | 57,729 sitemap | ~0 | ~0 | ~0 |
| 2014 | 45,481 | ~0 | 0/5 | 45,481 sitemap | ~0 | ~0 | ~0 |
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

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2017 | 395 | 395 |  |  | 395 | 0 | 0 |
| 2018 | 896 | 896 |  |  | 896 | 0 | 0 |
| 2019 | 842 | 842 |  |  | 842 | 0 | 0 |
| 2020 | ~3,005 | ~1,005 |  | ~2,000 child sample | ~1,005 | ~0 | ~0 |
| 2021 | ~2,084 | ~1,084 |  | ~1,000 child sample | ~1,084 | ~0 | ~0 |
| 2022 | ~2,094 | ~1,094 |  | ~1,000 child sample | ~1,094 | ~0 | ~0 |
| 2023 | ~2,108 | ~1,110 |  | ~998 child sample | ~1,110 | ~0 | ~0 |
| 2024 | ~2,934 | ~1,182 |  | ~1,752 child sample | ~1,182 | ~0 | ~0 |
| 2025 | ~3,828 | ~1,863 |  | ~1,965 child sample | ~1,863 | ~0 | ~0 |
| 2026 | ~4,012 | ~1,657 |  | ~2,355 child sample | ~1,657 | ~0 | ~0 |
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

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2014 | ~998 | ~998 |  | ~998 child sample | ~998 | ~0 | ~0 |
| 2015 | ~1,989 | ~1,988 |  | ~1,989 child sample | ~1,988 | ~0 | ~0 |
| 2016 | ~1,000 | ~1,000 |  | ~1,000 child sample | ~1,000 | ~0 | ~0 |
| 2017 | ~1,000 | ~1,000 |  | ~1,000 child sample | ~1,000 | ~0 | ~0 |
| 2018 | ~1,000 | ~1,000 |  | ~1,000 child sample | ~1,000 | ~0 | ~0 |
| 2019 | ~1,000 | ~1,000 |  | ~1,000 child sample | ~1,000 | ~0 | ~0 |
| 2020 | ~1,000 | ~999 |  | ~1,000 child sample | ~999 | ~0 | ~0 |
| 2021 | ~999 | ~998 |  | ~999 child sample | ~998 | ~0 | ~0 |
| 2023 | ~999 | ~999 |  | ~999 child sample | ~999 | ~0 | ~0 |
| 2024 | ~1,000 | ~1,000 |  | ~1,000 child sample | ~1,000 | ~0 | ~0 |
| 2025 | ~823 | ~823 |  | ~823 child sample | ~823 | ~0 | ~0 |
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

Slugger O'Toole (sluggerotoole.com) (GB, free, generic adapter)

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

## gr-tovima-website

To Vima website (tovima.gr) (GR, free, hand-written adapter)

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
| 2009 | 58,328 | 2,126 |  |  | 2,126 | 0 | 0 |
| 2010 | 57,421 | 2,247 |  |  | 2,247 | 0 | 0 |
| 2011 | 52,787 | 2,287 |  |  | 2,287 | 0 | 0 |
| 2012 | 53,357 | 2,379 |  |  | 2,379 | 0 | 0 |
| 2013 | 62,751 | 3,597 |  |  | 3,597 | 0 | 0 |
| 2014 | 64,161 | 3,813 |  |  | 3,813 | 0 | 0 |
| 2015 | 56,242 | 3,668 |  |  | 3,668 | 0 | 0 |
| 2016 | 45,455 | 3,449 |  |  | 3,449 | 0 | 0 |
| 2017 | 45,219 | 4,274 |  |  | 4,274 | 0 | 0 |
| 2018 | 78,963 | 6,003 |  |  | ~6,003 | ~0 | ~0 |
| 2019 | 87,215 | 6,742 |  |  | ~6,742 | ~0 | ~0 |
| 2020 | 79,299 | 7,320 |  |  | ~7,320 | ~0 | ~0 |
| 2021 | 73,961 | 6,886 |  |  | ~6,886 | ~0 | ~0 |
| 2022 | 66,582 | 5,189 |  |  | ~5,189 | ~0 | ~0 |
| 2023 | 72,874 | 4,662 |  |  | 4,662 | 0 | 0 |
| 2024 | 71,122 | 5,610 |  |  | ~5,610 | ~0 | ~0 |
| 2025 | 71,420 | 4,740 |  |  | 4,740 | 0 | 0 |
| 2026 | 83,174 | 6,402 |  |  | ~6,402 | ~0 | ~0 |
| undated | 0 | 0 |  |  | – | – | – |

## gr-efsyn-website

Efimerida ton Syntakton website (efsyn.gr) (GR, free, hand-written adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2014 | ~5,854 | ~631 |  | ~5,854 child sample | ~631 | ~0 | ~0 |
| 2015 | ~41,164 | ~4,161 |  | ~41,164 child sample | ~4,161 | ~0 | ~0 |
| 2016 | ~31,703 | ~3,363 |  | ~31,703 child sample | ~3,363 | ~0 | ~0 |
| 2017 | ~35,564 | ~3,265 |  | ~35,564 child sample | ~3,265 | ~0 | ~0 |
| 2018 | ~38,674 | ~3,471 |  | ~38,674 child sample | ~3,471 | ~0 | ~0 |
| 2019 | ~45,598 | ~3,693 |  | ~45,598 child sample | ~3,693 | ~0 | ~0 |
| 2020 | ~44,268 | ~4,371 |  | ~44,268 child sample | ~4,371 | ~0 | ~0 |
| 2021 | ~46,652 | ~4,671 |  | ~46,652 child sample | ~4,671 | ~0 | ~0 |
| 2022 | ~43,652 | ~4,128 |  | ~43,652 child sample | ~4,128 | ~0 | ~0 |
| 2023 | ~40,790 | ~3,657 |  | ~40,790 child sample | ~3,657 | ~0 | ~0 |
| 2024 | ~39,782 | ~4,521 |  | ~39,782 child sample | ~4,521 | ~0 | ~0 |
| 2025 | ~34,829 | ~3,589 |  | ~34,829 child sample | ~3,589 | ~0 | ~0 |
| 2026 | ~45,745 | ~3,939 |  | ~45,745 child sample | ~3,939 | ~0 | ~0 |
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
| 2021 | ~873 | ~873 |  |  | ~873 | ~0 | ~0 |
| 2022 | ~1,004 | ~1,004 |  |  | ~1,004 | ~0 | ~0 |
| 2023 | ~1,095 | ~1,095 |  |  | ~1,095 | ~0 | ~0 |
| 2024 | ~839 | ~839 |  |  | ~839 | ~0 | ~0 |
| 2025 | ~913 | ~913 |  |  | ~913 | ~0 | ~0 |
| 2026 | ~685 | ~685 |  |  | ~685 | ~0 | ~0 |
| undated | 0 | 0 |  |  | – | – | – |

## gr-eleftherostypos

Eleftheros Typos (eleftherostypos.gr) (GR, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2016 | ~25,919 | ~989 |  | ~25,919 child sample | ~989 | ~0 | ~0 |
| 2017 | ~36,000 | ~1,779 |  | ~36,000 child sample | ~1,779 | ~0 | ~0 |
| 2018 | ~39,000 | ~2,222 |  | ~39,000 child sample | ~2,222 | ~0 | ~0 |
| 2019 | ~38,000 | ~1,957 |  | ~38,000 child sample | ~1,957 | ~0 | ~0 |
| 2020 | ~39,795 | ~1,947 |  | ~39,795 child sample | ~1,947 | ~0 | ~0 |
| 2021 | ~44,210 | ~1,991 |  | ~44,210 child sample | ~1,991 | ~0 | ~0 |
| 2022 | ~47,234 | ~2,177 |  | ~47,234 child sample | ~2,177 | ~0 | ~0 |
| 2023 | ~56,027 | ~2,013 |  | ~56,027 child sample | ~2,013 | ~0 | ~0 |
| 2024 | ~54,984 | ~1,827 |  | ~54,984 child sample | ~1,827 | ~0 | ~0 |
| 2025 | ~60,961 | ~1,842 |  | ~60,961 child sample | ~1,842 | ~0 | ~0 |
| 2026 | ~60,942 | ~1,290 |  | ~60,939 child sample | ~1,290 | ~0 | ~0 |
| undated | 4,366 | ? | 0/0 |  | – | – | – |

## gr-capital

Capital.gr (GR, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2005 | 16,706 | ~0 | 0/5 | 16,198 sitemap | ~0 | ~0 | ~0 |
| 2006 | 28,230 | 160 |  | 28,229 sitemap | 160 | 0 | 0 |
| 2007 | 36,143 | 241 |  | 36,143 sitemap | 241 | 0 | 0 |
| 2008 | 42,443 | 537 |  | 42,442 sitemap | 537 | 0 | 0 |
| 2009 | 43,084 | 1,007 |  | 43,084 sitemap | 1,007 | 0 | 0 |
| 2010 | 47,590 | 751 |  | 47,590 sitemap | 751 | 0 | 0 |
| 2011 | 45,832 | 729 |  | 45,832 sitemap | 729 | 0 | 0 |
| 2012 | 51,286 | 999 |  | 51,286 sitemap | 999 | 0 | 0 |
| 2013 | 57,430 | 1,319 |  | 57,430 sitemap | 1,319 | 0 | 0 |
| 2014 | 63,690 | 1,354 |  | 63,690 sitemap | 1,354 | 0 | 0 |
| 2015 | 63,711 | 1,901 |  | 63,711 sitemap | 1,901 | 0 | 0 |
| 2016 | 62,917 | 1,606 |  | 62,917 sitemap | 1,606 | 0 | 0 |
| 2017 | 62,553 | 1,604 |  | 62,553 sitemap | 1,604 | 0 | 0 |
| 2018 | 53,826 | 1,669 |  | 53,826 sitemap | 1,669 | 0 | 0 |
| 2019 | 48,359 | 1,602 |  | 48,359 sitemap | 1,602 | 0 | 0 |
| 2020 | 70,523 | 1,568 |  | 70,523 sitemap | 1,568 | 0 | 0 |
| 2021 | 66,982 | 1,281 |  | 66,982 sitemap | 1,281 | 0 | 0 |
| 2022 | 62,406 | 1,186 |  | 62,406 sitemap | 1,186 | 0 | 0 |
| 2023 | 55,194 | 1,286 |  | 55,194 sitemap | 1,286 | 0 | 0 |
| 2024 | 54,203 | 1,332 |  | 54,203 sitemap | 1,332 | 0 | 0 |
| 2025 | 52,534 | 1,398 |  | 52,534 sitemap | 1,398 | 0 | 0 |
| 2026 | 49,109 | 1,305 |  | 48,930 sitemap | 1,305 | 0 | 0 |
| undated | 0 | 0 |  |  | – | – | – |

## gr-huffpost-gr

HuffPost Greece (huffingtonpost.gr) (GR, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2011 | 2 | ~0 | 0/2 |  | ~0 | ~0 | ~0 |
| 2014 | 2,840 | ~0 | 0/5 |  | ~0 | ~0 | ~0 |
| 2015 | ~27,024 | ~0 | 0/5 | ~126 child sample | ~0 | ~0 | ~0 |
| 2016 | ~30,801 | ~0 | 0/5 | ~2,689 child sample | ~0 | ~0 | ~0 |
| 2017 | ~27,551 | ~0 | 0/5 | ~588 child sample | ~0 | ~0 | ~0 |
| 2018 | ~24,445 | ~0 | 0/5 | ~887 child sample | ~0 | ~0 | ~0 |
| 2019 | ~20,290 | ~0 | 0/5 | ~1,295 child sample | ~0 | ~0 | ~0 |
| 2020 | ~20,759 | ~0 | 0/5 | ~2,279 child sample | ~0 | ~0 | ~0 |
| 2021 | ~18,162 | ~0 | 0/5 | ~1,816 child sample | ~0 | ~0 | ~0 |
| 2022 | ~22,061 | ~0 | 0/5 | ~1,332 child sample | ~0 | ~0 | ~0 |
| 2023 | ~20,510 | ~0 | 0/5 | ~269 child sample | ~0 | ~0 | ~0 |
| 2024 | ~20,103 | ~0 | 0/5 | ~903 child sample | ~0 | ~0 | ~0 |
| 2025 | ~25,452 | ~626 |  | ~20,969 child sample | ~626 | ~0 | ~0 |
| 2026 | ~38,967 | ~1,303 |  | ~38,873 child sample | ~1,303 | ~0 | ~0 |
| undated | 0 | 0 |  |  | – | – | – |

## gr-dimokratia

Dimokratia (dimokratia.gr) (GR, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2011 | ~3,997 | ~0 | 0/5 | ~3,997 child sample | ~0 | ~0 | ~0 |
| 2012 | ~6,501 | ~0 | 0/5 | ~6,500 child sample | ~0 | ~0 | ~0 |
| 2013 | ~8,999 | ~632 |  | ~8,999 child sample | ~632 | ~0 | ~0 |
| 2014 | ~8,999 | ~430 |  | ~8,999 child sample | ~430 | ~0 | ~0 |
| 2015 | ~24,146 | ~629 |  | ~24,000 child sample | ~629 | ~0 | ~0 |
| 2016 | ~12,132 | ~1,507 |  | ~11,499 child sample | ~1,507 | ~0 | ~0 |
| 2017 | ~11,634 | ~868 |  | ~11,000 child sample | ~868 | ~0 | ~0 |
| 2018 | ~12,146 | ~3,566 |  | ~11,500 child sample | ~3,566 | ~0 | ~0 |
| 2019 | ~10,125 | ~2,025 |  | ~9,500 child sample | ~2,025 | ~0 | ~0 |
| 2020 | ~3,440 | ~266 |  | ~3,356 child sample | ~266 | ~0 | ~0 |
| 2021 | ~4,499 | ~403 |  | ~4,499 child sample | ~403 | ~0 | ~0 |
| 2022 | ~4,000 | ~350 |  | ~4,000 child sample | ~350 | ~0 | ~0 |
| 2023 | ~4,499 | ~272 |  | ~4,499 child sample | ~272 | ~0 | ~0 |
| 2024 | ~4,500 | ~285 |  | ~4,500 child sample | ~285 | ~0 | ~0 |
| 2025 | ~13,999 | ~824 |  | ~13,999 child sample | ~824 | ~0 | ~0 |
| 2026 | ~38,987 | ~2,331 |  | ~38,987 child sample | ~2,331 | ~0 | ~0 |
| undated | 0 | 0 |  |  | – | – | – |

## gr-estia

Estia (estianews.gr) (GR, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2018 | ~1,478 | ~688 |  | ~1,478 child sample | ~688 | ~0 | ~0 |
| 2019 | ~1,795 | ~935 |  | ~1,795 child sample | ~935 | ~0 | ~0 |
| 2020 | ~1,819 | ~772 |  | ~1,819 child sample | ~772 | ~0 | ~0 |
| 2021 | ~1,342 | ~494 |  | ~1,342 child sample | ~494 | ~0 | ~0 |
| 2022 | ~1,522 | ~488 |  | ~1,522 child sample | ~488 | ~0 | ~0 |
| 2023 | ~1,709 | ~610 |  | ~1,709 child sample | ~610 | ~0 | ~0 |
| 2024 | ~1,884 | ~675 |  | ~1,884 child sample | ~675 | ~0 | ~0 |
| 2025 | ~1,720 | ~603 |  | ~1,720 child sample | ~603 | ~0 | ~0 |
| 2026 | ~1,774 | ~438 |  | ~1,774 child sample | ~438 | ~0 | ~0 |
| undated | 0 | 0 |  |  | – | – | – |

## gr-ot

OT.gr (Oikonomikos Taxydromos) (GR, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2021 | 38,236 | 1,141 |  |  | 1,141 | 0 | 0 |
| 2022 | 45,453 | 1,828 |  |  | 1,828 | 0 | 0 |
| 2023 | 44,665 | 1,246 |  |  | 1,246 | 0 | 0 |
| 2024 | 35,854 | 949 |  |  | 949 | 0 | 0 |
| 2025 | 34,058 | 1,035 |  |  | 1,035 | 0 | 0 |
| 2026 | 31,836 | 925 |  |  | 925 | 0 | 0 |
| undated | 1 | ? | 0/0 |  | – | – | – |

## gr-liberal

Liberal.gr (GR, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2015 | ~5,000 | ~214 |  | ~5,000 child sample | ~214 | ~0 | ~0 |
| 2016 | ~55,000 | ~2,715 |  | ~55,000 child sample | ~2,715 | ~0 | ~0 |
| 2017 | ~60,000 | ~3,442 |  | ~60,000 child sample | ~3,442 | ~0 | ~0 |
| 2018 | ~50,000 | ~4,113 |  | ~50,000 child sample | ~4,113 | ~0 | ~0 |
| 2019 | ~40,000 | ~3,994 |  | ~40,000 child sample | ~3,994 | ~0 | ~0 |
| 2020 | ~55,000 | ~3,726 |  | ~55,000 child sample | ~3,726 | ~0 | ~0 |
| 2021 | ~70,000 | ~2,606 |  | ~70,000 child sample | ~2,606 | ~0 | ~0 |
| 2022 | ~85,000 | ~1,322 |  | ~85,000 child sample | ~1,322 | ~0 | ~0 |
| 2023 | ~57,944 | ~431 |  | 27,944 sitemap; ~30,000 child sample | ~431 | ~0 | ~0 |
| 2024 | 40,755 | 493 |  | 40,755 sitemap | 493 | 0 | 0 |
| 2025 | 52,778 | 906 |  | 52,778 sitemap | 906 | 0 | 0 |
| 2026 | 49,218 | 1,125 |  | 49,218 sitemap | 1,125 | 0 | 0 |
| undated | 0 | 0 |  |  | – | – | – |

## gr-eleftheria-larissa

Eleftheria (eleftheria.gr, Larissa) (GR, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2008 | ~1,999 | ~167 |  | ~1,999 child sample | ~167 | ~0 | ~0 |
| 2009 | ~2,998 | ~344 |  | ~2,998 child sample | ~344 | ~0 | ~0 |
| 2010 | ~3,998 | ~692 |  | ~3,998 child sample | ~692 | ~0 | ~0 |
| 2011 | ~2,997 | ~344 |  | ~2,997 child sample | ~344 | ~0 | ~0 |
| 2012 | ~6,317 | ~701 |  | ~6,317 child sample | ~701 | ~0 | ~0 |
| 2013 | ~16,995 | ~824 |  | ~16,995 child sample | ~824 | ~0 | ~0 |
| 2014 | ~18,990 | ~1,200 |  | ~18,990 child sample | ~1,200 | ~0 | ~0 |
| 2015 | ~35,992 | ~1,650 |  | ~35,992 child sample | ~1,650 | ~0 | ~0 |
| 2016 | ~38,993 | ~1,243 |  | ~38,993 child sample | ~1,243 | ~0 | ~0 |
| 2017 | ~33,991 | ~1,047 |  | ~33,991 child sample | ~1,047 | ~0 | ~0 |
| 2018 | ~39,990 | ~2,548 |  | ~39,990 child sample | ~2,548 | ~0 | ~0 |
| 2019 | ~29,988 | ~2,272 |  | ~29,988 child sample | ~2,272 | ~0 | ~0 |
| 2020 | ~21,991 | ~1,354 |  | ~21,990 child sample | ~1,354 | ~0 | ~0 |
| 2021 | ~23,986 | ~757 |  | ~23,986 child sample | ~757 | ~0 | ~0 |
| 2022 | ~22,996 | ~877 |  | ~22,996 child sample | ~877 | ~0 | ~0 |
| 2023 | ~23,994 | ~2,550 |  | ~23,994 child sample | ~2,550 | ~0 | ~0 |
| 2024 | ~22,991 | ~2,377 |  | ~22,991 child sample | ~2,377 | ~0 | ~0 |
| 2025 | ~47,977 | ~1,504 |  | ~47,977 child sample | ~1,504 | ~0 | ~0 |
| 2026 | ~29,000 | ~969 |  | ~29,000 child sample | ~969 | ~0 | ~0 |
| undated | 0 | 0 |  |  | – | – | – |

## gr-haniotika-nea

Chaniotika Nea (haniotika-nea.gr, Chania) (GR, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by | Site index only | Archive only | Both |
|---|---|---|---|---|---|---|---|
| 2009 | ~605 | ~242 | 2/5 | ~605 child sample | ~242 | ~0 | ~0 |
| 2010 | ~14,965 | ~0 | 0/5 | ~14,964 child sample | ~0 | ~0 | ~0 |
| 2011 | ~29,813 | ~5,963 | 1/5 | ~29,813 child sample | ~5,963 | ~0 | ~0 |
| 2012 | ~34,827 | ~13,931 | 2/5 | ~34,827 child sample | ~13,931 | ~0 | ~0 |
| 2013 | ~39,868 | ~15,947 | 2/5 | ~39,866 child sample | ~15,947 | ~0 | ~0 |
| 2014 | ~17,359 | ~3,472 | 1/5 | ~17,355 child sample | ~3,472 | ~0 | ~0 |
| 2015 | ~17,393 | ~3,479 | 1/5 | ~17,389 child sample | ~3,479 | ~0 | ~0 |
| 2016 | ~29,823 | ~5,965 | 1/5 | ~29,821 child sample | ~5,965 | ~0 | ~0 |
| 2017 | ~29,766 | ~0 | 0/5 | ~29,765 child sample | ~0 | ~0 | ~0 |
| 2018 | ~32,255 | ~12,902 | 2/5 | ~32,254 child sample | ~12,902 | ~0 | ~0 |
| 2019 | ~27,392 | ~5,478 | 1/5 | ~27,392 child sample | ~5,478 | ~0 | ~0 |
| 2020 | ~24,834 | ~4,967 | 1/5 | ~24,833 child sample | ~4,967 | ~0 | ~0 |
| 2021 | ~24,840 | ~9,936 | 2/5 | ~24,840 child sample | ~9,936 | ~0 | ~0 |
| 2022 | ~24,811 | ~0 | 0/5 | ~24,811 child sample | ~0 | ~0 | ~0 |
| 2023 | ~27,313 | ~0 | 0/5 | ~27,313 child sample | ~0 | ~0 | ~0 |
| 2024 | ~19,882 | ~3,976 | 1/5 | ~19,882 child sample | ~3,976 | ~0 | ~0 |
| 2025 | ~24,852 | ~0 | 0/5 | ~24,852 child sample | ~0 | ~0 | ~0 |
| 2026 | ~19,957 | ~3,991 | 1/5 | ~19,957 child sample | ~3,991 | ~0 | ~0 |
| undated | 0 | 0 |  |  | – | – | – |
