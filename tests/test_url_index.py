"""UrlIndex and IndexedFetcher: a canonical URL is requested at most once, ever (no network)."""

import hashlib
import json
from collections import Counter
from datetime import date
from pathlib import Path

import pytest
import yaml

from semval.cli import main
from semval.sampling.fetch import PoliteFetcher, Response
from semval.sampling.index import (
    DiscoveryMethod,
    FetchStatus,
    IndexedFetcher,
    UrlIndex,
    backfill,
)
from semval.sampling.sample import doc_meta_path, doc_text_path
from semval.sampling.urls import canonical_url

FREE = "<html><body><p>Open text.</p></body></html>"
PAID = '<script type="application/ld+json">{"isAccessibleForFree": false}</script>'
CHALLENGE = "<html><title>Just a moment...</title><div id='cf-chl-widget'></div></html>"
ALLOW_ALL = Response(200, "User-agent: *\nDisallow: /private/\n")


class NoClock:
    def now(self) -> float:
        return 0.0

    def sleep(self, seconds: float) -> None:
        pass


class CountingTransport:
    def __init__(self, pages: dict[str, Response]) -> None:
        self.pages = pages
        self.calls: list[str] = []

    def __call__(self, url: str, headers: dict[str, str]) -> Response:
        self.calls.append(url)
        if url.endswith("/robots.txt"):
            return self.pages.get(url, ALLOW_ALL)
        return self.pages.get(url, Response(404, ""))

    def article_calls(self) -> Counter[str]:
        return Counter(u for u in self.calls if not u.endswith("/robots.txt"))


def run(tmp_path: Path, transport: CountingTransport, urls: list[str], source: str = "s"):
    """One "run": a fresh PoliteFetcher and a reopened index over the same files."""
    fetcher = PoliteFetcher(
        "test-agent/0", cache_dir=tmp_path / "http", transport=transport, clock=NoClock()
    )
    index = UrlIndex(tmp_path / "index" / "urls.sqlite")
    indexed = IndexedFetcher(fetcher, index)
    results = {}
    for url in urls:
        index.add(url, source, DiscoveryMethod.LISTING)
        results[url] = indexed.get(url)
    return index, results


def test_rerun_requests_nothing_twice(tmp_path: Path) -> None:
    pages = {
        "https://a.test/ok": Response(200, FREE),
        "https://a.test/paid": Response(200, PAID),
        "https://a.test/gone": Response(410, ""),
        "https://a.test/forbidden": Response(403, "no"),
        "https://c.test/x": Response(403, CHALLENGE),
    }
    urls = [*pages, "https://a.test/missing", "https://a.test/private/x"]
    transport = CountingTransport(pages)
    run(tmp_path, transport, urls)
    index, results = run(tmp_path, transport, urls)

    assert set(transport.article_calls().values()) == {1}
    assert "https://a.test/private/x" not in transport.calls
    # A cached OK page is still served (a cache read is not a request): reruns re-parse it.
    assert results["https://a.test/ok"].html == FREE
    assert all(r is None for u, r in results.items() if u != "https://a.test/ok")
    status = {u: index.row(canonical_url(u)).status for u in urls}
    assert status == {
        "https://a.test/ok": FetchStatus.OK,
        "https://a.test/paid": FetchStatus.NOT_FREE,
        "https://a.test/gone": FetchStatus.GONE,
        "https://a.test/forbidden": FetchStatus.GONE,
        "https://c.test/x": FetchStatus.CHALLENGE,
        "https://a.test/missing": FetchStatus.GONE,
        "https://a.test/private/x": FetchStatus.ROBOTS,
    }


def test_transient_retried_up_to_three_times(tmp_path: Path) -> None:
    pages = {
        "https://a.test/5xx": Response(503, "busy"),
        "https://a.test/timeout": Response(0, ""),
        "https://a.test/slow": Response(429, ""),
    }
    transport = CountingTransport(pages)
    urls = list(pages)
    index, _ = run(tmp_path, transport, urls + urls)  # a second try in the same run waits
    assert transport.article_calls() == Counter({u: 1 for u in urls})
    for _ in range(4):
        index, _ = run(tmp_path, transport, urls)
    assert transport.article_calls() == Counter({u: 3 for u in urls})
    for u in urls:
        row = index.row(canonical_url(u))
        assert (row.status, row.attempts) == (FetchStatus.TRANSIENT, 3)
        assert not index.should_fetch(row.canonical)


