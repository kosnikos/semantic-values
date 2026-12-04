"""SitemapDiscovery against a fake transport (no network)."""

import gzip
from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from semval.sampling.crawl_config import CrawlConfig, GenreRule
from semval.sampling.discovery import DiscoveredUrl
from semval.sampling.discovery.sitemaps import SitemapDiscovery
from semval.sampling.fetch import PoliteFetcher, Response
from semval.sampling.index import DiscoveryMethod
from semval.sampling.transport import decode_body
from semval.sources import Source
from test_fetch import UA, FakeClock, FakeTransport

FIXTURES = Path(__file__).parent / "fixtures" / "sitemaps"
SINCE, UNTIL = date(2024, 1, 1), date(2024, 12, 31)
OPEN_ROBOTS = Response(200, "User-agent: *\nDisallow:\n")
SOURCE = Source.model_construct(id="a", url="https://a.test/")


def xml(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def urlset(*entries: str) -> str:
    return (
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        'xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">'
        + "".join(f"<url>{e}</url>" for e in entries)
        + "</urlset>"
    )


def run(
    pages: dict[str, Response],
    tmp_path: Path,
    config: CrawlConfig,
    *,
    refresh: bool = False,
    since: date = SINCE,
    until: date = UNTIL,
) -> tuple[list[DiscoveredUrl], FakeTransport, PoliteFetcher]:
    clock = FakeClock()
    transport = FakeTransport({"https://a.test/robots.txt": OPEN_ROBOTS, **pages}, clock)
    fetcher = PoliteFetcher(UA, cache_dir=tmp_path / "http", transport=transport, clock=clock)
    found = list(SitemapDiscovery(refresh=refresh).discover(SOURCE, config, fetcher, since, until))
    return found, transport, fetcher


def test_crawl_config_validates_and_forbids_extra() -> None:
    cfg = CrawlConfig(
        sitemaps=["https://a.test/s.xml"],
        genre_rules=[GenreRule(pattern="/opinion/", genre="opinion")],
    )
    assert cfg.genre_rules[0].genre == "opinion"
    assert CrawlConfig().opaque_urls is False
    with pytest.raises(ValidationError):
        CrawlConfig(bogus=1)  # type: ignore[call-arg]


def test_decode_body_gunzips_real_gzip_bytes() -> None:
    raw = gzip.compress("<urlset>é</urlset>".encode())
    assert decode_body(raw, None) == "<urlset>é</urlset>"
    assert decode_body(b"plain", "utf-8") == "plain"


def test_gzip_size_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = gzip.compress(b"x" * 1000)
    assert decode_body(raw, None) == "x" * 1000
    monkeypatch.setattr("semval.sampling.transport.MAX_DECOMPRESSED_BYTES", 100)
    assert decode_body(raw, None) == ""


def test_sitemap_gzip_and_index(tmp_path: Path) -> None:
    gz = decode_body((FIXTURES / "sitemap-2024-03.xml.gz").read_bytes(), None)
    pages = {
        "https://a.test/index.xml": Response(200, xml("index.xml")),
        "https://a.test/sitemap-2024-03.xml.gz": Response(200, gz),
        "https://a.test/sitemap-old.xml": Response(200, urlset("<loc>https://a.test/x</loc>")),
    }
    found, transport, _ = run(pages, tmp_path, CrawlConfig(sitemaps=["https://a.test/index.xml"]))
    assert {d.url for d in found} == {
        "https://a.test/opinion/2024/03/05/example-one",
        "https://a.test/opinion/example-two",
        "https://a.test/sport/example-three",
    }
    assert all(d.method is DiscoveryMethod.SITEMAP for d in found)
    assert "https://a.test/sitemap-old.xml" not in transport.calls  # lastmod 2015


def test_child_sitemaps_outside_window_skipped(tmp_path: Path) -> None:
    index = (
        '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        "<sitemap><loc>https://a.test/sitemap-2009-03.xml</loc></sitemap>"
        "<sitemap><loc>https://a.test/post-sitemap-2009.xml</loc></sitemap>"
        "<sitemap><loc>https://a.test/2009/03/map.xml</loc></sitemap>"
        "<sitemap><loc>https://a.test/sitemap-b.xml</loc><lastmod>2023-12-31</lastmod></sitemap>"
        "<sitemap><loc>https://a.test/sitemap-2024-05.xml</loc></sitemap>"
        "</sitemapindex>"
    )
    pages = {
        "https://a.test/index.xml": Response(200, index),
        "https://a.test/sitemap-2024-05.xml": Response(200, urlset("<loc>https://a.test/ok</loc>")),
    }
    found, transport, _ = run(pages, tmp_path, CrawlConfig(sitemaps=["https://a.test/index.xml"]))
    assert [d.url for d in found] == ["https://a.test/ok"]
    requested = [c for c in transport.calls if c.endswith(".xml") and "index" not in c]
    assert requested == ["https://a.test/sitemap-2024-05.xml"]


def test_include_exclude_filters(tmp_path: Path) -> None:
    body = urlset(
        "<loc>https://a.test/opinion/a</loc>",
        "<loc>https://a.test/opinion/live/b</loc>",
        "<loc>https://a.test/sport/c</loc>",
    )
    cfg = CrawlConfig(
        sitemaps=["https://a.test/s.xml"], include=[r"^/opinion/"], exclude=[r"/live/"]
    )
    found, _, _ = run({"https://a.test/s.xml": Response(200, body)}, tmp_path, cfg)
    assert [d.url for d in found] == ["https://a.test/opinion/a"]


def test_publication_date_beats_lastmod(tmp_path: Path) -> None:
    body = xml("sitemap-2024-03.xml")
    found, _, _ = run(
        {"https://a.test/s.xml": Response(200, body)},
        tmp_path,
        CrawlConfig(sitemaps=["https://a.test/s.xml"]),
    )
    by_url = {d.url: d for d in found}
    two = by_url["https://a.test/opinion/example-two"]
    assert (two.date, two.date_kind) == (date(2024, 3, 2), "published")
    one = by_url["https://a.test/opinion/2024/03/05/example-one"]
    assert (one.date, one.date_kind) == (date(2024, 3, 5), "url_path")
    three = by_url["https://a.test/sport/example-three"]
    assert (three.date, three.date_kind) == (None, "none")


def test_lastmod_is_modified_and_not_window_filtered(tmp_path: Path) -> None:
    body = urlset("<loc>https://a.test/p/1</loc><lastmod>2010-05-05</lastmod>")
    found, _, _ = run(
        {"https://a.test/s.xml": Response(200, body)},
        tmp_path,
        CrawlConfig(sitemaps=["https://a.test/s.xml"]),
    )
    assert [(d.date, d.date_kind) for d in found] == [(date(2010, 5, 5), "modified")]


def test_url_path_date_parsed(tmp_path: Path) -> None:
    body = urlset(
        "<loc>https://a.test/2024/06/07/x</loc>",
        "<loc>https://a.test/news/2024-08-09-y</loc>",
        "<loc>https://a.test/2009/06/07/old</loc>",
        "<loc>https://a.test/c/20240910/z</loc>",
        "<loc>https://a.test/d/11.10.2024/w</loc>",
    )
    pages = {"https://a.test/s.xml": Response(200, body)}
    found, _, _ = run(pages, tmp_path, CrawlConfig(sitemaps=["https://a.test/s.xml"]))
    assert {d.url: d.date for d in found if d.date} == {
        "https://a.test/2024/06/07/x": date(2024, 6, 7),
        "https://a.test/news/2024-08-09-y": date(2024, 8, 9),
        "https://a.test/c/20240910/z": date(2024, 9, 10),
    }
    assert "https://a.test/2009/06/07/old" not in {d.url for d in found}
    cfg = CrawlConfig(
        sitemaps=["https://a.test/s.xml"],
        url_date_regex=r"/d/(?P<day>\d\d)\.(?P<month>\d\d)\.(?P<year>\d{4})/",
    )
    found, _, _ = run(pages, tmp_path / "2", cfg)
    assert {d.url: d.date for d in found}["https://a.test/d/11.10.2024/w"] == date(2024, 10, 11)


def test_extension_elements_do_not_hijack_loc_or_date(tmp_path: Path) -> None:
    ext = (
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        'xmlns:image="http://www.google.com/schemas/sitemap-image/1.1" '
        'xmlns:video="http://www.google.com/schemas/sitemap-video/1.1" '
        'xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">'
        "<url><image:image><image:loc>https://a.test/img.jpg</image:loc></image:image>"
        "<video:video><video:publication_date>2020-01-01</video:publication_date></video:video>"
        "<loc>https://a.test/page-1</loc><lastmod>2024-05-05</lastmod></url>"
        "<url><image:image><image:loc>https://a.test/img2.jpg</image:loc></image:image>"
        "<video:video><video:publication_date>2020-01-01</video:publication_date></video:video>"
        "<loc>https://a.test/page-2</loc><lastmod>2024-05-05</lastmod>"
        "<news:news><news:publication_date>2024-04-04</news:publication_date></news:news></url>"
        "</urlset>"
    )
    found, _, _ = run(
        {"https://a.test/s.xml": Response(200, ext)},
        tmp_path,
        CrawlConfig(sitemaps=["https://a.test/s.xml"]),
    )
    assert [(d.url, d.date, d.date_kind) for d in found] == [
        ("https://a.test/page-1", date(2024, 5, 5), "modified"),
        ("https://a.test/page-2", date(2024, 4, 4), "published"),
    ]


def test_malformed_sitemap_skipped(tmp_path: Path) -> None:
    pages = {
        "https://a.test/bad.xml": Response(200, "<urlset><url><loc>https://a.test/x</loc>"),
        "https://a.test/good.xml": Response(200, urlset("<loc>https://a.test/ok</loc>")),
    }
    cfg = CrawlConfig(sitemaps=["https://a.test/bad.xml", "https://a.test/good.xml"])
    found, _, _ = run(pages, tmp_path, cfg)
    assert "https://a.test/ok" in [d.url for d in found]


def test_doctype_entities_rejected(tmp_path: Path) -> None:
    bomb = '<!DOCTYPE x [<!ENTITY a "aaaa">]>' + urlset("<loc>https://a.test/&a;</loc>")
    found, _, _ = run(
        {"https://a.test/s.xml": Response(200, bomb)},
        tmp_path,
        CrawlConfig(sitemaps=["https://a.test/s.xml"]),
    )
    assert found == []


def test_disallowed_sitemap_not_requested(tmp_path: Path) -> None:
    pages = {
        "https://a.test/robots.txt": Response(200, "User-agent: *\nDisallow: /hidden/\n"),
        "https://a.test/hidden/s.xml": Response(200, urlset("<loc>https://a.test/x</loc>")),
        "https://a.test/s.xml": Response(200, urlset("<loc>https://a.test/ok</loc>")),
    }
    cfg = CrawlConfig(sitemaps=["https://a.test/hidden/s.xml", "https://a.test/s.xml"])
    found, transport, _ = run(pages, tmp_path, cfg)
    assert [d.url for d in found] == ["https://a.test/ok"]
    assert "https://a.test/hidden/s.xml" not in transport.calls


def test_robots_sitemap_lines_used_when_no_config(tmp_path: Path) -> None:
    pages = {
        "https://a.test/robots.txt": Response(
            200, "User-agent: *\nDisallow:\nSitemap: https://a.test/from-robots.xml\n"
        ),
        "https://a.test/from-robots.xml": Response(200, urlset("<loc>https://a.test/r</loc>")),
    }
    found, transport, _ = run(pages, tmp_path, CrawlConfig())
    assert [d.url for d in found] == ["https://a.test/r"]
    assert transport.calls.count("https://a.test/robots.txt") == 1


def test_refresh_bypasses_cache_for_sitemaps_only(tmp_path: Path) -> None:
    pages = {"https://a.test/s.xml": Response(200, urlset("<loc>https://a.test/r</loc>"))}
    cfg = CrawlConfig(sitemaps=["https://a.test/s.xml"])
    _, transport, fetcher = run(pages, tmp_path, cfg)
    assert transport.calls.count("https://a.test/s.xml") == 1
    list(SitemapDiscovery().discover(SOURCE, cfg, fetcher, SINCE, UNTIL))
    assert transport.calls.count("https://a.test/s.xml") == 1  # cached
    list(SitemapDiscovery(refresh=True).discover(SOURCE, cfg, fetcher, SINCE, UNTIL))
    assert transport.calls.count("https://a.test/s.xml") == 2  # refreshed


def test_large_sitemap_is_streamed(tmp_path: Path) -> None:
    body = urlset(*(f"<loc>https://a.test/p/{i}</loc>" for i in range(50_000)))
    clock = FakeClock()
    transport = FakeTransport(
        {"https://a.test/robots.txt": OPEN_ROBOTS, "https://a.test/s.xml": Response(200, body)},
        clock,
    )
    fetcher = PoliteFetcher(UA, cache_dir=tmp_path / "http", transport=transport, clock=clock)
    it = SitemapDiscovery().discover(
        SOURCE, CrawlConfig(sitemaps=["https://a.test/s.xml"]), fetcher, SINCE, UNTIL
    )
    assert next(it).url == "https://a.test/p/0"  # a generator, not a built list
    assert sum(1 for _ in it) == 49_999


def sitemapindex(*locs: str) -> str:
    return (
        '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + "".join(f"<sitemap><loc>{loc}</loc></sitemap>" for loc in locs)
        + "</sitemapindex>"
    )


def test_child_query_string_dates_filter_window(tmp_path: Path) -> None:
    index = sitemapindex(
        "https://a.test/s.xml?yyyy=2009&amp;mm=03",
        "https://a.test/s.xml?year=2009",
        "https://a.test/s.xml?date=2009-03-01",
        "https://a.test/s.xml?yyyy=2024&amp;mm=05&amp;dd=02",
        "https://a.test/s.xml?date=2024-06-01",
    )
    pages = {
        "https://a.test/index.xml": Response(200, index),
        "https://a.test/s.xml?yyyy=2024&mm=05&dd=02": Response(
            200, urlset("<loc>https://a.test/may</loc>")
        ),
        "https://a.test/s.xml?date=2024-06-01": Response(
            200, urlset("<loc>https://a.test/june</loc>")
        ),
    }
    found, transport, _ = run(pages, tmp_path, CrawlConfig(sitemaps=["https://a.test/index.xml"]))
    assert sorted(d.url for d in found) == ["https://a.test/june", "https://a.test/may"]
    assert not [c for c in transport.calls if "2009" in c]


def test_listed_start_sitemaps_window_filtered_by_name(tmp_path: Path) -> None:
    pages = {
        "https://a.test/sitemap/2024/5/": Response(200, urlset("<loc>https://a.test/new</loc>")),
        "https://a.test/sitemap/2009/3/": Response(200, urlset("<loc>https://a.test/old</loc>")),
    }
    cfg = CrawlConfig(sitemaps=["https://a.test/sitemap/2009/3/", "https://a.test/sitemap/2024/5/"])
    found, transport, _ = run(pages, tmp_path, cfg)
    assert [d.url for d in found] == ["https://a.test/new"]
    assert "https://a.test/sitemap/2009/3/" not in transport.calls


def test_sitemap_exclude_children_never_fetched(tmp_path: Path) -> None:
    index = sitemapindex(
        "https://a.test/post-sitemap.xml",
        "https://a.test/post_tag-sitemap.xml",
        "https://a.test/author-sitemap.xml",
    )
    pages = {
        "https://a.test/index.xml": Response(200, index),
        "https://a.test/post-sitemap.xml": Response(200, urlset("<loc>https://a.test/p</loc>")),
        "https://a.test/post_tag-sitemap.xml": Response(200, urlset("<loc>https://a.test/t</loc>")),
        "https://a.test/author-sitemap.xml": Response(200, urlset("<loc>https://a.test/u</loc>")),
    }
    cfg = CrawlConfig(
        sitemaps=["https://a.test/index.xml"], sitemap_exclude=[r"post_tag-", r"/author-"]
    )
    found, transport, _ = run(pages, tmp_path, cfg)
    assert [d.url for d in found] == ["https://a.test/p"]
    assert "https://a.test/post_tag-sitemap.xml" not in transport.calls
    assert "https://a.test/author-sitemap.xml" not in transport.calls


def test_max_per_year_caps_dated_children_and_weights_urls(tmp_path: Path) -> None:
    days = [f"https://a.test/sitemap-articles-2024-03-{d:02d}.xml" for d in range(1, 11)]
    index = sitemapindex(
        *days, "https://a.test/sitemap-sections.xml", "https://a.test/sitemap-2024.xml"
    )
    pages = {"https://a.test/index.xml": Response(200, index)}
    for i, loc in enumerate(days):
        pages[loc] = Response(200, urlset(f"<loc>https://a.test/day/{i}</loc>"))
    pages["https://a.test/sitemap-sections.xml"] = Response(
        200, urlset("<loc>https://a.test/sec</loc>")
    )
    pages["https://a.test/sitemap-2024.xml"] = Response(
        200, urlset("<loc>https://a.test/year</loc>")
    )
    clock = FakeClock()
    transport = FakeTransport({"https://a.test/robots.txt": OPEN_ROBOTS, **pages}, clock)
    fetcher = PoliteFetcher(UA, cache_dir=tmp_path / "http", transport=transport, clock=clock)
    discovery = SitemapDiscovery(max_per_year=2)
    cfg = CrawlConfig(sitemaps=["https://a.test/index.xml"])
    found = list(discovery.discover(SOURCE, cfg, fetcher, SINCE, UNTIL))
    fetched_days = [c for c in transport.calls if "sitemap-articles" in c]
    assert len(fetched_days) == 2  # evenly spread over the ten, not the first two
    assert fetched_days != days[:2]
    weights = {d.url: d.weight for d in found}
    assert sorted(w for u, w in weights.items() if "/day/" in u) == [5.0, 5.0]
    assert weights["https://a.test/sec"] == 1.0  # undated child: walked in full
    assert weights["https://a.test/year"] == 1.0  # dated by year only: not capped
    assert discovery.sitemaps_read == 5


def test_max_per_year_groups_by_sitemap_series(tmp_path: Path) -> None:
    months = [f"{m:02d}" for m in range(1, 13)]
    news = [f"https://a.test/news/2024{m}.xml" for m in months]
    comment = [f"https://a.test/comment/2024{m}.xml" for m in months]
    pages = {"https://a.test/index.xml": Response(200, sitemapindex(*news, *comment))}
    for loc in news + comment:
        pages[loc] = Response(200, urlset(f"<loc>{loc.replace('.xml', '/x')}</loc>"))
    clock = FakeClock()
    transport = FakeTransport({"https://a.test/robots.txt": OPEN_ROBOTS, **pages}, clock)
    fetcher = PoliteFetcher(UA, cache_dir=tmp_path / "http", transport=transport, clock=clock)
    cfg = CrawlConfig(sitemaps=["https://a.test/index.xml"])
    found = list(SitemapDiscovery(max_per_year=3).discover(SOURCE, cfg, fetcher, SINCE, UNTIL))
    assert sum("/comment/" in c for c in transport.calls) == 3  # 3 of each series, not 3 in all
    assert sum("/news/" in c for c in transport.calls) == 3
    assert {d.weight for d in found} == {4.0}


def test_lastmod_only_children_walked_in_full(tmp_path: Path) -> None:
    kids = [f"https://a.test/post-sitemap{i}.xml" for i in range(1, 6)]
    index = (
        '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + "".join(f"<sitemap><loc>{k}</loc><lastmod>2024-11-20</lastmod></sitemap>" for k in kids)
        + "</sitemapindex>"
    )
    pages = {"https://a.test/index.xml": Response(200, index)}
    for i, k in enumerate(kids):
        pages[k] = Response(200, urlset(f"<loc>https://a.test/p{i}</loc>"))
    clock = FakeClock()
    transport = FakeTransport({"https://a.test/robots.txt": OPEN_ROBOTS, **pages}, clock)
    fetcher = PoliteFetcher(UA, cache_dir=tmp_path / "http", transport=transport, clock=clock)
    cfg = CrawlConfig(sitemaps=["https://a.test/index.xml"])
    found = list(SitemapDiscovery(max_per_year=2).discover(SOURCE, cfg, fetcher, SINCE, UNTIL))
    assert len(found) == 5
    assert {d.weight for d in found} == {1.0}


def test_sitemap_named_period_dates_its_urls(tmp_path: Path) -> None:
    index = sitemapindex(
        "https://a.test/sitemap-articles-2024-03-05.xml",
        "https://a.test/s.xml?yyyy=2024&amp;mm=06",
        "https://a.test/archive-2024.xml",
    )
    pages = {
        "https://a.test/index.xml": Response(200, index),
        "https://a.test/sitemap-articles-2024-03-05.xml": Response(
            200,
            urlset(
                "<loc>https://a.test/p/1</loc><lastmod>2026-11-01</lastmod>",
                "<loc>https://a.test/p/2024/03/04/x</loc>",
            ),
        ),
        "https://a.test/s.xml?yyyy=2024&mm=06": Response(
            200, urlset("<loc>https://a.test/p/2</loc>")
        ),
        "https://a.test/archive-2024.xml": Response(200, sitemapindex("https://a.test/part-a.xml")),
        "https://a.test/part-a.xml": Response(200, urlset("<loc>https://a.test/p/3</loc>")),
    }
    found, _, _ = run(pages, tmp_path, CrawlConfig(sitemaps=["https://a.test/index.xml"]))
    assert {d.url: (d.date, d.date_kind) for d in found} == {
        "https://a.test/p/1": (date(2024, 3, 5), "sitemap"),  # beats lastmod
        "https://a.test/p/2024/03/04/x": (date(2024, 3, 4), "url_path"),  # the URL's own wins
        "https://a.test/p/2": (date(2024, 6, 1), "sitemap"),
        "https://a.test/p/3": (date(2024, 1, 1), "sitemap"),  # inherited from the parent index
    }


def test_numbered_sitemaps_are_not_dated(tmp_path: Path) -> None:
    index = sitemapindex(
        "https://a.test/post-sitemap2010.xml",  # sitemap number 2010, not the year
        "https://a.test/post-sitemap20151.xml",
        "https://a.test/sitemap-2010-03.xml",  # a month before the window
    )
    pages = {"https://a.test/index.xml": Response(200, index)}
    for loc in ("https://a.test/post-sitemap2010.xml", "https://a.test/post-sitemap20151.xml"):
        pages[loc] = Response(200, urlset(f"<loc>{loc.replace('.xml', '/p')}</loc>"))
    found, transport, _ = run(pages, tmp_path, CrawlConfig(sitemaps=["https://a.test/index.xml"]))
    assert "https://a.test/sitemap-2010-03.xml" not in transport.calls
    assert {(d.date, d.date_kind) for d in found} == {(None, "none")}
    assert len(found) == 2


def test_sitemap_ranges_stop_at_first_missing(tmp_path: Path) -> None:
    pages = {
        "https://a.test/index.xml": Response(200, sitemapindex("https://a.test/post-sitemap3.xml")),
    }
    for n in (1, 2, 3):
        pages[f"https://a.test/post-sitemap{n}.xml"] = Response(
            200, urlset(f"<loc>https://a.test/p{n}</loc>")
        )
    cfg = CrawlConfig(
        sitemaps=["https://a.test/index.xml"],
        sitemap_ranges=[{"template": "https://a.test/post-sitemap{n}.xml", "start": 1}],
    )
    found, transport, _ = run(pages, tmp_path, cfg)
    assert sorted(d.url for d in found) == [
        "https://a.test/p1",
        "https://a.test/p2",
        "https://a.test/p3",
    ]
    assert transport.calls.count("https://a.test/post-sitemap3.xml") == 1  # listed: not again
    assert "https://a.test/post-sitemap4.xml" in transport.calls  # the 404 that ends the range
    assert "https://a.test/post-sitemap5.xml" not in transport.calls
    assert {d.sitemap for d in found} == {
        "https://a.test/post-sitemap1.xml",
        "https://a.test/post-sitemap2.xml",
        "https://a.test/post-sitemap3.xml",
    }


def test_sitemap_ranges_bounded_and_monthly(tmp_path: Path) -> None:
    cfg = CrawlConfig(
        sitemap_ranges=[
            {"template": "https://a.test/n{n}.xml", "start": 2, "end": 3},
            {"template": "https://a.test/sitemap/{yyyy}/{m}/"},
        ]
    )
    _, transport, _ = run({}, tmp_path, cfg, since=date(2024, 11, 15), until=date(2025, 1, 31))
    assert [c for c in transport.calls if "robots" not in c] == [
        "https://a.test/n2.xml",
        "https://a.test/n3.xml",
        "https://a.test/sitemap/2024/11/",
        "https://a.test/sitemap/2024/12/",
        "https://a.test/sitemap/2025/1/",
    ]  # no robots.txt fallback when ranges are given


def test_sitemap_range_needs_a_placeholder() -> None:
    with pytest.raises(ValidationError):
        CrawlConfig(sitemap_ranges=[{"template": "https://a.test/s.xml"}])


def test_url_date_regex_with_year_and_month(tmp_path: Path) -> None:
    body = urlset("<loc>https://a.test/2024/03/slug/</loc>")
    cfg = CrawlConfig(
        sitemaps=["https://a.test/s.xml"],
        url_date_regex=r"^/(?P<year>20\d\d)/(?P<month>\d\d)/",
    )
    found, _, _ = run({"https://a.test/s.xml": Response(200, body)}, tmp_path, cfg)
    assert [(d.date, d.date_kind) for d in found] == [(date(2024, 3, 1), "url_path")]


def test_endless_excluded_range(tmp_path: Path) -> None:
    cfg = CrawlConfig(
        sitemap_ranges=[{"template": "https://a.test/tag-sitemap{n}.xml"}],
        sitemap_exclude=[r"tag-sitemap"],
    )
    found, transport, _ = run({}, tmp_path, cfg)  # must terminate
    assert found == [] and not [c for c in transport.calls if "tag-sitemap" in c]


def test_open_range_skips_failures_and_stops_on_gone(tmp_path: Path) -> None:
    ok = {n: Response(200, urlset(f"<loc>https://a.test/p{n}</loc>")) for n in (1, 3)}
    pages = {f"https://a.test/s{n}.xml": r for n, r in ok.items()}
    pages["https://a.test/s2.xml"] = Response(503, "busy")  # skipped, not the end
    pages["https://a.test/s4.xml"] = Response(410, "")  # the end
    cfg = CrawlConfig(sitemap_ranges=[{"template": "https://a.test/s{n}.xml"}])
    found, transport, _ = run(pages, tmp_path, cfg)
    assert sorted(d.url for d in found) == ["https://a.test/p1", "https://a.test/p3"]
    assert "https://a.test/s5.xml" not in transport.calls


def test_open_range_stops_after_three_failures(tmp_path: Path) -> None:
    pages = {"https://a.test/s1.xml": Response(200, urlset("<loc>https://a.test/p1</loc>"))}
    for n in (2, 3, 4, 5):
        pages[f"https://a.test/s{n}.xml"] = Response(503, "busy")
    cfg = CrawlConfig(sitemap_ranges=[{"template": "https://a.test/s{n}.xml"}])
    _, transport, _ = run(pages, tmp_path, cfg)
    assert "https://a.test/s4.xml" in transport.calls
    assert "https://a.test/s5.xml" not in transport.calls
