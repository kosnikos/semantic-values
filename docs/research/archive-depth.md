# Archive depth

Opinion-type article URLs per year, found by discovery method(s) sitemap, from 2005-01-01 to 2026-11-24. Generated 2026-11-25 by `semval depth`; the counts are in `data/depth/2026-11-25-sitemap.json`, and `semval depth --report-only data/depth/2026-11-25-sitemap.json` regenerates this page from them.

How to read the numbers:

- **All URLs**: distinct article URLs (by canonical URL) the source's sitemaps list with a date in that year. News URLs are counted here, never fetched for the pool.
- **Opinion URLs**: those whose URL path passes the source's `include` and `genre_rules`.
- **`~n` is an estimate.** Either the source has more than 24 dated sitemaps of one series in a year, so an evenly spread sample of them was read and the counts scaled up; or its URLs do not name the section (opaque URLs, or no URL classified as opinion that year), so up to 5 pages that year were fetched, judged by the source's adapter, and the opinion count is the year's URLs times the opinion share (the *Sampled* column, opinion/judged).
- **`?`**: an estimate was needed, but no sampled page could be judged.
- **Dated by**: a URL with no date of its own takes the period its archive sitemap is named for (date kind `sitemap`; for example `sitemap-articles-2009-03-05.xml` or `?yyyy=2009&mm=03`), counted as exact. A URL in a child sitemap with no dates at all takes the date of one article fetched from that child (date kind `sampled_child`): its year is an estimate, marked `~`. Any page fetched (now or earlier) puts its URL in the year of its own date.
- **undated**: URLs with no publication date in the sitemap or the URL path (a sitemap `lastmod` is not a publication date). They are in no year.
- **partial paywall**: the source's articles are partly paywalled. Its URLs are counted; any page it serves as not free is skipped. The *free access* columns leave these sources out.
- **no sitemap**: no usable sitemap, so not measured by this method.

## Totals by country and year

| Year | GR opinion | GR opinion (free access) | GR all URLs | GB opinion | GB opinion (free access) | GB all URLs |
|---|---|---|---|---|---|---|
| 2005 | ~3,094 | ~3,094 | 53,149 | ~1,822 | ~712 | ~111,177 |
| 2006 | 3,178 | 3,178 | 65,130 | ~1,511 | ~705 | ~128,713 |
| 2007 | 2,902 | 2,902 | 80,685 | ~1,328 | ~933 | ~128,027 |
| 2008 | ~3,070 | ~3,070 | 93,998 | ~1,705 | ~927 | ~153,001 |
| 2009 | ~3,133 | ~3,133 | 101,414 | ~1,753 | ~856 | ~162,844 |
| 2010 | 2,998 | 2,998 | 105,011 | ~1,872 | ~868 | ~170,058 |
| 2011 | ~3,016 | ~3,016 | ~102,618 | ~1,968 | ~858 | ~204,916 |
| 2012 | ~3,378 | ~3,378 | ~111,144 | ~1,973 | ~890 | ~276,382 |
| 2013 | ~5,548 | ~5,548 | ~129,180 | ~3,892 | ~3,071 | ~221,669 |
| 2014 | ~6,228 | ~6,228 | ~145,544 | ~7,662 | ~7,145 | ~199,509 |
| 2015 | ~10,573 | ~10,573 | ~217,287 | ~8,250 | ~7,824 | ~226,133 |
| 2016 | ~13,629 | ~13,629 | ~263,928 | ~7,370 | ~6,251 | ~244,752 |
| 2017 | ~15,232 | ~15,232 | ~278,523 | ~8,518 | ~6,100 | ~398,193 |
| 2018 | ~21,732 | ~21,732 | ~298,532 | ~8,769 | ~5,703 | ~413,982 |
| 2019 | ~20,948 | ~20,948 | ~291,387 | ~8,196 | ~5,486 | ~418,260 |
| 2020 | ~19,961 | ~19,961 | ~313,903 | ~9,337 | ~6,016 | ~443,431 |
| 2021 | ~19,473 | ~19,473 | ~364,046 | ~10,309 | ~6,684 | ~520,321 |
| 2022 | ~16,669 | ~16,669 | ~377,927 | ~10,116 | ~5,788 | ~587,534 |
| 2023 | ~14,177 | ~14,177 | ~354,247 | ~11,550 | ~7,142 | ~506,746 |
| 2024 | ~15,695 | ~15,695 | ~323,233 | ~12,022 | ~7,734 | ~475,942 |
| 2025 | ~16,111 | ~16,111 | ~353,064 | ~11,501 | ~6,873 | ~466,141 |
| 2026 | ~21,444 | ~21,444 | ~425,699 | ~8,819 | ~4,880 | ~387,376 |
| undated | ~0 | ~0 | 4,538 | ~0 | ~0 | 75,430 |

