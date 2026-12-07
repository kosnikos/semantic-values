"""Archive depth (method 2, sitemaps) against fake transports (no network)."""

import json
from datetime import date
from pathlib import Path

import pytest

from conftest import bare, make_source
from semval.cli import main
from semval.sampling.adapters import adapters_for
from semval.sampling.depth import (
    THIN_THRESHOLD,
    Bucket,
    DepthReport,
    LossRate,
    SourceDepth,
    child_series_dates,
    depth_sources,
    host_groups,
    load_depth,
    render_depth_md,
    run_depth,
    thin_years,
    write_depth,
)
from semval.sampling.fetch import HostGate, PoliteFetcher, Response
from semval.sampling.index import DiscoveryMethod, FetchStatus, UrlIndex
from semval.sampling.urls import canonical_url
from semval.sources import Source
from test_url_index import CountingTransport, NoClock

SINCE, UNTIL = date(2023, 1, 1), date(2024, 12, 31)
OPINION_RULES = {"include": ["^/opinion/"], "genre_rules": [{"pattern": "^/opinion/", "genre": "opinion"}]}  # fmt: skip


def urlset(*entries: str) -> str:
    return (
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + "".join(f"<url>{e}</url>" for e in entries)
        + "</urlset>"
    )


def locs(*urls: str) -> str:
    return urlset(*(f"<loc>{u}</loc>" for u in urls))


def sitemapindex(*urls: str) -> str:
    return (
        '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + "".join(f"<sitemap><loc>{u}</loc></sitemap>" for u in urls)
        + "</sitemapindex>"
    )


def article(kind: str, day: str) -> str:
    obj = {"@type": kind, "headline": "H", "datePublished": day, "articleBody": "Words. " * 120}
    return (
        f'<html><head><script type="application/ld+json">{json.dumps(obj)}</script></head>'
        "<body></body></html>"
    )


def source(sid: str = "gb-test", host: str = "a.test", **overrides) -> Source:
    fields = {"country": "GB", "url": f"https://{host}/", "languages": ["en"], **overrides}
    return Source(**make_source(id=sid, **fields))


def measure(tmp_path: Path, transport, sources: list[Source], **kw) -> DepthReport:
    def factory(gate: HostGate) -> PoliteFetcher:
        return PoliteFetcher(
            "test-agent/0", cache_dir=tmp_path / "http", transport=transport, clock=NoClock(),
            host_gate=gate,
        )  # fmt: skip

    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        return run_depth(
            sources, adapters_for(sources), SINCE, UNTIL, index=index, fetcher_factory=factory,
            **kw,
        )  # fmt: skip


def pages_calls(transport: CountingTransport) -> list[str]:
    return [u for u in transport.calls if not u.endswith("/robots.txt")]


# -- counting -------------------------------------------------------------------------------


def test_counts_per_source_year(tmp_path: Path) -> None:
    pages = {
        "https://a.test/index.xml": Response(
            200,
            sitemapindex("https://a.test/sitemap-2023-01.xml", "https://a.test/sitemap-2024-01.xml"),
        ),
        "https://a.test/sitemap-2023-01.xml": Response(200, locs(
            "https://a.test/opinion/2023/01/05/a",
            "https://a.test/news/2023/01/06/b",
            "https://a.test/news/2023/01/07/c",
        )),
        "https://a.test/sitemap-2024-01.xml": Response(200, locs(
            "https://a.test/opinion/2024/01/02/d",
            "https://a.test/opinion/2024/01/03/e/",
            "https://a.test/news/2024/01/04/f",
            "https://www.a.test/opinion/2023/01/05/a/",  # the same article again
        )),
    }  # fmt: skip
    crawl = {"sitemaps": ["https://a.test/index.xml"], **OPINION_RULES}
    transport = CountingTransport(pages)
    report = measure(tmp_path, transport, [source(crawl=crawl)])

    (src,) = report.sources
    assert src.status == "ok"
    assert bare(src.years) == {
        2023: Bucket(urls=3, opinion=1),
        2024: Bucket(urls=3, opinion=2),
    }
    assert src.undated == Bucket()
    assert sorted(pages_calls(transport)) == sorted(pages)  # sitemaps only, no article page
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        row = index.row(canonical_url("https://a.test/opinion/2023/01/05/a"))
        assert row is not None
        assert row.methods == {DiscoveryMethod.SITEMAP}
        assert row.date == date(2023, 1, 5)
        assert row.status is FetchStatus.PENDING  # news and opinion URLs alike: never fetched


def test_undated_page_not_counted(tmp_path: Path) -> None:
    body = urlset(
        "<loc>https://a.test/opinion/a</loc><lastmod>2024-05-05</lastmod>",  # modified only
        "<loc>https://a.test/opinion/b</loc>",  # no date
        "<loc>https://a.test/opinion/c</loc>",  # no date, but the page gave one earlier
        "<loc>https://a.test/opinion/2024/02/02/d</loc>",
    )
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        c = index.add("https://a.test/opinion/c", "gb-test", DiscoveryMethod.LISTING)
        index.record(c, FetchStatus.OK, page_date=date(2023, 7, 1), genre="opinion")
    crawl = {"sitemaps": ["https://a.test/s.xml"], **OPINION_RULES}
    transport = CountingTransport({"https://a.test/s.xml": Response(200, body)})
    (src,) = measure(tmp_path, transport, [source(crawl=crawl)], date_children=False).sources

    assert bare(src.years) == {2023: Bucket(urls=1, opinion=1), 2024: Bucket(urls=1, opinion=1)}
    assert bare(src.undated) == Bucket(urls=2, opinion=2)
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        assert index.row("https://a.test/opinion/a").date is None  # lastmod is not stored