def test_transient_then_ok(tmp_path: Path) -> None:
    transport = CountingTransport({"https://a.test/x": Response(502, "")})
    run(tmp_path, transport, ["https://a.test/x"])
    transport.pages["https://a.test/x"] = Response(200, FREE)
    index, results = run(tmp_path, transport, ["https://a.test/x"])
    assert results["https://a.test/x"].html == FREE
    assert index.row("https://a.test/x").status is FetchStatus.OK
    run(tmp_path, transport, ["https://a.test/x"])
    assert transport.article_calls()["https://a.test/x"] == 2


def test_permanent_status_never_retried(tmp_path: Path) -> None:
    index = UrlIndex(tmp_path / "index" / "urls.sqlite")
    permanent = [s for s in FetchStatus if s not in (FetchStatus.PENDING, FetchStatus.TRANSIENT)]
    urls = [f"https://a.test/{s}" for s in permanent]
    for url, status in zip(urls, permanent, strict=True):
        c = index.add(url, "s", DiscoveryMethod.SITEMAP)
        assert index.should_fetch(c)
        index.record(c, status)
        assert not index.should_fetch(c)
    index.close()
    transport = CountingTransport({u: Response(200, FREE) for u in urls})
    _, results = run(tmp_path, transport, urls)
    assert transport.calls == []
    assert all(r is None for r in results.values())


def test_methods_accumulate(tmp_path: Path) -> None:
    index = UrlIndex(tmp_path / "urls.sqlite")
    a = index.add("https://www.a.test/2025/x/", "s", DiscoveryMethod.LISTING)
    b = index.add(
        "http://a.test/2025/x?utm_source=y", "s", DiscoveryMethod.SITEMAP, date(2025, 5, 1)
    )
    c = index.add("https://a.test/2025/x", "s", DiscoveryMethod.WAYBACK)
    index.add("https://a.test/2025/x", "s", DiscoveryMethod.WAYBACK)
    index.add("https://a.test/2024/y", "s", DiscoveryMethod.SITEMAP, date(2024, 2, 2))
    index.add("https://a.test/2024/z", "s", DiscoveryMethod.COMMONCRAWL, date(2024, 3, 3))
    index.add("https://a.test/nodate", "s", DiscoveryMethod.COMMONCRAWL)
    index.add("https://b.test/2024/z", "other", DiscoveryMethod.SITEMAP, date(2024, 3, 3))
    assert a == b == c == "https://a.test/2025/x"
    assert index.row(a).methods == frozenset(
        {DiscoveryMethod.LISTING, DiscoveryMethod.SITEMAP, DiscoveryMethod.WAYBACK}
    )
    assert index.row(a).url == "https://www.a.test/2025/x/"  # the first URL seen, to fetch
    by_year = index.methods_by_source_year("s")
    assert by_year == {
        2025: Counter(
            {
                frozenset(
                    {DiscoveryMethod.LISTING, DiscoveryMethod.SITEMAP, DiscoveryMethod.WAYBACK}
                ): 1
            }
        ),
        2024: Counter(
            {frozenset({DiscoveryMethod.SITEMAP}): 1, frozenset({DiscoveryMethod.COMMONCRAWL}): 1}
        ),
    }


def test_rel_canonical_merges_after_fetch(tmp_path: Path) -> None:
    page = '<html><head><link rel="canonical" href="https://www.a.test/2025/story/"></head></html>'
    pages = {
        "https://a.test/story?id=5": Response(200, page + FREE),
        "https://a.test/story?id=5&print=1": Response(200, page + FREE),
    }
    transport = CountingTransport(pages)
    index, results = run(tmp_path, transport, ["https://a.test/story?id=5"])
    target = "https://a.test/2025/story"
    assert results["https://a.test/story?id=5"].html == page + FREE
    original = index.row("https://a.test/story?id=5")
    assert original.alias_of == target
    assert index.row(target).status is FetchStatus.OK
    assert index.row(target).methods == frozenset({DiscoveryMethod.LISTING})
    # What a caller records for the original after parsing is the target's too.
    index.record(original.canonical, FetchStatus.OK, doc_id="s:1", text_sha256="h")
    assert (index.row(target).doc_id, index.row(target).text_sha256) == ("s:1", "h")
    index.close()

    # The target is never fetched, and a second alias of a held target gives no second content.
    index, results = run(
        tmp_path, transport, ["https://www.a.test/2025/story/", "https://a.test/story?id=5&print=1"]
    )
    assert "https://www.a.test/2025/story/" not in transport.calls
    assert results == {"https://www.a.test/2025/story/": None,
                       "https://a.test/story?id=5&print=1": None}  # fmt: skip
    second = index.row("https://a.test/story?id=5&print=1")
    assert (second.alias_of, second.status, second.doc_id) == (target, FetchStatus.OK, "s:1")
    assert index.text_seen("h") == target