## Sources

| Source | Country | Access | Adapter | Status | Sitemaps read | Opinion URLs | All URLs |
|---|---|---|---|---|---|---|---|
| [gb-guardian-website](#gb-guardian-website) | GB | free | hand-written | **no sitemap** | 0 | 0 | 0 |
| [gb-independent](#gb-independent) | GB | partial_paywall (**partial paywall**) | generic | ok | 606 | ~12,660 | ~2,028,186 |
| [gb-inews](#gb-inews) | GB | partial_paywall (**partial paywall**) | generic | ok | 265 | ~22,243 | ~240,104 |
| [gb-evening-standard](#gb-evening-standard) | GB | free | hand-written | ok | 239 | ~5,567 | ~1,035,277 |
| [gb-conversation-uk](#gb-conversation-uk) | GB | free | hand-written | ok | 16 | 49,325 | 49,325 |
| [gb-unherd](#gb-unherd) | GB | partial_paywall (**partial paywall**) | generic | ok | 29 | ~11,128 | ~22,198 |
| [gb-metro](#gb-metro) | GB | free | generic | ok | 402 | ~0 | ~993,588 |
| [gb-express](#gb-express) | GB | partial_paywall (**partial paywall**) | generic | ok | 835 | 766 | 1,473,235 |
| [gb-capx](#gb-capx) | GB | free | generic | ok | 13 | ~11,809 | ~11,812 |
| [gb-spiked](#gb-spiked) | GB | free | generic | ok | 28 | ~24,435 | 24,436 |
| [gb-walesonline](#gb-walesonline) | GB | free | generic | ok | 265 | ~2,310 | 1,042,376 |
| [gr-tovima-website](#gr-tovima-website) | GR | free | hand-written | ok | 35 | ~2,940 | ~32,555 |
| [gr-tanea-website](#gr-tanea-website) | GR | free | hand-written | ok | 1,634 | 92,689 | 1,347,757 |
| [gr-efsyn-website](#gr-efsyn-website) | GR | free | hand-written | ok | 500 | ~47,460 | ~494,275 |
| [gr-eleftherostypos](#gr-eleftherostypos) | GR | free | generic | ok | 517 | ~20,034 | ~507,438 |
| [gr-capital](#gr-capital) | GR | free | generic | ok | 265 | ~24,835 | 1,134,751 |
| [gr-huffpost-gr](#gr-huffpost-gr) | GR | free | generic | ok | 152 | ~1,929 | ~298,967 |
| [gr-dimokratia](#gr-dimokratia) | GR | free | generic | ok | 347 | ~14,388 | ~172,603 |
| [gr-estia](#gr-estia) | GR | free | generic | ok | 86 | ~5,703 | ~15,043 |
| [gr-ot](#gr-ot) | GR | free | generic | ok | 232 | ~7,124 | 230,103 |
| [gr-liberal](#gr-liberal) | GR | free | generic | ok | 132 | ~25,087 | ~620,695 |

## gb-guardian-website

The Guardian website (theguardian.com) (GB, free, hand-written adapter). **no sitemap**

Not measured: no sitemap.

## gb-independent

The Independent website (independent.co.uk) (GB, partial_paywall, generic adapter). **partial paywall**

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by |
|---|---|---|---|---|
| 2005 | ~53,062 | ~1,110 |  | 53,062 sitemap |
| 2006 | ~42,872 | ~806 |  | 42,872 sitemap |
| 2007 | ~22,341 | ~395 |  | 22,341 sitemap |
| 2008 | ~48,083 | ~778 |  | 48,083 sitemap |
| 2009 | ~62,674 | ~897 |  | 62,674 sitemap |
| 2010 | ~83,555 | ~1,004 |  | 83,555 sitemap |
| 2011 | ~83,737 | ~1,110 |  | 83,737 sitemap |
| 2012 | ~81,267 | ~1,083 |  | 81,267 sitemap |
| 2013 | ~86,170 | ~821 |  | 86,170 sitemap |
| 2014 | ~74,095 | ~517 |  | 74,095 sitemap |
| 2015 | ~86,322 | ~426 |  | 86,322 sitemap |
| 2016 | ~72,712 | ~366 |  | 72,712 sitemap |
| 2017 | ~71,388 | ~395 |  | 71,388 sitemap |
| 2018 | ~62,491 | ~289 |  | 62,476 sitemap |
| 2019 | ~63,267 | ~365 |  | 63,267 sitemap |
| 2020 | ~82,396 | ~168 |  | 82,396 sitemap |
| 2021 | ~140,647 | ~380 |  | 140,647 sitemap |
| 2022 | ~176,143 | ~395 |  | 176,143 sitemap |
| 2023 | ~145,878 | ~426 |  | 145,878 sitemap |
| 2024 | ~136,762 | ~305 |  | 136,762 sitemap |
| 2025 | ~137,149 | ~335 |  | 137,149 sitemap |
| 2026 | ~139,746 | ~289 |  | 139,222 sitemap; ~200 child sample |
| undated | 75,429 | ? | 0/0 |  |

## gb-inews

The i Paper (inews.co.uk) (GB, partial_paywall, generic adapter). **partial paywall**

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by |
|---|---|---|---|---|
| 2016 | ~8,563 | ~753 |  | 8,563 sitemap |
| 2017 | ~16,121 | ~1,612 |  | 16,121 sitemap |
| 2018 | ~24,060 | ~1,855 |  | 24,060 sitemap |
| 2019 | ~24,272 | ~1,490 |  | 24,272 sitemap |
| 2020 | ~25,772 | ~2,135 |  | 25,772 sitemap |
| 2021 | ~30,690 | ~2,114 |  | 30,690 sitemap |
| 2022 | ~30,554 | ~2,738 |  | 30,554 sitemap |
| 2023 | ~29,763 | ~2,661 |  | 29,763 sitemap |
| 2024 | ~22,128 | ~2,669 |  | 22,128 sitemap |
| 2025 | ~15,908 | ~2,357 |  | 15,908 sitemap |
| 2026 | ~12,273 | ~1,859 |  | 12,273 sitemap |
| undated | 0 | 0 |  |  |

## gb-evening-standard

Evening Standard (standard.co.uk, incl. Comment) (GB, free, hand-written adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by |
|---|---|---|---|---|
| 2005 | 8,221 | ~0 | 0/5 | 8,221 sitemap |
| 2006 | 12,566 | ~0 | 0/5 | 12,566 sitemap |
| 2007 | 27,084 | ~0 | 0/5 | 27,084 sitemap |
| 2008 | 30,095 | ~0 | 0/5 | 30,095 sitemap |
| 2009 | 31,079 | ~0 | 0/5 | 31,079 sitemap |
| 2010 | 20,937 | ~0 | 0/5 | 20,937 sitemap |
| 2011 | 19,677 | ~0 | 0/5 | 19,677 sitemap |
| 2012 | 112,970 | ~0 | 0/5 | 112,935 sitemap |
| 2013 | 57,729 | ~0 | 0/5 | 57,729 sitemap |
| 2014 | 45,481 | ~0 | 0/5 | 45,481 sitemap |
| 2015 | 43,220 | ~0 | 0/5 | 43,220 sitemap |
| 2016 | 52,462 | 11 |  | 52,462 sitemap |
| 2017 | 52,297 | 1 |  | 52,297 sitemap |
| 2018 | 51,687 | 4 |  | 51,687 sitemap |
| 2019 | 51,907 | 2 |  | 51,907 sitemap |
| 2020 | 51,543 | 93 |  | 51,543 sitemap |
| 2021 | 55,304 | 923 |  | 55,304 sitemap |
| 2022 | 70,347 | 1,393 |  | 70,347 sitemap |
| 2023 | 74,752 | 1,327 |  | 74,752 sitemap |
| 2024 | 67,820 | 1,193 |  | 67,820 sitemap |
| 2025 | 59,455 | 488 |  | 59,455 sitemap |
| 2026 | ~38,644 | ~132 |  | 38,466 sitemap; ~178 child sample |
| undated | 0 | 0 |  |  |

## gb-conversation-uk

The Conversation UK (theconversation.com/uk) (GB, free, hand-written adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by |
|---|---|---|---|---|
| 2013 | 1,745 | 1,745 |  | 1,745 sitemap |
| 2014 | 4,586 | 4,586 |  | 4,586 sitemap |
| 2015 | 4,474 | 4,474 |  | 4,474 sitemap |
| 2016 | 4,086 | 4,086 |  | 4,086 sitemap |
| 2017 | 3,809 | 3,809 |  | 3,809 sitemap |
| 2018 | 3,569 | 3,569 |  | 3,569 sitemap |
| 2019 | 3,049 | 3,049 |  | 3,049 sitemap |
| 2020 | 3,124 | 3,124 |  | 3,124 sitemap |
| 2021 | 2,924 | 2,924 |  | 2,924 sitemap |
| 2022 | 2,943 | 2,943 |  | 2,943 sitemap |
| 2023 | 3,355 | 3,355 |  | 3,355 sitemap |
| 2024 | 4,086 | 4,086 |  | 4,086 sitemap |
| 2025 | 4,100 | 4,100 |  | 4,100 sitemap |
| 2026 | 3,475 | 3,475 |  | 3,475 sitemap |
| undated | 0 | 0 |  |  |

## gb-unherd

UnHerd (unherd.com) (GB, partial_paywall, generic adapter). **partial paywall**

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by |
|---|---|---|---|---|
| 2017 | 395 | 395 |  |  |
| 2018 | 896 | 896 |  |  |
| 2019 | 842 | 842 |  |  |
| 2020 | ~3,005 | ~1,005 |  | ~2,000 child sample |
| 2021 | ~2,084 | ~1,084 |  | ~1,000 child sample |
| 2022 | ~2,094 | ~1,094 |  | ~1,000 child sample |
| 2023 | ~2,108 | ~1,110 |  | ~998 child sample |
| 2024 | ~2,934 | ~1,182 |  | ~1,752 child sample |
| 2025 | ~3,828 | ~1,863 |  | ~1,965 child sample |
| 2026 | ~4,012 | ~1,657 |  | ~2,355 child sample |
| undated | 0 | 0 |  |  |

## gb-metro

Metro (metro.co.uk) (GB, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by |
|---|---|---|---|---|
| 2011 | ~33,230 | ~0 | 0/5 |  |
| 2012 | ~35,121 | ~0 | 0/5 |  |
| 2013 | ~45,427 | ~0 | 0/5 |  |
| 2014 | ~40,682 | ~0 | 0/5 |  |
| 2015 | ~53,396 | ~0 | 0/5 |  |
| 2016 | ~71,950 | ~0 | 0/5 |  |
| 2017 | ~80,863 | ~0 | 0/5 |  |
| 2018 | ~86,125 | ~0 | 0/5 |  |
| 2019 | ~90,550 | ~0 | 0/5 |  |
| 2020 | ~87,337 | ~0 | 0/5 |  |
| 2021 | ~79,860 | ~0 | 0/5 |  |
| 2022 | ~82,338 | ~0 | 0/5 | 228 sitemap |
| 2023 | ~71,601 | ~0 | 0/5 | 304 sitemap |
| 2024 | ~55,371 | ~0 | 0/5 | 1,098 sitemap |
| 2025 | ~46,038 | ~0 | 0/5 | 1,414 sitemap |
| 2026 | ~33,699 | ~0 | 0/5 | 232 sitemap |
| undated | 0 | 0 |  |  |

## gb-express

Daily Express (express.co.uk, incl. Comment) (GB, partial_paywall, generic adapter). **partial paywall**

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by |
|---|---|---|---|---|
| 2017 | 142,620 | 16 |  | 142,620 sitemap |
| 2018 | 160,329 | 26 |  | 160,329 sitemap |
| 2019 | 152,946 | 13 |  | 152,946 sitemap |
| 2020 | 151,440 | 13 |  | 151,440 sitemap |
| 2021 | 160,860 | 47 |  | 160,860 sitemap |
| 2022 | 167,647 | 101 |  | 167,647 sitemap |
| 2023 | 130,913 | 211 |  | 130,913 sitemap |
| 2024 | 139,343 | 132 |  | 139,343 sitemap |
| 2025 | 153,435 | 73 |  | 153,435 sitemap |
| 2026 | 113,702 | 134 |  | 113,202 sitemap |
| undated | 0 | 0 |  |  |

## gb-capx

CapX (capx.co, Centre for Policy Studies) (GB, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by |
|---|---|---|---|---|
| 2014 | ~998 | ~998 |  | ~998 child sample |
| 2015 | ~1,989 | ~1,988 |  | ~1,989 child sample |
| 2016 | ~1,000 | ~1,000 |  | ~1,000 child sample |
| 2017 | ~1,000 | ~1,000 |  | ~1,000 child sample |
| 2018 | ~1,000 | ~1,000 |  | ~1,000 child sample |
| 2019 | ~1,000 | ~1,000 |  | ~1,000 child sample |
| 2020 | ~1,000 | ~999 |  | ~1,000 child sample |
| 2021 | ~999 | ~998 |  | ~999 child sample |
| 2023 | ~999 | ~999 |  | ~999 child sample |
| 2024 | ~1,000 | ~1,000 |  | ~1,000 child sample |
| 2025 | ~823 | ~823 |  | ~823 child sample |
| 2026 | 4 | 4 |  |  |
| undated | 0 | 0 |  |  |

## gb-spiked

spiked (spiked-online.com) (GB, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by |
|---|---|---|---|---|
| 2005 | 712 | 712 |  |  |
| 2006 | 705 | 705 |  |  |
| 2007 | 933 | 933 |  |  |
| 2008 | 927 | 927 |  |  |
| 2009 | 856 | 856 |  |  |
| 2010 | 868 | 868 |  |  |
| 2011 | 858 | 858 |  |  |
| 2012 | 890 | 890 |  |  |
| 2013 | 934 | 934 |  |  |
| 2014 | 963 | 963 |  |  |
| 2015 | 954 | 954 |  |  |
| 2016 | 1,009 | 1,009 |  |  |
| 2017 | 1,212 | 1,212 |  |  |
| 2018 | 1,003 | 1,003 |  |  |
| 2019 | 1,316 | 1,316 |  |  |
| 2020 | 1,726 | 1,726 |  |  |
| 2021 | 1,781 | 1,781 |  |  |
| 2022 | 1,398 | 1,398 |  |  |
| 2023 | 1,394 | 1,394 |  |  |
| 2024 | 1,400 | 1,400 |  |  |
| 2025 | 1,379 | 1,379 |  |  |
| 2026 | 1,217 | 1,217 |  |  |
| undated | 1 | ? | 0/0 |  |

## gb-walesonline

WalesOnline (walesonline.co.uk, incl. News Opinion) (GB, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by |
|---|---|---|---|---|
| 2005 | 49,182 | ~0 | 0/5 | 49,182 sitemap |
| 2006 | 72,570 | ~0 | 0/5 | 72,570 sitemap |
| 2007 | 77,669 | ~0 | 0/5 | 77,669 sitemap |
| 2008 | 73,896 | ~0 | 0/5 | 73,896 sitemap |
| 2009 | 68,235 | ~0 | 0/5 | 68,235 sitemap |
| 2010 | 64,698 | ~0 | 0/5 | 64,698 sitemap |
| 2011 | 67,414 | ~0 | 0/5 | 67,414 sitemap |
| 2012 | 46,134 | ~0 | 0/5 | 46,134 sitemap |
| 2013 | 29,664 | 392 |  | 29,637 sitemap |
| 2014 | 32,704 | 598 |  | 32,704 sitemap |
| 2015 | 35,778 | 408 |  | 35,778 sitemap |
| 2016 | 32,970 | 145 |  | 32,970 sitemap |
| 2017 | 28,488 | 78 |  | 28,488 sitemap |
| 2018 | 22,822 | 127 |  | 22,822 sitemap |
| 2019 | 29,111 | 119 |  | 29,111 sitemap |
| 2020 | 36,088 | 74 |  | 36,088 sitemap |
| 2021 | 45,172 | 58 |  | 45,172 sitemap |
| 2022 | 54,070 | 54 |  | 54,070 sitemap |
| 2023 | 45,983 | 67 |  | 45,983 sitemap |
| 2024 | 45,098 | 55 |  | 45,098 sitemap |
| 2025 | 44,026 | 83 |  | 44,026 sitemap |
| 2026 | 40,604 | 52 |  | 40,390 sitemap |
| undated | 0 | 0 |  |  |

## gr-tovima-website

To Vima website (tovima.gr) (GR, free, hand-written adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by |
|---|---|---|---|---|
| 2008 | 4 | ~0 | 0/4 |  |
| 2009 | 2 | ~0 | 0/2 |  |
| 2016 | 1 | ~0 | 0/1 |  |
| 2017 | 2 | ~0 | 0/2 |  |
| 2019 | 5 | ~0 | 0/5 |  |
| 2021 | 2 | ~0 | 0/2 |  |
| 2022 | 17 | 1 |  |  |
| 2023 | 35 | ~0 | 0/5 |  |
| 2024 | 46 | 3 |  |  |
| 2025 | ~5,313 | ~548 |  | ~999 child sample |
| 2026 | ~26,957 | ~2,388 |  | ~3,803 child sample |
| undated | 171 | ? | 0/0 |  |

## gr-tanea-website

Ta Nea website (tanea.gr) (GR, free, hand-written adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by |
|---|---|---|---|---|
| 2005 | 36,443 | 3,094 |  |  |
| 2006 | 36,900 | 3,018 |  |  |
| 2007 | 44,542 | 2,661 |  |  |
| 2008 | 51,551 | 2,533 |  |  |
| 2009 | 58,328 | 2,126 |  |  |
| 2010 | 57,421 | 2,247 |  |  |
| 2011 | 52,787 | 2,287 |  |  |
| 2012 | 53,357 | 2,379 |  |  |
| 2013 | 62,751 | 3,597 |  |  |
| 2014 | 64,161 | 3,813 |  |  |
| 2015 | 56,242 | 3,668 |  |  |
| 2016 | 45,455 | 3,449 |  |  |
| 2017 | 45,219 | 4,274 |  |  |
| 2018 | 78,963 | 6,003 |  |  |
| 2019 | 87,215 | 6,742 |  |  |
| 2020 | 78,299 | 7,311 |  |  |
| 2021 | 73,961 | 6,886 |  |  |
| 2022 | 66,582 | 5,189 |  |  |
| 2023 | 72,874 | 4,662 |  |  |
| 2024 | 71,122 | 5,610 |  |  |
| 2025 | 71,420 | 4,740 |  |  |
| 2026 | 82,164 | 6,400 |  |  |
| undated | 0 | 0 |  |  |

## gr-efsyn-website

Efimerida ton Syntakton website (efsyn.gr) (GR, free, hand-written adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by |
|---|---|---|---|---|
| 2014 | ~5,854 | ~631 |  | ~5,854 child sample |
| 2015 | ~41,164 | ~4,161 |  | ~41,164 child sample |
| 2016 | ~31,703 | ~3,363 |  | ~31,703 child sample |
| 2017 | ~35,564 | ~3,265 |  | ~35,564 child sample |
| 2018 | ~38,674 | ~3,471 |  | ~38,674 child sample |
| 2019 | ~45,598 | ~3,693 |  | ~45,598 child sample |
| 2020 | ~44,268 | ~4,371 |  | ~44,268 child sample |
| 2021 | ~46,652 | ~4,671 |  | ~46,652 child sample |
| 2022 | ~43,652 | ~4,128 |  | ~43,652 child sample |
| 2023 | ~40,790 | ~3,657 |  | ~40,790 child sample |
| 2024 | ~39,782 | ~4,521 |  | ~39,782 child sample |
| 2025 | ~34,829 | ~3,589 |  | ~34,829 child sample |
| 2026 | ~45,745 | ~3,939 |  | ~45,745 child sample |
| undated | 0 | 0 |  |  |

## gr-eleftherostypos

Eleftheros Typos (eleftherostypos.gr) (GR, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by |
|---|---|---|---|---|
| 2016 | ~25,919 | ~989 |  | ~25,919 child sample |
| 2017 | ~36,000 | ~1,779 |  | ~36,000 child sample |
| 2018 | ~39,000 | ~2,222 |  | ~39,000 child sample |
| 2019 | ~38,000 | ~1,957 |  | ~38,000 child sample |
| 2020 | ~39,795 | ~1,947 |  | ~39,795 child sample |
| 2021 | ~44,210 | ~1,991 |  | ~44,210 child sample |
| 2022 | ~47,234 | ~2,177 |  | ~47,234 child sample |
| 2023 | ~56,027 | ~2,013 |  | ~56,027 child sample |
| 2024 | ~54,984 | ~1,827 |  | ~54,984 child sample |
| 2025 | ~60,961 | ~1,842 |  | ~60,961 child sample |
| 2026 | ~60,942 | ~1,290 |  | ~60,939 child sample |
| undated | 4,366 | ? | 0/0 |  |

## gr-capital

Capital.gr (GR, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by |
|---|---|---|---|---|
| 2005 | 16,706 | ~0 | 0/5 | 16,198 sitemap |
| 2006 | 28,230 | 160 |  | 28,229 sitemap |
| 2007 | 36,143 | 241 |  | 36,143 sitemap |
| 2008 | 42,443 | 537 |  | 42,442 sitemap |
| 2009 | 43,084 | 1,007 |  | 43,084 sitemap |
| 2010 | 47,590 | 751 |  | 47,590 sitemap |
| 2011 | 45,832 | 729 |  | 45,832 sitemap |
| 2012 | 51,286 | 999 |  | 51,286 sitemap |
| 2013 | 57,430 | 1,319 |  | 57,430 sitemap |
| 2014 | 63,690 | 1,354 |  | 63,690 sitemap |
| 2015 | 63,711 | 1,901 |  | 63,711 sitemap |
| 2016 | 62,917 | 1,606 |  | 62,917 sitemap |
| 2017 | 62,553 | 1,604 |  | 62,553 sitemap |
| 2018 | 53,826 | 1,669 |  | 53,826 sitemap |
| 2019 | 48,359 | 1,602 |  | 48,359 sitemap |
| 2020 | 70,523 | 1,568 |  | 70,523 sitemap |
| 2021 | 66,982 | 1,281 |  | 66,982 sitemap |
| 2022 | 62,406 | 1,186 |  | 62,406 sitemap |
| 2023 | 55,194 | 1,286 |  | 55,194 sitemap |
| 2024 | 54,203 | 1,332 |  | 54,203 sitemap |
| 2025 | 52,534 | 1,398 |  | 52,534 sitemap |
| 2026 | 49,109 | 1,305 |  | 48,930 sitemap |
| undated | 0 | 0 |  |  |

## gr-huffpost-gr

HuffPost Greece (huffingtonpost.gr) (GR, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by |
|---|---|---|---|---|
| 2011 | 2 | ~0 | 0/2 |  |
| 2014 | 2,840 | ~0 | 0/5 |  |
| 2015 | ~27,024 | ~0 | 0/5 | ~126 child sample |
| 2016 | ~30,801 | ~0 | 0/5 | ~2,689 child sample |
| 2017 | ~27,551 | ~0 | 0/5 | ~588 child sample |
| 2018 | ~24,445 | ~0 | 0/5 | ~887 child sample |
| 2019 | ~20,290 | ~0 | 0/5 | ~1,295 child sample |
| 2020 | ~20,759 | ~0 | 0/5 | ~2,279 child sample |
| 2021 | ~18,162 | ~0 | 0/5 | ~1,816 child sample |
| 2022 | ~22,061 | ~0 | 0/5 | ~1,332 child sample |
| 2023 | ~20,510 | ~0 | 0/5 | ~269 child sample |
| 2024 | ~20,103 | ~0 | 0/5 | ~903 child sample |
| 2025 | ~25,452 | ~626 |  | ~20,969 child sample |
| 2026 | ~38,967 | ~1,303 |  | ~38,873 child sample |
| undated | 0 | 0 |  |  |

## gr-dimokratia

Dimokratia (dimokratia.gr) (GR, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by |
|---|---|---|---|---|
| 2011 | ~3,997 | ~0 | 0/5 | ~3,997 child sample |
| 2012 | ~6,501 | ~0 | 0/5 | ~6,500 child sample |
| 2013 | ~8,999 | ~632 |  | ~8,999 child sample |
| 2014 | ~8,999 | ~430 |  | ~8,999 child sample |
| 2015 | ~24,146 | ~629 |  | ~24,000 child sample |
| 2016 | ~12,132 | ~1,507 |  | ~11,499 child sample |
| 2017 | ~11,634 | ~868 |  | ~11,000 child sample |
| 2018 | ~12,146 | ~3,566 |  | ~11,500 child sample |
| 2019 | ~10,125 | ~2,025 |  | ~9,500 child sample |
| 2020 | ~3,440 | ~266 |  | ~3,356 child sample |
| 2021 | ~4,499 | ~403 |  | ~4,499 child sample |
| 2022 | ~4,000 | ~350 |  | ~4,000 child sample |
| 2023 | ~4,499 | ~272 |  | ~4,499 child sample |
| 2024 | ~4,500 | ~285 |  | ~4,500 child sample |
| 2025 | ~13,999 | ~824 |  | ~13,999 child sample |
| 2026 | ~38,987 | ~2,331 |  | ~38,987 child sample |
| undated | 0 | 0 |  |  |

## gr-estia

Estia (estianews.gr) (GR, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by |
|---|---|---|---|---|
| 2018 | ~1,478 | ~688 |  | ~1,478 child sample |
| 2019 | ~1,795 | ~935 |  | ~1,795 child sample |
| 2020 | ~1,819 | ~772 |  | ~1,819 child sample |
| 2021 | ~1,342 | ~494 |  | ~1,342 child sample |
| 2022 | ~1,522 | ~488 |  | ~1,522 child sample |
| 2023 | ~1,709 | ~610 |  | ~1,709 child sample |
| 2024 | ~1,884 | ~675 |  | ~1,884 child sample |
| 2025 | ~1,720 | ~603 |  | ~1,720 child sample |
| 2026 | ~1,774 | ~438 |  | ~1,774 child sample |
| undated | 0 | 0 |  |  |

## gr-ot

OT.gr (Oikonomikos Taxydromos) (GR, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by |
|---|---|---|---|---|
| 2021 | 38,236 | 1,141 |  |  |
| 2022 | 45,453 | 1,828 |  |  |
| 2023 | 44,665 | 1,246 |  |  |
| 2024 | 35,854 | 949 |  |  |
| 2025 | 34,058 | 1,035 |  |  |
| 2026 | 31,836 | 925 |  |  |
| undated | 1 | ? | 0/0 |  |

## gr-liberal

Liberal.gr (GR, free, generic adapter)

| Year | All URLs | Opinion URLs | Sampled (opinion/judged) | Dated by |
|---|---|---|---|---|
| 2015 | ~5,000 | ~214 |  | ~5,000 child sample |
| 2016 | ~55,000 | ~2,715 |  | ~55,000 child sample |
| 2017 | ~60,000 | ~3,442 |  | ~60,000 child sample |
| 2018 | ~50,000 | ~4,113 |  | ~50,000 child sample |
| 2019 | ~40,000 | ~3,994 |  | ~40,000 child sample |
| 2020 | ~55,000 | ~3,726 |  | ~55,000 child sample |
| 2021 | ~70,000 | ~2,606 |  | ~70,000 child sample |
| 2022 | ~85,000 | ~1,322 |  | ~85,000 child sample |
| 2023 | ~57,944 | ~431 |  | 27,944 sitemap; ~30,000 child sample |
| 2024 | 40,755 | 493 |  | 40,755 sitemap |
| 2025 | 52,778 | 906 |  | 52,778 sitemap |
| 2026 | 49,218 | 1,125 |  | 49,218 sitemap |
| undated | 0 | 0 |  |  |