def test_opaque_source_uses_sampled_share(tmp_path: Path) -> None:
    stories = [f"https://a.test/2024/03/{i:02d}/story-{i}" for i in range(1, 21)]
    live = [f"https://a.test/live/2024/03/{i:02d}/x" for i in range(1, 5)]  # fails include
    pages = {"https://a.test/s.xml": Response(200, locs(*stories, *live))}
    for i, url in enumerate(stories, start=1):
        kind = "OpinionNewsArticle" if i % 2 else "NewsArticle"
        pages[url] = Response(200, article(kind, f"2024-03-{i:02d}"))
    crawl = {"sitemaps": ["https://a.test/s.xml"], "include": [r"^/20\d\d/"], "opaque_urls": True}
    transport = CountingTransport(pages)
    (src,) = measure(tmp_path, transport, [source(crawl=crawl)], sample_per_year=5).sources

    year = src.years[2024]
    fetched = [u for u in pages_calls(transport) if u in stories]
    assert len(fetched) == 5 == year.sampled
    opinion_fetched = sum(stories.index(u) % 2 == 0 for u in fetched)
    assert year.sampled_opinion == opinion_fetched
    assert year.urls == 24
    assert year.opinion == round(20 * opinion_fetched / 5)
    assert year.opinion_estimate and not year.urls_estimate
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        for url in fetched:
            row = index.row(canonical_url(url))
            assert row.page_date is not None
            assert (row.status, row.genre) in {
                (FetchStatus.OK, "opinion"),
                (FetchStatus.WRONG_GENRE, "other"),
            }


def test_year_with_no_url_classified_is_sampled(tmp_path: Path) -> None:
    urls = [f"https://a.test/story/{i}/2024-03-0{i}" for i in range(1, 4)]
    pages = {"https://a.test/s.xml": Response(200, locs(*urls))}
    for url in urls:
        pages[url] = Response(200, article("OpinionNewsArticle", "2024-03-01"))
    crawl = {"sitemaps": ["https://a.test/s.xml"], **OPINION_RULES}
    transport = CountingTransport(pages)
    (src,) = measure(tmp_path, transport, [source(crawl=crawl)], sample_per_year=2).sources

    assert bare(src.years[2024]) == Bucket(
        urls=3, opinion=3, opinion_estimate=True, sampled=2, sampled_opinion=2
    )


def test_capped_sitemaps_scale_counts_and_mark_estimate(tmp_path: Path) -> None:
    days = [f"https://a.test/sitemap-2024-03-{d:02d}.xml" for d in range(1, 5)]
    pages = {"https://a.test/index.xml": Response(200, sitemapindex(*days))}
    for d, loc in enumerate(days, start=1):
        pages[loc] = Response(200, locs(*(
            f"https://a.test/opinion/2024/03/{d:02d}/{i}" for i in range(3)
        )))  # fmt: skip
    crawl = {"sitemaps": ["https://a.test/index.xml"], **OPINION_RULES}
    transport = CountingTransport(pages)
    report = measure(tmp_path, transport, [source(crawl=crawl)], max_sitemaps_per_year=2)

    (src,) = report.sources
    assert bare(src.years[2024]) == Bucket(
        urls=12, urls_estimate=True, opinion=12, opinion_estimate=True
    )
    assert src.sitemaps_read == 3  # the index and two of the four days
    assert "~12" in render_depth_md(report)


# -- runs -----------------------------------------------------------------------------------


def test_depth_requests_nothing_twice_across_runs(tmp_path: Path) -> None:
    stories = [f"https://a.test/2024/03/{i:02d}/story-{i}" for i in range(1, 9)]
    pages = {"https://a.test/s.xml": Response(200, locs(*stories))}
    for i, url in enumerate(stories, start=1):
        kind = "OpinionNewsArticle" if i % 2 else "NewsArticle"
        pages[url] = Response(200, article(kind, f"2024-03-{i:02d}"))
    pages[stories[0]] = Response(404, "")
    crawl = {"sitemaps": ["https://a.test/s.xml"], "include": [r"^/20\d\d/"], "opaque_urls": True}
    transport = CountingTransport(pages)
    first = measure(tmp_path, transport, [source(crawl=crawl)], sample_per_year=3)
    calls = len(pages_calls(transport))
    second = measure(tmp_path, transport, [source(crawl=crawl)], sample_per_year=3)

    assert len(pages_calls(transport)) == calls  # the rerun requested nothing new
    assert set(transport.article_calls().values()) == {1}
    assert second.sources == first.sources


def test_depth_sources_selection() -> None:
    crawl = {"sitemaps": ["https://a.test/s.xml"]}
    registry = [
        source("gb-free", crawl=crawl),
        source("gb-pp", access="partial_paywall", crawl=crawl),
        source("gb-pay", access="paywall", crawl=crawl),
        source("gb-plain"),  # no crawl block, no hand-written adapter
        source("gr-closed", country="GR", restriction_scope="tdm_all", crawl=crawl),
        source("gr-tovima-website", country="GR", url="https://www.tovima.gr/"),
        source("fr-free", country="FR", crawl=crawl),
    ]
    chosen = depth_sources(registry, ["GR", "GB"])
    assert [s.id for s in chosen] == ["gb-free", "gb-pp", "gr-tovima-website"]