def test_duplicate_text_detected(tmp_path: Path) -> None:
    index = UrlIndex(tmp_path / "urls.sqlite")
    a = index.add("https://a.test/x", "s", DiscoveryMethod.LISTING)
    b = index.add("https://b.test/y", "t", DiscoveryMethod.LISTING)
    assert index.text_seen("h") is None
    index.record(a, FetchStatus.OK, doc_id="s:1", text_sha256="h")
    index.record(b, FetchStatus.DUPLICATE_TEXT, text_sha256="h")
    assert index.text_seen("h") == a
    assert index.text_seen("other") is None


def test_backfill_marks_cached_urls_fetched(tmp_path: Path) -> None:
    cache = tmp_path / "http"  # where run() looks
    cache.mkdir(parents=True)
    cached_url = "https://www.a.test/2025/cached/"
    key = hashlib.sha256(cached_url.encode()).hexdigest()
    (cache / f"{key}.html").write_text(FREE, encoding="utf-8")
    (cache / f"{key}.json").write_text(json.dumps({"url": cached_url}), encoding="utf-8")

    raw = tmp_path / "raw"
    doc_url = "https://www.a.test/2025/doc"
    doc_id = "gr-a:0123456789ab"
    text_path = doc_text_path(raw / "docs", doc_id)
    text_path.parent.mkdir(parents=True)
    text_path.write_bytes(b"Some article text.")
    meta_path = doc_meta_path(raw / "docs", doc_id)
    meta_path.write_text(json.dumps({"id": doc_id, "url": doc_url, "title": "T"}), "utf-8")
    samples = tmp_path / "samples"
    samples.mkdir()
    doc = {"id": doc_id, "source_id": "gr-a", "country": "GR", "language": "el",
           "date": "2025-04-05", "genre": "opinion", "url": doc_url, "text_sha256": "x"}  # fmt: skip
    dataset_doc = {"id": "touche:1", "source_id": "touche", "country": "ZZ", "language": "en",
                   "genre": "argument", "url": "https://zenodo.test/r", "text_sha256": "y"}  # fmt: skip
    manifest = {"name": "s", "stats": {}, "documents": [doc, dataset_doc]}
    (samples / "s.yaml").write_text(yaml.safe_dump(manifest), encoding="utf-8")

    index = UrlIndex(tmp_path / "index" / "urls.sqlite")
    counts = backfill(index, cache_dir=cache, raw_dir=raw, samples_dir=samples)
    assert counts["cache"] == 1 and counts["documents"] == 1

    row = index.row(canonical_url(doc_url))
    assert row.status is FetchStatus.OK
    assert row.methods == frozenset({DiscoveryMethod.BACKFILL})
    assert (row.doc_id, row.source_id, row.page_date) == (doc_id, "gr-a", date(2025, 4, 5))
    assert row.text_sha256 == hashlib.sha256(b"Some article text.").hexdigest()
    cached = index.row(canonical_url(cached_url))
    assert (cached.status, cached.source_id) == (FetchStatus.OK, "gr-a")  # by host
    assert index.row(canonical_url("https://zenodo.test/r")) is None  # dataset samples skipped

    # A backfilled URL is never requested; the cached page is still served.
    transport = CountingTransport({})
    _, results = run(tmp_path, transport, [cached_url, doc_url])
    assert transport.calls == []
    assert results[cached_url].html == FREE
    assert results[doc_url] is None  # not in the HTTP cache
    # Rerunning backfill changes nothing.
    assert backfill(index, cache_dir=cache, raw_dir=raw, samples_dir=samples) == counts


def test_cli_index_backfill(tmp_path: Path, capsys) -> None:
    db = tmp_path / "urls.sqlite"
    argv = ["index", "backfill", "--index", str(db), "--cache-dir", str(tmp_path / "http"),
            "--raw-dir", str(tmp_path / "raw"), "--samples-dir", str(tmp_path / "samples")]  # fmt: skip
    assert main(argv) == 0
    assert "cache: 0" in capsys.readouterr().out
    assert db.exists()


