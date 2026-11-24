"""Archive depth (method 2, sitemaps) against fake transports (no network)."""

import json
from datetime import date
from pathlib import Path

from conftest import make_source
from semval.cli import main
from semval.sampling.adapters import adapters_for
from semval.sampling.depth import (
    Bucket,
    DepthReport,
    SourceDepth,
    depth_sources,
    host_groups,
    load_depth,
    render_depth_md,
    run_depth,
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
    assert src.years == {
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

    assert src.years == {2023: Bucket(urls=1, opinion=1), 2024: Bucket(urls=1, opinion=1)}
    assert src.undated == Bucket(urls=2, opinion=2)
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

    assert src.years[2024] == Bucket(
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
    assert src.years[2024] == Bucket(urls=12, urls_estimate=True, opinion=12, opinion_estimate=True)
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
    assert len(made) == 2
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
    assert src.years == {2023: Bucket(urls=1, opinion=1, sitemap_dated=1)}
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
    assert src.years == {
        2023: Bucket(urls=3, urls_estimate=True, opinion=3, opinion_estimate=True, child_dated=3),
        2024: Bucket(urls=3, urls_estimate=True, opinion=3, opinion_estimate=True, child_dated=3),
    }
    assert src.undated == Bucket()
    with UrlIndex(tmp_path / "index" / "urls.sqlite") as index:
        assert index.row(canonical_url(one[0])).status is FetchStatus.OK
        assert index.row(canonical_url(two[0])).status is FetchStatus.GONE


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