def test_handwritten_source_without_crawl_is_no_sitemap(tmp_path: Path) -> None:
    tovima = source("gr-tovima-website", country="GR", host="www.tovima.gr")
    transport = CountingTransport({})
    (src,) = measure(tmp_path, transport, [tovima]).sources
    assert (src.status, src.adapter, src.sitemaps_read) == ("no sitemap", "hand-written", 0)
    assert transport.calls == []


def test_host_groups_share_a_worker(tmp_path: Path) -> None:
    a = source("gb-a", host="a.test", crawl={"sitemaps": ["https://a.test/s.xml"]})
    b = source("gb-b", host="www.a.test", crawl={"sitemaps": ["https://cdn.test/b.xml"]})
    c = source("gb-c", host="cdn.test", crawl={"sitemaps": ["https://cdn.test/c.xml"]})
    d = source("gb-d", host="d.test", crawl={"sitemaps": ["https://d.test/s.xml"]})
    groups = host_groups([a, b, c, d])
    assert [[s.id for s in g] for g in groups] == [["gb-a", "gb-b", "gb-c"], ["gb-d"]]

    made: list[PoliteFetcher] = []

    def factory(gate: HostGate) -> PoliteFetcher:
        f = PoliteFetcher("t/0", cache_dir=tmp_path / "http", transport=CountingTransport({}),
                          clock=NoClock())  # fmt: skip
        made.append(f)
        return f

    with UrlIndex(tmp_path / "urls.sqlite") as index:
        report = run_depth([a, b, c, d], adapters_for([a, b, c, d]), SINCE, UNTIL, index=index,
                           fetcher_factory=factory)  # fmt: skip
    assert len(made) == 3  # one per host group, and the archive client all of them share
    assert [s.id for s in report.sources] == ["gb-a", "gb-b", "gb-c", "gb-d"]


# -- output ---------------------------------------------------------------------------------


def sample_report() -> DepthReport:
    return DepthReport(
        generated=date(2026, 11, 24), methods=["sitemap"], countries=["GR", "GB"],
        since=SINCE, until=UNTIL, sample_per_year=5, max_sitemaps_per_year=24,
        sources=[
            SourceDepth(
                id="gb-pp", name="PP", country="GB", access="partial_paywall",
                adapter="generic", status="ok", sitemaps_read=3,
                years={2023: Bucket(urls=10, opinion=4),
                       2024: Bucket(urls=40, urls_estimate=True, opinion=12,
                                    opinion_estimate=True, sampled=5, sampled_opinion=2)},
                undated=Bucket(urls=2, opinion=1),
            ),
            SourceDepth(id="gr-tovima-website", name="To Vima", country="GR", access="free",
                        adapter="hand-written", status="no sitemap"),
        ],
    )  # fmt: skip


def test_report_marks_estimates(tmp_path: Path) -> None:
    report = sample_report()
    md = render_depth_md(report)
    assert md.index("2024") < md.index("## gb-pp")  # country x year totals come first
    assert "~40" in md and "~12" in md
    assert "| 2023 | 10 | 4 |" in md  # exact counts carry no marker
    assert "partial paywall" in md
    assert "no sitemap" in md
    assert "2/5" in md  # the sampled pages behind an estimate

    path = write_depth(report, tmp_path / "depth")
    assert path.name == "2026-11-24-sitemap.json"
    text = path.read_text(encoding="utf-8")
    assert "http" not in text  # counts only: no URLs
    assert load_depth(path) == report
    out = tmp_path / "archive-depth.md"
    assert main(["depth", "--report-only", str(path), "--report", str(out)]) == 0
    assert out.read_text(encoding="utf-8") == render_depth_md(report, path)
    assert path.as_posix() in out.read_text(encoding="utf-8")  # the actual JSON, not a default


def test_urls_dated_by_their_sitemap_counted_in_its_year(tmp_path: Path) -> None:
    pages = {
        "https://a.test/index.xml": Response(200, sitemapindex("https://a.test/s.xml?yyyy=2023")),
        "https://a.test/s.xml?yyyy=2023": Response(200, urlset(
            "<loc>https://a.test/opinion/x</loc><lastmod>2026-01-01</lastmod>",
        )),
    }  # fmt: skip
    crawl = {"sitemaps": ["https://a.test/index.xml"], **OPINION_RULES}
    (src,) = measure(tmp_path, CountingTransport(pages), [source(crawl=crawl)]).sources
    assert bare(src.years) == {2023: Bucket(urls=1, opinion=1, sitemap_dated=1)}
    assert src.undated == Bucket()


# -- fix round 1 ----------------------------------------------------------------------------


def opaque_undated_site(n: int = 30) -> tuple[dict, dict]:
    """Undated URLs (one sitemap) whose pages are dated 2024: sampling moves them."""
    stories = [f"https://a.test/story-{i}" for i in range(1, n + 1)]
    pages = {"https://a.test/s.xml": Response(200, locs(*stories))}
    for i, url in enumerate(stories, start=1):
        kind = "OpinionNewsArticle" if i % 2 else "NewsArticle"
        pages[url] = Response(200, article(kind, f"2024-03-{(i % 28) + 1:02d}"))
    crawl = {"sitemaps": ["https://a.test/s.xml"], "include": ["^/story-"], "opaque_urls": True}
    return pages, crawl