def test_host_challenge_leaves_other_urls_pending(tmp_path: Path) -> None:
    pages = {"https://c.test/a": Response(403, CHALLENGE), "https://c.test/b": Response(200, FREE)}
    transport = CountingTransport(pages)
    index, results = run(tmp_path, transport, ["https://c.test/a", "https://c.test/b"])
    assert "https://c.test/b" not in transport.calls
    assert index.row("https://c.test/a").status is FetchStatus.CHALLENGE  # a real challenge
    assert index.row("https://c.test/b").status is FetchStatus.PENDING  # never requested
    index.close()

    index, results = run(tmp_path, transport, ["https://c.test/a", "https://c.test/b"])
    assert results["https://c.test/b"].html == FREE
    assert index.row("https://c.test/b").status is FetchStatus.OK
    assert transport.article_calls() == Counter({"https://c.test/a": 1, "https://c.test/b": 1})


def test_robots_unreachable_is_transient(tmp_path: Path) -> None:
    transport = CountingTransport(
        {
            "https://r.test/robots.txt": Response(503, "busy"),
            "https://r.test/x": Response(200, FREE),
        }
    )
    index, _ = run(tmp_path, transport, ["https://r.test/x"])
    row = index.row("https://r.test/x")
    assert (row.status, row.attempts) == (FetchStatus.TRANSIENT, 1)
    assert index.should_fetch(row.canonical)
    index.close()

    del transport.pages["https://r.test/robots.txt"]  # robots.txt is back
    index, results = run(tmp_path, transport, ["https://r.test/x"])
    assert results["https://r.test/x"].html == FREE
    assert index.row("https://r.test/x").status is FetchStatus.OK
    assert transport.article_calls() == Counter({"https://r.test/x": 1})


def test_real_robots_disallow_stays_robots(tmp_path: Path) -> None:
    transport = CountingTransport(
        {"https://f.test/robots.txt": Response(403, ""), "https://f.test/x": Response(200, FREE)}
    )
    urls = ["https://a.test/private/x", "https://f.test/x"]
    index, _ = run(tmp_path, transport, urls)
    for url in urls:
        row = index.row(url)
        assert row.status is FetchStatus.ROBOTS
        assert not index.should_fetch(row.canonical)
    assert transport.article_calls() == Counter()


def test_root_or_off_host_canonical_ignored(tmp_path: Path) -> None:
    pages = {
        "https://a.test/2025/one": Response(200, '<link rel="canonical" href="https://a.test/">'),
        "https://a.test/2025/two": Response(
            200, '<link rel="canonical" href="https://other.test/2025/two">'
        ),
    }
    transport = CountingTransport(pages)
    index, results = run(tmp_path, transport, list(pages))
    for url in pages:
        assert results[url] is not None
        row = index.row(url)
        assert (row.status, row.alias_of) == (FetchStatus.OK, None)
    assert index.row("https://a.test/") is None
    assert index.row("https://other.test/2025/two") is None


