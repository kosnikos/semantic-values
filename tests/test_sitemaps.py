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