def test_rerun_with_moved_pages_is_idempotent(tmp_path: Path) -> None:
    pages, crawl = opaque_undated_site()
    transport = CountingTransport(pages)
    kw = {"sample_per_year": 3, "date_children": False}
    first = measure(tmp_path, transport, [source(crawl=crawl)], **kw)
    calls = len(pages_calls(transport))
    second = measure(tmp_path, transport, [source(crawl=crawl)], **kw)

    assert len(pages_calls(transport)) == calls  # no new request
    assert second.model_dump_json() == first.model_dump_json()
    year = first.sources[0].years[2024]  # exists only through moved (sampled) pages
    assert year.urls == 3 and year.opinion_estimate  # an opaque bucket is never exact


def test_children_dated_by_one_article(tmp_path: Path) -> None:
    kids = ["https://a.test/post-sitemap1.xml", "https://a.test/post-sitemap2.xml"]
    one = [f"https://a.test/opinion/a{i}" for i in range(3)]
    two = [f"https://a.test/opinion/b{i}" for i in range(3)]
    pages = {
        "https://a.test/index.xml": Response(200, sitemapindex(*kids)),
        kids[0]: Response(200, locs(*one)),
        kids[1]: Response(200, locs(*two)),
        one[0]: Response(200, article("OpinionNewsArticle", "2023-05-05")),
        two[0]: Response(404, ""),  # the first fails: the last one dates the child
        two[2]: Response(200, article("OpinionNewsArticle", "2024-02-02")),
    }
    crawl = {"sitemaps": ["https://a.test/index.xml"], **OPINION_RULES}
    transport = CountingTransport(pages)
    first = measure(tmp_path, transport, [source(crawl=crawl)])
    articles = [u for u in pages_calls(transport) if "/opinion/" in u]
    second = measure(tmp_path, transport, [source(crawl=crawl)])

    assert sorted(articles) == sorted([one[0], two[0], two[2]])
    assert len([u for u in pages_calls(transport) if "/opinion/" in u]) == 3  # rerun: none
    assert second.model_dump_json() == first.model_dump_json()
    (src,) = first.sources
    assert bare(src.years) == {
        2023: Bucket(urls=3, urls_estimate=True, opinion=3, opinion_estimate=True, child_dated=3),
        2024: Bucket(urls=3, urls_estimate=True, opinion=3, opinion_estimate=True, child_dated=3),
    }
    assert src.undated == Bucket()
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        assert index.row(canonical_url(one[0])).status is FetchStatus.OK
        assert index.row(canonical_url(two[0])).status is FetchStatus.GONE


def child_site() -> tuple[dict[str, Response], dict, list[str], list[str]]:
    kids = ["https://a.test/post-sitemap1.xml", "https://a.test/post-sitemap2.xml"]
    one = [
        *(f"https://a.test/opinion/a{i}" for i in range(3)),
        "https://a.test/opinion/2023/09/09/p",
    ]
    two = [f"https://a.test/opinion/b{i}" for i in range(3)]
    pages = {
        "https://a.test/index.xml": Response(200, sitemapindex(*kids)),
        kids[0]: Response(200, locs(*one)),
        kids[1]: Response(200, locs(*two)),
        one[0]: Response(200, article("OpinionNewsArticle", "2023-05-05")),
        two[0]: Response(200, article("OpinionNewsArticle", "2024-02-02")),
    }
    return pages, {"sitemaps": ["https://a.test/index.xml"], **OPINION_RULES}, one, two


def test_child_dates_recorded_in_index(tmp_path: Path) -> None:
    pages, crawl, one, two = child_site()
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:  # a better date known already
        index.add(one[2], "gb-test", DiscoveryMethod.WAYBACK, date(2023, 8, 1), "listing")
    (src,) = measure(tmp_path, CountingTransport(pages), [source(crawl=crawl)]).sources
    assert src.child_order == "oldest_first"
    # child 1 (sampled 2023-05-05): the midpoint to child 2 (2024-02-02); child 2, the last:
    # its neighbour's span again, so up to 2024-11-01, midpoint 2024-06-17
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        row = index.row(canonical_url(one[1]))
        assert row.date == date(2023, 9, 18) and row.date_kind == "sampled_child"
        assert row.status is FetchStatus.PENDING and row.page_date is None
        row = index.row(canonical_url(two[2]))
        assert row.date == date(2024, 6, 17) and row.date_kind == "sampled_child"
        row = index.row(canonical_url(one[2]))  # never over a better kind
        assert row.date == date(2023, 8, 1) and row.date_kind == "listing"
        row = index.row(canonical_url(one[3]))  # dated by its URL path: not the child's date
        assert row.date == date(2023, 9, 9) and row.date_kind == "url_path"
        dated = {r.canonical for r in index.dated_urls("gb-test", SINCE, UNTIL)}
        assert {canonical_url(u) for u in one[:3] + two} <= dated  # pool candidates now

        # a better date found later replaces it; the page's own date decides the year
        index.add(one[1], "gb-test", DiscoveryMethod.LISTING, date(2023, 6, 1), "url_path")
        assert index.row(canonical_url(one[1])).date_kind == "url_path"
        index.record(canonical_url(two[1]), FetchStatus.OK, page_date=date(2025, 1, 3),
                     genre="opinion")  # fmt: skip
        assert canonical_url(two[1]) not in {
            r.canonical for r in index.dated_urls("gb-test", SINCE, UNTIL)
        }
        row = index.row(canonical_url(two[1]))
        assert row.date_kind == "sampled_child" and row.page_date == date(2025, 1, 3)