def test_index_is_thread_safe_and_uses_wal(tmp_path: Path) -> None:
    import threading

    index = UrlIndex(tmp_path / "index" / "urls.sqlite")
    other = UrlIndex(tmp_path / "index" / "urls.sqlite")  # a second connection, same file
    errors: list[BaseException] = []

    def work(n: int, idx: UrlIndex) -> None:
        try:
            for i in range(100):
                canonical = idx.add(f"https://t.test/{n}/{i}", "s", DiscoveryMethod.SITEMAP)
                idx.record(canonical, FetchStatus.OK)
                assert idx.row(canonical) is not None
        except BaseException as err:  # noqa: BLE001 - surfaced by the assertion below
            errors.append(err)

    threads = [threading.Thread(target=work, args=(n, index if n % 2 else other)) for n in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    assert index._db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert index._db.execute("SELECT COUNT(*) FROM urls WHERE status = 'ok'").fetchone()[0] == 800
    index.close()
    other.close()


def test_add_many_returns_known_page_dates(tmp_path: Path) -> None:
    with UrlIndex(tmp_path / "urls.sqlite") as index:
        c = index.add("https://t.test/a", "s", DiscoveryMethod.LISTING)
        index.record(c, FetchStatus.OK, page_date=date(2020, 2, 2), genre="opinion")
        known = index.add_many(
            [
                ("https://www.t.test/a/", "s", DiscoveryMethod.SITEMAP, None),
                ("https://t.test/b", "s", DiscoveryMethod.SITEMAP, date(2021, 1, 1)),
            ]
        )
        assert known == {
            "https://t.test/a": (date(2020, 2, 2), "opinion"),
            "https://t.test/b": (None, None),
        }
        assert index.row("https://t.test/a").methods == {
            DiscoveryMethod.LISTING,
            DiscoveryMethod.SITEMAP,
        }
        assert index.row("https://t.test/b").date == date(2021, 1, 1)


def test_set_dates_follows_the_add_rule(tmp_path: Path) -> None:
    """``set_dates`` gives the same date as ``add`` would, for every stored kind and date."""
    stored = [None, "published", "url_path", "listing", "sitemap", "sampled_child",
              "first_capture", "lastmod"]  # fmt: skip
    old_days = [date(2020, 1, 1), date(2020, 6, 1)]
    new_day = date(2020, 3, 1)
    with UrlIndex(tmp_path / "a.sqlite") as by_add, UrlIndex(tmp_path / "b.sqlite") as by_set:
        for kind in ["published", "sitemap", "sampled_child", "first_capture"]:
            urls = [f"https://x.test/{kind}/none"]
            for index in (by_add, by_set):
                index.add(urls[0], "s", DiscoveryMethod.SITEMAP)  # undated
            for old in stored:
                for day in old_days:
                    url = f"https://x.test/{kind}/{old}/{day}"
                    urls.append(url)
                    for index in (by_add, by_set):
                        index.add(url, "s", DiscoveryMethod.SITEMAP, day, old)
            for url in urls:
                by_add.add(url, "s", DiscoveryMethod.SITEMAP, new_day, kind)
            by_set.set_dates([(canonical_url(u), new_day) for u in urls], kind)
            for url in urls:
                a, b = by_add.row(canonical_url(url)), by_set.row(canonical_url(url))
                assert (a.date, a.date_kind) == (b.date, b.date_kind), url
        by_set.set_dates([("https://x.test/unknown", new_day)], "sampled_child")
        assert by_set.row("https://x.test/unknown") is None


def _failed_rows(index: UrlIndex) -> None:
    """Rows of source ``s`` (and one of ``t``) with permanent parse outcomes, 2014-2020."""
    for name, day, status in [
        ("a", date(2014, 5, 1), FetchStatus.PARSE_ERROR),
        ("b", date(2016, 5, 1), FetchStatus.TOO_SHORT),
        ("c", date(2020, 5, 1), FetchStatus.PARSE_ERROR),
        ("d", date(2014, 6, 1), FetchStatus.GONE),
    ]:
        canonical = index.add(f"https://s.test/{name}", "s", DiscoveryMethod.SITEMAP, day)
        index.record(canonical, status, page_date=day if name == "b" else None)
    index.add("https://t.test/e", "t", DiscoveryMethod.SITEMAP, date(2014, 5, 1))
    index.record("https://t.test/e", FetchStatus.PARSE_ERROR)


def test_reset_sets_chosen_rows_back_to_pending(tmp_path: Path) -> None:
    with UrlIndex(tmp_path / "urls.sqlite") as index:
        _failed_rows(index)
        done = index.reset(
            "s",
            [FetchStatus.PARSE_ERROR, FetchStatus.TOO_SHORT],
            since=date(2011, 1, 1),
            until=date(2018, 12, 31),
        )
        assert done == ["https://s.test/a", "https://s.test/b"]
        status = {c: index.row(c).status for c in
                  ["https://s.test/a", "https://s.test/b", "https://s.test/c",
                   "https://s.test/d", "https://t.test/e"]}  # fmt: skip
        assert status == {
            "https://s.test/a": FetchStatus.PENDING,
            "https://s.test/b": FetchStatus.PENDING,
            "https://s.test/c": FetchStatus.PARSE_ERROR,  # outside the dates
            "https://s.test/d": FetchStatus.GONE,  # another status
            "https://t.test/e": FetchStatus.PARSE_ERROR,  # another source
        }
        assert index.should_fetch("https://s.test/a")


def test_reset_never_touches_fetch_outcomes(tmp_path: Path) -> None:
    with UrlIndex(tmp_path / "urls.sqlite") as index:
        _failed_rows(index)
        with pytest.raises(ValueError, match="gone"):
            index.reset("s", [FetchStatus.PARSE_ERROR, FetchStatus.GONE])
        assert index.row("https://s.test/a").status is FetchStatus.PARSE_ERROR


def test_reset_keeps_only_rows_the_filter_allows(tmp_path: Path) -> None:
    with UrlIndex(tmp_path / "urls.sqlite") as index:
        _failed_rows(index)
        done = index.reset("s", [FetchStatus.PARSE_ERROR], keep=lambda r: r.url.endswith("/c"))
        assert done == ["https://s.test/c"]
        assert index.row("https://s.test/a").status is FetchStatus.PARSE_ERROR


def test_reset_rows_are_reparsed_from_the_cache_without_a_request(tmp_path: Path) -> None:
    transport = CountingTransport({"https://s.test/a": Response(200, FREE)})
    index, _ = run(tmp_path, transport, ["https://s.test/a"])
    index.record("https://s.test/a", FetchStatus.PARSE_ERROR)  # as a failed parse would
    index.close()
    index, results = run(tmp_path, transport, ["https://s.test/a"])
    assert results["https://s.test/a"] is None  # permanent: not served again
    assert index.reset("s", [FetchStatus.PARSE_ERROR]) == ["https://s.test/a"]
    index.close()
    index, results = run(tmp_path, transport, ["https://s.test/a"])
    assert results["https://s.test/a"].html == FREE  # from the HTTP cache
    assert index.row("https://s.test/a").status is FetchStatus.OK
    assert transport.article_calls() == Counter({"https://s.test/a": 1})  # one request, ever
    index.close()


def test_cli_index_reset(tmp_path: Path, capsys) -> None:
    db = tmp_path / "urls.sqlite"
    with UrlIndex(db) as index:
        _failed_rows(index)
    cache = tmp_path / "http"
    fetcher = PoliteFetcher("test-agent/0", cache_dir=cache, clock=NoClock())
    fetcher._cache_write("https://s.test/a", FREE)  # only a's page is cached
    argv = ["index", "reset", "--index", str(db), "--cache-dir", str(cache), "--source", "s",
            "--status", "parse_error", "--status", "too_short",
            "--since", "2011-01-01", "--until", "2018-12-31"]  # fmt: skip
    assert main(argv) == 0
    out = capsys.readouterr().out
    assert "reset to pending: 1" in out
    assert "left (page not cached, archived, or an alias): 1" in out
    with UrlIndex(db) as index:
        assert index.row("https://s.test/a").status is FetchStatus.PENDING
        assert index.row("https://s.test/b").status is FetchStatus.TOO_SHORT


def test_reset_of_ok_rows_needs_the_opt_in(tmp_path: Path) -> None:
    with UrlIndex(tmp_path / "urls.sqlite") as index:
        canonical = index.add("https://s.test/ok", "s", DiscoveryMethod.SITEMAP, date(2014, 1, 1))
        index.record(canonical, FetchStatus.OK, doc_id="s__1", text_sha256="ab", genre="opinion")
        with pytest.raises(ValueError, match="ok"):
            index.reset("s", [FetchStatus.OK])
        assert index.row(canonical).status is FetchStatus.OK
        assert index.reset("s", [FetchStatus.OK], include_ok=True) == [canonical]
        row = index.row(canonical)
        assert row.status is FetchStatus.PENDING
        assert (row.doc_id, row.text_sha256) == ("s__1", "ab")  # kept: the pool knows it held it


def test_cli_index_reset_ok_rows(tmp_path: Path, capsys) -> None:
    db, cache = tmp_path / "urls.sqlite", tmp_path / "http"
    with UrlIndex(db) as index:
        for name in ("held", "alias", "target"):
            index.add(f"https://s.test/{name}", "s", DiscoveryMethod.SITEMAP, date(2014, 1, 1))
        index.record("https://s.test/held", FetchStatus.OK, doc_id="s__1", text_sha256="ab")
        index.record("https://s.test/target", FetchStatus.OK)
        index.record("https://s.test/alias", FetchStatus.OK, alias_of="https://s.test/target")
    fetcher = PoliteFetcher("test-agent/0", cache_dir=cache, clock=NoClock())
    for name in ("held", "alias"):
        fetcher._cache_write(f"https://s.test/{name}", FREE)
    base = ["index", "reset", "--index", str(db), "--cache-dir", str(cache), "--source", "s",
            "--status", "ok"]  # fmt: skip
    with pytest.raises(SystemExit):
        main(base)  # ok needs --include-ok
    with UrlIndex(db) as index:
        assert index.row("https://s.test/held").status is FetchStatus.OK
    assert main([*base, "--include-ok"]) == 0
    out = capsys.readouterr().out
    assert "reset to pending: 1" in out  # the alias and the uncached target are left
    assert "left (page not cached, archived, or an alias): 2" in out
    with UrlIndex(db) as index:
        assert index.row("https://s.test/held").status is FetchStatus.PENDING
        assert index.row("https://s.test/alias").status is FetchStatus.OK