def test_child_dates_recorded_again_without_requests(tmp_path: Path) -> None:
    pages, crawl, one, two = child_site()
    transport = CountingTransport(pages)
    first = measure(tmp_path, transport, [source(crawl=crawl)])
    calls = len(pages_calls(transport))
    path = tmp_path / "index" / "urls.sqlite"
    with UrlIndex(path) as index:  # as an index filled before the dates were recorded
        index._db.execute("UPDATE urls SET date = NULL, date_kind = NULL"
                          " WHERE date_kind = 'sampled_child'")  # fmt: skip
        index._db.commit()
        assert index.row(canonical_url(one[1])).date is None
    second = measure(tmp_path, transport, [source(crawl=crawl)])
    assert len(pages_calls(transport)) == calls  # sitemaps from the cache, dating from the index
    assert second.model_dump_json() == first.model_dump_json()
    with UrlIndex(path) as index:
        assert index.row(canonical_url(one[1])).date == date(2023, 9, 18)
        assert index.row(canonical_url(two[1])).date == date(2024, 6, 17)


def test_child_series_oldest_first() -> None:
    kids = [f"https://a.test/post-sitemap{n}.xml" for n in ("", "2", "3")]
    children = [(kids[0], date(2010, 1, 1)), (kids[2], date(2012, 1, 1)),
                (kids[1], date(2011, 1, 1)), ("https://a.test/page-sitemap.xml", date(2015, 5, 5))]  # fmt: skip
    days, order = child_series_dates(children, date(2012, 6, 30))
    assert order == "oldest_first"
    assert days == [
        date(2010, 7, 2),  # 1: midpoint of its date and child 2's
        date(2012, 3, 31),  # 3, the last: a year's span again, cut at the window end
        date(2011, 7, 2),  # 2: midpoint to child 3
        date(2015, 5, 5),  # another series of one: its sampled date
    ]


def test_child_series_newest_first() -> None:
    kids = [f"https://a.test/sitemap-posts-{n}.xml" for n in (1, 2, 3)]
    days, order = child_series_dates(
        [(kids[0], date(2020, 1, 1)), (kids[1], date(2019, 1, 1)), (kids[2], date(2018, 1, 1))],
        date(2020, 12, 31),
    )
    assert order == "newest_first"
    # the first URL of a child is its newest: a child spans back to the next one's date
    assert days == [date(2019, 7, 2), date(2018, 7, 2), date(2017, 7, 2)]


def test_child_series_without_order_keeps_dates() -> None:
    kids = [f"https://a.test/post-sitemap{n}.xml" for n in (1, 2, 3)]
    sampled = [date(2020, 1, 1), date(2021, 1, 1), date(2020, 6, 1)]  # one rise, one fall
    days, order = child_series_dates(list(zip(kids, sampled, strict=True)), date(2021, 12, 31))
    assert order == "unknown" and days == sampled
    assert child_series_dates([(kids[0], sampled[0])], date(2021, 12, 31)) == ([sampled[0]], None)
    mixed = [(kids[0], sampled[0]), (kids[1], sampled[1]),
             ("https://a.test/news-1.xml", sampled[1]), ("https://a.test/news-2.xml", sampled[0])]  # fmt: skip
    assert child_series_dates(mixed, date(2021, 12, 31))[1] == "mixed"


def test_newest_first_children_dated_by_midpoints(tmp_path: Path) -> None:
    kids = [f"https://a.test/post-sitemap{n}.xml" for n in (1, 2)]
    one = [f"https://a.test/opinion/a{i}" for i in range(2)]
    two = [f"https://a.test/opinion/b{i}" for i in range(2)]
    pages = {
        "https://a.test/index.xml": Response(200, sitemapindex(*kids)),
        kids[0]: Response(200, locs(*one)),
        kids[1]: Response(200, locs(*two)),
        one[0]: Response(200, article("OpinionNewsArticle", "2024-11-01")),
        two[0]: Response(200, article("OpinionNewsArticle", "2024-03-01")),
    }
    crawl = {"sitemaps": ["https://a.test/index.xml"], **OPINION_RULES}
    transport = CountingTransport(pages)
    report = measure(tmp_path, transport, [source(crawl=crawl)])
    calls = len(pages_calls(transport))
    again = measure(tmp_path, transport, [source(crawl=crawl)])
    assert again.model_dump_json() == report.model_dump_json()  # the dating page moved at once
    assert len(pages_calls(transport)) == calls
    (src,) = report.sources
    assert src.child_order == "newest_first"
    # child 1: midpoint of 2024-11-01 and 2024-03-01; child 2: 245 days back from 2024-03-01
    assert bare(src.years) == {
        2023: Bucket(urls=1, urls_estimate=True, opinion=1, opinion_estimate=True, child_dated=1),
        2024: Bucket(urls=3, urls_estimate=True, opinion=3, opinion_estimate=True, child_dated=2),
    }  # two[0], the dating page, moves to its own date (2024-03-01); two[1] stays in 2023
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        assert index.row(canonical_url(one[1])).date == date(2024, 7, 1)
        assert index.row(canonical_url(two[1])).date == date(2023, 10, 30)
    assert load_depth(write_depth(report, tmp_path / "depth")).sources[0].child_order == (
        "newest_first"
    )
    md = render_depth_md(report)
    assert "Child sitemaps (numbered, by their sampled dates): newest first" in md


def test_report_names_date_basis() -> None:
    report = sample_report()
    report.sources[0].years[2023].sitemap_dated = 7
    report.sources[0].years[2024].child_dated = 30
    md = render_depth_md(report)
    assert "date kind `sitemap`" in md and "`sampled_child`" in md
    assert "| 2023 | 10 | 4 |  | 7 sitemap |" in md
    assert "~30 child sample" in md


def test_url_in_two_children_dates_stably(tmp_path: Path) -> None:
    kids = ["https://a.test/post-sitemap1.xml", "https://a.test/post-sitemap2.xml"]
    x = "https://a.test/opinion/x"
    one = ["https://a.test/opinion/a0", x, "https://a.test/opinion/a2"]
    two = [x, "https://a.test/opinion/b1"]
    pages = {
        "https://a.test/index.xml": Response(200, sitemapindex(*kids)),
        kids[0]: Response(200, locs(*one)),
        kids[1]: Response(200, locs(*two)),
        one[0]: Response(200, article("OpinionNewsArticle", "2023-05-05")),
        x: Response(200, article("OpinionNewsArticle", "2024-02-02")),
        two[1]: Response(200, article("OpinionNewsArticle", "2024-06-06")),
    }
    crawl = {"sitemaps": ["https://a.test/index.xml"], **OPINION_RULES}
    transport = CountingTransport(pages)
    first = measure(tmp_path, transport, [source(crawl=crawl)])
    second = measure(tmp_path, transport, [source(crawl=crawl)])
    assert second.model_dump_json() == first.model_dump_json()
    assert x not in pages_calls(transport)  # counted in the first child: not a dating page


def test_failed_child_dating_counts_toward_the_cap(tmp_path: Path) -> None:
    kids = ["https://a.test/post-sitemap1.xml", "https://a.test/post-sitemap2.xml"]
    pages = {
        "https://a.test/index.xml": Response(200, sitemapindex(*kids)),
        kids[0]: Response(200, locs("https://a.test/opinion/a0", "https://a.test/opinion/a1")),
        kids[1]: Response(200, locs("https://a.test/opinion/b0")),
        "https://a.test/opinion/b0": Response(200, article("OpinionNewsArticle", "2024-01-01")),
    }  # both of child 1's tries fail (404): the cap of 2 tries is spent
    crawl = {"sitemaps": ["https://a.test/index.xml"], **OPINION_RULES}
    transport = CountingTransport(pages)
    (src,) = measure(tmp_path, transport, [source(crawl=crawl)], max_child_dates=2).sources
    assert "https://a.test/opinion/b0" not in pages_calls(transport)
    assert src.undated.urls == 3


# -- method comparison and thin years ---------------------------------------------------------


def methods_report() -> DepthReport:
    def src(sid: str, access: str, years: dict, loss: LossRate) -> SourceDepth:
        return SourceDepth(
            id=sid, name=sid, country="GB", access=access, adapter="generic", status="ok",
            sitemaps_read=1, years=years, loss=loss, archives={"wayback": "ok"},
        )  # fmt: skip

    def split(sitemap: int, archive: int, both: int) -> dict[str, int]:
        return {"sitemap": sitemap, "archive": archive, "both": both}

    return DepthReport(
        generated=date(2026, 11, 24), methods=["sitemap", "wayback"], countries=["GB"],
        since=SINCE, until=UNTIL, sample_per_year=5, max_sitemaps_per_year=24,
        sources=[
            src("gb-a", "free", {
                2023: Bucket(urls=200, opinion=100, by_methods=split(60, 30, 10)),
                2024: Bucket(urls=9, opinion=0, by_methods=split(0, 0, 0)),
            }, LossRate(rate=0.5, basis="own", fetched=10, ok=5)),
            src("gb-b", "free", {
                2023: Bucket(urls=80, opinion=40, opinion_estimate=True,
                             by_methods=split(40, 0, 0)),
            }, LossRate(rate=0.2, basis="country median")),
            src("gb-pp", "partial_paywall", {
                2023: Bucket(urls=300, opinion=50, by_methods=split(50, 0, 0)),
                2024: Bucket(urls=300, opinion=80, by_methods=split(80, 0, 0)),
            }, LossRate(rate=0.3, basis="assumed")),
        ],
    )  # fmt: skip


def test_method_gain_table() -> None:
    md = render_depth_md(methods_report())
    section = md[md.index("## Method comparison") : md.index("## Thin country-years")]
    # 2023: sitemap only 60+40+50, archive only 30, both 10; the sitemaps found 150+10 = 160
    assert "| 2023 | ~150 | ~30 | ~10 | ~190 | +~30 (~19%) |" in section  # one estimate: all marked
    assert "| 2024 | 80 | 0 | 0 | 80 | +0 (0%) |" in section
    # no URL found by sitemap: no percentage
    report = methods_report()
    report.sources[0].years[2024] = Bucket(
        urls=5, opinion=5, by_methods={"sitemap": 0, "archive": 5, "both": 0}
    )
    report.sources[2].years.pop(2024)
    assert "| 2024 | 0 | 5 | 0 | 5 | +5 (n/a) |" in render_depth_md(report)
    assert "archive only" in md  # the legend explains the columns


def test_by_methods_come_from_the_index_and_scale(tmp_path: Path) -> None:
    days = [f"https://a.test/sitemap-2024-03-{d:02d}.xml" for d in range(1, 5)]
    pages = {"https://a.test/index.xml": Response(200, sitemapindex(*days))}
    for d, loc in enumerate(days, start=1):
        pages[loc] = Response(200, locs(*(
            f"https://a.test/opinion/2024/03/{d:02d}/{i}" for i in range(3)
        )))  # fmt: skip
    crawl = {"sitemaps": ["https://a.test/index.xml"], **OPINION_RULES}
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:  # URLs an archive found earlier
        for d in range(1, 5):
            index.add(
                f"https://a.test/opinion/2024/03/{d:02d}/0", "gb-test", DiscoveryMethod.WAYBACK
            )
    report = measure(
        tmp_path, CountingTransport(pages), [source(crawl=crawl)], max_sitemaps_per_year=2
    )
    bucket = report.sources[0].years[2024]
    assert bucket.opinion == 12 and bucket.opinion_estimate
    assert bucket.by_methods is not None
    assert sum(bucket.by_methods.values()) == 12  # scaled with the bucket
    assert bucket.by_methods["archive"] == 0 and bucket.by_methods["both"] > 0


def test_by_methods_sitemap_only_run(tmp_path: Path) -> None:
    pages = {"https://a.test/s.xml": Response(200, locs(
        "https://a.test/opinion/2023/01/05/a", "https://a.test/news/2023/01/06/b",
    ))}  # fmt: skip
    crawl = {"sitemaps": ["https://a.test/s.xml"], **OPINION_RULES}
    (src,) = measure(tmp_path, CountingTransport(pages), [source(crawl=crawl)]).sources
    assert src.years[2023].by_methods == {"sitemap": 1, "archive": 0, "both": 0}


def seed_fetched(tmp_path: Path, ok: int, lost: int) -> None:
    """Pages of ``gb-test`` already fetched: ``ok`` opinion pages, ``lost`` gone ones."""
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        for i in range(ok + lost):
            c = index.add(f"https://a.test/opinion/seed/{i}", "gb-test", DiscoveryMethod.LISTING)
            if i < ok:
                index.record(c, FetchStatus.OK, page_date=date(2022, 2, 2), genre="opinion")
            else:
                index.record(c, FetchStatus.GONE)
        c = index.add("https://a.test/opinion/seed/t", "gb-test", DiscoveryMethod.LISTING)
        index.record(c, FetchStatus.TRANSIENT)  # not a loss
        c = index.add("https://a.test/news/seed/n", "gb-test", DiscoveryMethod.LISTING)
        index.record(c, FetchStatus.GONE)  # the URL rules call it news: not counted


def test_thin_years_listed_with_expected_losses(tmp_path: Path) -> None:
    seed_fetched(tmp_path, ok=7, lost=3)
    body = locs(*(f"https://a.test/opinion/2023/03/01/p{i}" for i in range(60)))
    crawl = {"sitemaps": ["https://a.test/s.xml"], **OPINION_RULES}
    transport = CountingTransport({"https://a.test/s.xml": Response(200, body)})
    report = measure(tmp_path, transport, [source(crawl=crawl)], date_children=False)

    (src,) = report.sources
    assert src.loss is not None and src.loss.rate == pytest.approx(0.3)
    assert (src.loss.basis, src.loss.fetched, src.loss.ok) == ("own", 10, 7)
    thin = {(t.country, t.year): t for t in thin_years(report)}
    t2023 = thin[("GB", 2023)]
    assert t2023.expected == pytest.approx(42) and t2023.shortfall == pytest.approx(8)
    assert [s.id for s in t2023.sources] == ["gb-test"]
    assert thin[("GB", 2024)].expected == 0
    assert [t.year for t in thin_years(report)] == [2024, 2023]  # biggest shortfall first
    md = render_depth_md(report)
    assert "## Thin country-years" in md and "GB 2023" in md and "30%" in md


def test_loss_rate_assumed_when_too_few_pages(tmp_path: Path) -> None:
    seed_fetched(tmp_path, ok=2, lost=2)  # four fetched opinion pages: too few
    crawl = {"sitemaps": ["https://a.test/s.xml"], **OPINION_RULES}
    pages = {"https://a.test/s.xml": Response(200, locs("https://a.test/opinion/2023/03/01/p"))}
    (src,) = measure(
        tmp_path, CountingTransport(pages), [source(crawl=crawl)], date_children=False
    ).sources
    assert src.loss is not None and src.loss.basis == "assumed" and src.loss.rate == 0.3


def test_loss_rate_country_median(tmp_path: Path) -> None:
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        for sid, host, ok in (("gb-one", "a.test", 9), ("gb-two", "b.test", 5)):
            for i in range(10):
                c = index.add(f"https://{host}/opinion/seed/{i}", sid, DiscoveryMethod.LISTING)
                if i < ok:
                    index.record(c, FetchStatus.OK, page_date=date(2022, 2, 2), genre="opinion")
                else:
                    index.record(c, FetchStatus.NOT_FREE)
    sources = [
        source(sid, host, crawl={"sitemaps": [f"https://{host}/s.xml"], **OPINION_RULES})
        for sid, host in (("gb-one", "a.test"), ("gb-two", "b.test"), ("gb-three", "c.test"))
    ]
    pages = {f"https://{h}.test/s.xml": Response(200, locs("https://x.test/a")) for h in "abc"}
    report = measure(tmp_path, CountingTransport(pages), sources, date_children=False)
    one, two, three = (s.loss for s in report.sources)
    assert one is not None and two is not None and three is not None
    assert (one.basis, one.rate) == ("own", pytest.approx(0.1))
    assert (two.basis, two.rate) == ("own", pytest.approx(0.5))
    assert (three.basis, three.rate) == ("country median", pytest.approx(0.3))


def test_old_json_without_by_methods_renders(tmp_path: Path) -> None:
    data = json.loads(sample_report().model_dump_json())
    for s in data["sources"]:
        s.pop("loss", None)
        for b in [*s["years"].values(), s["undated"]]:
            b.pop("by_methods", None)
    path = tmp_path / "old.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    md = render_depth_md(load_depth(path))
    assert "## Method comparison" in md
    assert "| 2023 | – | – | – | – |" in md
    assert "## Thin country-years" in md


def test_partial_paywall_excluded_from_main_thin_figure() -> None:
    thin = {(t.country, t.year): t for t in thin_years(methods_report())}
    # 2023: gb-a 100 x 0.5 + gb-b 40 x 0.8 = 82, not thin
    assert ("GB", 2023) not in thin
    t2024 = thin[("GB", 2024)]  # only the partial-paywall source has opinion URLs: 80 x 0.7
    assert t2024.expected == 0 and t2024.with_partial_paywall == pytest.approx(56)
    assert t2024.closes_gap and [s.id for s in t2024.partial_paywall_sources] == ["gb-pp"]
    assert all(s.id != "gb-pp" for t in thin.values() for s in t.sources)
    assert THIN_THRESHOLD == 50
    md = render_depth_md(methods_report())
    assert "with partial-paywall" in md.lower()


def depth_kwargs() -> dict:
    return {
        "generated": date(2026, 11, 24), "methods": ["sitemap"], "countries": ["GB"],
        "since": SINCE, "until": UNTIL, "sample_per_year": 5, "max_sitemaps_per_year": 24,
    }  # fmt: skip


def seed_opaque(tmp_path: Path) -> None:
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        for i, status in enumerate(
            [FetchStatus.OK] * 3
            + [FetchStatus.GONE, FetchStatus.NOT_FREE]
            + [FetchStatus.WRONG_GENRE] * 4  # judged not opinion: the share covers it
            + [FetchStatus.TRANSIENT]
        ):
            c = index.add(f"https://a.test/p/{i}", "gb-test", DiscoveryMethod.LISTING)
            index.record(c, status, genre="opinion" if status is FetchStatus.OK else None)


def test_opaque_source_gets_a_measured_loss_rate(tmp_path: Path) -> None:
    seed_opaque(tmp_path)
    crawl = {"sitemaps": ["https://a.test/s.xml"], "opaque_urls": True}
    pages = {"https://a.test/s.xml": Response(200, locs())}
    (src,) = measure(
        tmp_path, CountingTransport(pages), [source(crawl=crawl)], date_children=False
    ).sources
    assert src.loss is not None and src.loss.basis == "own"
    assert (src.loss.fetched, src.loss.ok) == (5, 3)  # 3 ok of 5; wrong genre, transient out
    assert src.loss.rate == pytest.approx(0.4)


def test_non_opaque_loss_ignores_pages_the_rules_call_news(tmp_path: Path) -> None:
    seed_fetched(tmp_path, ok=5, lost=0)  # five good opinion pages; plus a news GONE page
    crawl = {"sitemaps": ["https://a.test/s.xml"], **OPINION_RULES}
    pages = {"https://a.test/s.xml": Response(200, locs("https://a.test/opinion/2023/03/01/p"))}
    (src,) = measure(
        tmp_path, CountingTransport(pages), [source(crawl=crawl)], date_children=False
    ).sources
    assert src.loss is not None and src.loss.rate == 0 and src.loss.fetched == 5


def test_method_split_keeps_a_bounded_sample(tmp_path: Path, monkeypatch) -> None:
    from semval.sampling import depth

    monkeypatch.setattr(depth, "MEMBERS_CAP", 3)
    pages = {"https://a.test/s.xml": Response(200, locs(
        *(f"https://a.test/opinion/2023/01/05/p{i}" for i in range(12)),
        *(f"https://a.test/news/2023/01/05/n{i}" for i in range(20)),
    ))}  # fmt: skip
    crawl = {"sitemaps": ["https://a.test/s.xml"], **OPINION_RULES}
    (src,) = measure(tmp_path, CountingTransport(pages), [source(crawl=crawl)]).sources
    assert src.years[2023].opinion == 12
    bucket = src.years[2023]
    assert bucket.by_methods == {"sitemap": 12, "archive": 0, "both": 0}
    assert bucket.by_methods_estimate and not bucket.opinion_estimate  # only the split
    md = render_depth_md(DepthReport(**{**depth_kwargs(), "sources": [src]}))
    assert "| 2023 | ~12 | ~0 | ~0 | ~12 | not measured |" in md  # no archive method ran
    assert "| 2023 | 32 | 12 |" in md or "| 2023 | 12 |" in md  # the opinion total has no ~
