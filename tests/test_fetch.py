"""PoliteFetcher against a fake transport and a fake clock (no network)."""

from pathlib import Path

import pytest

from semval.sampling.fetch import (
    MIN_DELAY_FLOOR_S,
    FetchOutcome,
    PoliteFetcher,
    RequestBudgetExceeded,
    Response,
    is_not_free,
    paywall_marked,
)
from semval.sampling.jsonld import json_ld_blocks

UA = "semval-research/0.1 (+https://example.org/semval)"
FREE_PAGE = (
    '<html><head><script type="application/ld+json">'
    '{"@type": "NewsArticle", "isAccessibleForFree": true}</script></head>'
    "<body><p>Open text.</p></body></html>"
)
PAID_PAGE = (
    '<html><head><script type="application/ld+json">'
    '{"@graph": [{"@type": "WebPage"}, {"@type": "NewsArticle", "isAccessibleForFree": false}]}'
    "</script></head><body><p>Full text that is still behind a paywall.</p></body></html>"
)
CONTROL_CHAR_PAGE = (
    '<script type="application/ld+json">{"headline": "a\tb", "isAccessibleForFree": false}</script>'
)
CHALLENGE_PAGE = "<html><title>Just a moment...</title><div id='cf-chl-widget'></div></html>"


class FakeClock:
    def __init__(self) -> None:
        self.t = 1000.0
        self.sleeps: list[float] = []

    def now(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.t += seconds


class FakeTransport:
    def __init__(self, pages: dict[str, Response], clock: FakeClock | None = None) -> None:
        self.pages = pages
        self.calls: list[str] = []
        self.request_times: list[float] = []
        self.clock = clock
        self.headers: list[dict[str, str]] = []

    def __call__(self, url: str, headers: dict[str, str]) -> Response:
        self.calls.append(url)
        self.headers.append(headers)
        if self.clock:
            self.request_times.append(self.clock.now())
        return self.pages.get(url, Response(404, ""))


def robots(body: str) -> Response:
    return Response(200, body)


def make(pages: dict[str, Response], tmp_path: Path, **kw) -> tuple[PoliteFetcher, FakeTransport]:
    clock = kw.pop("clock", FakeClock())
    transport = FakeTransport(pages, clock)
    fetcher = PoliteFetcher(UA, cache_dir=tmp_path / "http", transport=transport, clock=clock, **kw)
    return fetcher, transport


def test_ok_sends_honest_user_agent(tmp_path: Path) -> None:
    fetcher, transport = make(
        {
            "https://a.test/robots.txt": robots("User-agent: *\nDisallow:\n"),
            "https://a.test/x": Response(200, FREE_PAGE),
        },
        tmp_path,
    )
    result = fetcher.get("https://a.test/x")
    assert result.outcome is FetchOutcome.OK
    assert result.status == 200
    assert result.html == FREE_PAGE
    assert all(h["User-Agent"] == UA for h in transport.headers)


def test_skips_not_free_and_disallowed(tmp_path: Path) -> None:
    fetcher, transport = make(
        {
            "https://a.test/robots.txt": robots(
                "User-agent: semval-research\nDisallow: /private/\n\nUser-agent: *\nDisallow:\n"
            ),
            "https://a.test/paid": Response(200, PAID_PAGE),
            "https://a.test/private/x": Response(200, FREE_PAGE),
        },
        tmp_path,
    )
    paid = fetcher.get("https://a.test/paid")
    assert paid.outcome is FetchOutcome.NOT_FREE
    assert paid.html is None
    blocked = fetcher.get("https://a.test/private/x")
    assert blocked.outcome is FetchOutcome.ROBOTS_DISALLOWED
    assert blocked.html is None
    assert "https://a.test/private/x" not in transport.calls


def test_disallow_all_for_our_agent(tmp_path: Path) -> None:
    fetcher, transport = make(
        {
            "https://a.test/robots.txt": robots("User-agent: semval-research\nDisallow: /\n"),
            "https://a.test/x": Response(200, FREE_PAGE),
        },
        tmp_path,
    )
    assert fetcher.get("https://a.test/x").outcome is FetchOutcome.ROBOTS_DISALLOWED
    assert transport.calls == ["https://a.test/robots.txt"]


def test_respects_crawl_delay(tmp_path: Path) -> None:
    clock = FakeClock()
    fetcher, transport = make(
        {
            "https://a.test/robots.txt": robots("User-agent: *\nCrawl-delay: 12\nDisallow:\n"),
            "https://a.test/1": Response(200, FREE_PAGE),
            "https://a.test/2": Response(200, FREE_PAGE),
            "https://b.test/robots.txt": Response(404, ""),
            "https://b.test/1": Response(200, FREE_PAGE),
            "https://b.test/2": Response(200, FREE_PAGE),
        },
        tmp_path,
        clock=clock,
    )
    for url in ["https://a.test/1", "https://a.test/2", "https://b.test/1", "https://b.test/2"]:
        assert fetcher.get(url).outcome is FetchOutcome.OK
    times = dict(zip(transport.calls, transport.request_times, strict=True))
    # Crawl-delay 12 on a.test; the default minimum 5 s on b.test (robots.txt 404 = allow all).
    assert times["https://a.test/1"] - times["https://a.test/robots.txt"] >= 12
    assert times["https://a.test/2"] - times["https://a.test/1"] >= 12
    assert times["https://b.test/1"] - times["https://b.test/robots.txt"] >= 5
    assert times["https://b.test/2"] - times["https://b.test/1"] >= 5
    assert times["https://b.test/2"] - times["https://b.test/1"] < 12


def test_min_delay_floor_beats_smaller_crawl_delay(tmp_path: Path) -> None:
    clock = FakeClock()
    fetcher, transport = make(
        {
            "https://a.test/robots.txt": robots("User-agent: *\nCrawl-delay: 1\n"),
            "https://a.test/1": Response(200, FREE_PAGE),
        },
        tmp_path,
        clock=clock,
    )
    fetcher.get("https://a.test/1")
    assert transport.request_times[1] - transport.request_times[0] >= 5


def test_challenge_not_retried(tmp_path: Path) -> None:
    fetcher, transport = make(
        {
            "https://a.test/robots.txt": robots("User-agent: *\nDisallow:\n"),
            "https://a.test/x": Response(403, CHALLENGE_PAGE),
            "https://a.test/y": Response(200, FREE_PAGE),
        },
        tmp_path,
    )
    first = fetcher.get("https://a.test/x")
    assert first.outcome is FetchOutcome.CHALLENGE
    assert first.status == 403
    assert first.html is None
    # Neither the same URL nor another URL on the challenged host is requested again.
    assert fetcher.get("https://a.test/x").outcome is FetchOutcome.CHALLENGE
    assert fetcher.get("https://a.test/y").outcome is FetchOutcome.CHALLENGE
    assert transport.calls == ["https://a.test/robots.txt", "https://a.test/x"]


def test_plain_http_error_is_not_challenge(tmp_path: Path) -> None:
    fetcher, _ = make(
        {
            "https://a.test/robots.txt": robots("User-agent: *\nDisallow:\n"),
            "https://a.test/gone": Response(410, "<html>Gone</html>"),
        },
        tmp_path,
    )
    result = fetcher.get("https://a.test/gone")
    assert result.outcome is FetchOutcome.HTTP_ERROR
    assert result.status == 410


def test_cache_hit_no_second_request(tmp_path: Path) -> None:
    pages = {
        "https://a.test/robots.txt": robots("User-agent: *\nDisallow:\n"),
        "https://a.test/x": Response(200, FREE_PAGE),
    }
    fetcher, transport = make(pages, tmp_path)
    assert fetcher.get("https://a.test/x").outcome is FetchOutcome.OK
    assert fetcher.get("https://a.test/x").html == FREE_PAGE
    assert transport.calls.count("https://a.test/x") == 1
    # A new fetcher on the same cache directory makes no request at all.
    again, transport2 = make(pages, tmp_path)
    assert again.get("https://a.test/x").html == FREE_PAGE
    assert transport2.calls == []
    assert again.requests == 0


def test_request_budget(tmp_path: Path) -> None:
    fetcher, transport = make(
        {
            "https://a.test/robots.txt": robots("User-agent: *\nDisallow:\n"),
            "https://a.test/1": Response(200, FREE_PAGE),
            "https://a.test/2": Response(200, FREE_PAGE),
        },
        tmp_path,
        max_requests=2,
    )
    fetcher.get("https://a.test/1")
    with pytest.raises(RequestBudgetExceeded):
        fetcher.get("https://a.test/2")
    assert len(transport.calls) == 2


@pytest.mark.parametrize(
    ("page", "expected"),
    [
        (FREE_PAGE, False),
        (PAID_PAGE, True),
        ('<script type="application/ld+json">[{"isAccessibleForFree": "False"}]</script>', True),
        ('<script type="application/ld+json">{not json</script>', False),
        # A raw tab inside a string: invalid for strict json.loads.
        (CONTROL_CHAR_PAGE, True),
        # Unquoted and single-quoted type attributes.
        ('<script type=application/ld+json>{"isAccessibleForFree": false}</script>', True),
        ("<script type='application/ld+json'>{\"isAccessibleForFree\": false}</script>", True),
        # Broken JSON: the regex backstop still catches the flag.
        ('<script type="application/ld+json">{"isAccessibleForFree": false, oops</script>', True),
        ('<script type="application/ld+json">{"isAccessibleForFree":"False",}</script>', True),
        ("<p>No JSON-LD at all.</p>", False),
    ],
)
def test_is_not_free(page: str, expected: bool) -> None:
    assert is_not_free(page) is expected


@pytest.mark.parametrize(
    ("page", "expected"),
    [
        (
            '<p>Free part.</p><div id="steady_paywall" style="display: none;"></div><p>More.</p>',
            True,
        ),
        ("<p>Free part.</p><DIV class='x' ID='steady_paywall'></DIV>", True),
        ("<p>Free part.</p>___STEADY_PAYWALL___<p>More.</p>", True),
        # The id named in a script, a lookalike id or the plugin's other elements: not a cut.
        ("<script>if (document.getElementById('steady_paywall')) {}</script><p>Text.</p>", False),
        (
            '<div id="steady_paywall_overlay"></div><div id="steady-paywall-overlay-container">',
            False,
        ),
        ('<div class="steady-paywall-container"><p>Text.</p></div>', False),
        # Another attribute ending in id, a longer id, the placeholder inside a script or style.
        ('<div data-id="steady_paywall"></div><p>Text.</p>', False),
        ('<div id="steady_paywall-x"></div><div id="steady_paywall-overlay"></div>', False),
        ('<script>var cut = "___STEADY_PAYWALL___";</script><p>Text.</p>', False),
        ("<style>/* ___STEADY_PAYWALL___ */</style><p>Text.</p>", False),
        ("<script>x.id = 'steady_paywall';</script><p>Text.</p>", False),
        # Unquoted id; a marker after a script that names it.
        ("<p>Free.</p><div id=steady_paywall></div>", True),
        (
            "<script>getElementById('steady_paywall')</script><div id=\"steady_paywall\"></div>",
            True,
        ),
        (FREE_PAGE, False),
    ],
)
def test_paywall_marked(page: str, expected: bool) -> None:
    assert paywall_marked(page) is expected


def test_page_with_a_paywall_marker_is_not_free(tmp_path: Path) -> None:
    marked = '<p>Free part.</p><div id="steady_paywall"></div><p>Members\' part.</p>'
    fetcher, _ = make(
        {
            "https://a.test/robots.txt": robots("User-agent: *\nDisallow:\n"),
            "https://a.test/marked": Response(200, marked),
        },
        tmp_path,
    )
    result = fetcher.get("https://a.test/marked")
    assert result.outcome is FetchOutcome.NOT_FREE
    assert result.html is None


@pytest.mark.parametrize("status", [401, 403, 429, 500, 503, 0])
def test_unusable_robots_txt_means_disallow_all(tmp_path: Path, status: int) -> None:
    fetcher, transport = make(
        {
            "https://a.test/robots.txt": Response(status, "slow down"),
            "https://a.test/x": Response(200, FREE_PAGE),
        },
        tmp_path,
    )
    assert fetcher.get("https://a.test/x").outcome is FetchOutcome.ROBOTS_DISALLOWED
    assert transport.calls == ["https://a.test/robots.txt"]


def test_missing_robots_txt_allows_all(tmp_path: Path) -> None:
    fetcher, _ = make({"https://a.test/x": Response(200, FREE_PAGE)}, tmp_path)
    assert fetcher.get("https://a.test/x").outcome is FetchOutcome.OK


def test_redirect_target_obeys_its_own_robots_and_delay(tmp_path: Path) -> None:
    clock = FakeClock()
    fetcher, transport = make(
        {
            "https://a.test/robots.txt": robots("User-agent: *\nDisallow:\n"),
            "https://a.test/moved": Response(301, "", "https://b.test/private/page"),
            "https://a.test/local": Response(302, "", "/new-home"),
            "https://a.test/new-home": Response(200, FREE_PAGE),
            "https://b.test/robots.txt": robots("User-agent: *\nDisallow: /private/\n"),
            "https://b.test/private/page": Response(200, FREE_PAGE),
        },
        tmp_path,
        clock=clock,
    )
    assert fetcher.get("https://a.test/moved").outcome is FetchOutcome.ROBOTS_DISALLOWED
    assert "https://b.test/private/page" not in transport.calls
    assert "https://b.test/robots.txt" in transport.calls

    result = fetcher.get("https://a.test/local")
    assert result.outcome is FetchOutcome.OK
    assert result.html == FREE_PAGE
    times = dict(zip(transport.calls, transport.request_times, strict=True))
    assert times["https://a.test/new-home"] - times["https://a.test/local"] >= 5
    # Cached under the URL asked for.
    assert fetcher.get("https://a.test/local").html == FREE_PAGE
    assert transport.calls.count("https://a.test/new-home") == 1


def test_redirects_are_capped(tmp_path: Path) -> None:
    pages = {"https://a.test/robots.txt": robots("User-agent: *\nDisallow:\n")}
    for i in range(10):
        pages[f"https://a.test/{i}"] = Response(302, "", f"/{i + 1}")
    fetcher, transport = make(pages, tmp_path)
    result = fetcher.get("https://a.test/0")
    assert result.outcome is FetchOutcome.HTTP_ERROR
    assert result.status == 302
    assert transport.calls[1:] == [f"https://a.test/{i}" for i in range(6)]  # 1 + 5 redirects


def test_robots_txt_redirect_is_followed(tmp_path: Path) -> None:
    fetcher, transport = make(
        {
            "https://a.test/robots.txt": Response(301, "", "https://www.a.test/robots.txt"),
            "https://www.a.test/robots.txt": robots("User-agent: *\nDisallow: /\n"),
            "https://a.test/x": Response(200, FREE_PAGE),
        },
        tmp_path,
    )
    assert fetcher.get("https://a.test/x").outcome is FetchOutcome.ROBOTS_DISALLOWED
    assert "https://a.test/x" not in transport.calls


def test_min_delay_floor_holds(tmp_path: Path) -> None:
    clock = FakeClock()
    fetcher, transport = make(
        {
            "https://a.test/robots.txt": robots("User-agent: *\nDisallow:\n"),
            "https://a.test/1": Response(200, FREE_PAGE),
            "https://a.test/2": Response(200, FREE_PAGE),
        },
        tmp_path,
        clock=clock,
        min_delay_s=0.1,
    )
    assert fetcher.min_delay_s == MIN_DELAY_FLOOR_S
    fetcher.get("https://a.test/1")
    fetcher.get("https://a.test/2")
    gaps = [b - a for a, b in zip(transport.request_times, transport.request_times[1:])]
    assert min(gaps) >= MIN_DELAY_FLOOR_S
    below = PoliteFetcher(UA, min_delay_s=0.1, _allow_below_floor_for_tests=True)
    assert below.min_delay_s == 0.1


def test_json_ld_tolerates_raw_control_characters() -> None:
    assert "\t" in CONTROL_CHAR_PAGE  # a real tab character, not an escape
    assert json_ld_blocks(CONTROL_CHAR_PAGE) == [{"headline": "a\tb", "isAccessibleForFree": False}]


OPEN_ROBOTS_TXT = "User-agent: *" + chr(10) + "Disallow:" + chr(10)


def test_host_gate_serialises_fetchers_on_one_host(tmp_path: Path) -> None:
    import threading
    import time

    from semval.sampling.fetch import HostGate

    active = {"now": 0, "max": 0}
    guard = threading.Lock()

    def transport(url: str, headers: dict[str, str]) -> Response:
        with guard:
            active["now"] += 1
            active["max"] = max(active["max"], active["now"])
        time.sleep(0.005)
        with guard:
            active["now"] -= 1
        return Response(200, OPEN_ROBOTS_TXT if url.endswith("robots.txt") else "ok")

    gate = HostGate()
    fetchers = [
        PoliteFetcher(UA, cache_dir=tmp_path / f"h{i}", transport=transport, clock=FakeClock(),
                      host_gate=gate, _allow_below_floor_for_tests=True, min_delay_s=0)
        for i in range(2)
    ]  # fmt: skip

    def work(f: PoliteFetcher, k: int) -> None:
        for i in range(10):
            f.get(f"https://a.test/{k}/{i}")

    threads = [threading.Thread(target=work, args=(f, k)) for k, f in enumerate(fetchers)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert active["max"] == 1


def test_host_gate_shares_the_delay(tmp_path: Path) -> None:
    from semval.sampling.fetch import HostGate

    clock = FakeClock()
    transport = FakeTransport({"https://a.test/robots.txt": robots(OPEN_ROBOTS_TXT)},
                              clock)  # fmt: skip
    gate = HostGate()
    a = PoliteFetcher(
        UA, cache_dir=tmp_path / "a", transport=transport, clock=clock, host_gate=gate
    )
    b = PoliteFetcher(
        UA, cache_dir=tmp_path / "b", transport=transport, clock=clock, host_gate=gate
    )
    a.get("https://a.test/x")
    b.get("https://a.test/y")
    times = dict(zip(transport.calls, transport.request_times, strict=True))
    assert times["https://a.test/y"] - times["https://a.test/x"] >= 5.0


def test_host_gate_shares_a_raised_delay(tmp_path: Path) -> None:
    from semval.sampling.fetch import HostGate

    clock = FakeClock()
    transport = FakeTransport({"https://a.test/robots.txt": robots(OPEN_ROBOTS_TXT)}, clock)
    gate = HostGate()
    a = PoliteFetcher(
        UA, cache_dir=tmp_path / "a", transport=transport, clock=clock, host_gate=gate
    )
    b = PoliteFetcher(
        UA, cache_dir=tmp_path / "b", transport=transport, clock=clock, host_gate=gate
    )
    a.raise_host_delay("https://a.test/", 30.0)
    b.get("https://a.test/x")
    b.get("https://a.test/y")
    times = dict(zip(transport.calls, transport.request_times, strict=True))
    assert times["https://a.test/x"] - times["https://a.test/robots.txt"] >= 30.0
    assert times["https://a.test/y"] - times["https://a.test/x"] >= 30.0


def test_host_gate_shares_a_challenge(tmp_path: Path) -> None:
    from semval.sampling.fetch import BlockReason, HostGate

    pages = {
        "https://a.test/robots.txt": robots(OPEN_ROBOTS_TXT),
        "https://a.test/x": Response(403, CHALLENGE_PAGE),
        "https://a.test/y": Response(200, FREE_PAGE),
    }
    transport = FakeTransport(pages)
    gate = HostGate()
    a, b = (PoliteFetcher(UA, cache_dir=tmp_path / n, transport=transport, clock=FakeClock(),
                          host_gate=gate) for n in "ab")  # fmt: skip
    assert a.get("https://a.test/x").outcome is FetchOutcome.CHALLENGE
    result = b.get("https://a.test/y")  # another worker: the host is not asked again
    assert (result.outcome, result.reason) == (FetchOutcome.CHALLENGE, BlockReason.HOST_CHALLENGED)
    assert transport.calls == ["https://a.test/robots.txt", "https://a.test/x"]


# -- cache files: atomic writes, unreadable files ---------------------------------------------


def _fail_replace(monkeypatch) -> None:
    """A hard stop between writing a cache file's content and putting it in place."""

    def broken(src, dst) -> None:
        raise OSError("killed mid-write")

    monkeypatch.setattr("semval.sampling.fetch.os.replace", broken)


def test_an_interrupted_cache_write_leaves_no_page(tmp_path: Path, monkeypatch) -> None:
    fetcher, _ = make({}, tmp_path)
    _fail_replace(monkeypatch)
    with pytest.raises(OSError):
        fetcher._cache_write("https://a.test/x", FREE_PAGE)
    assert fetcher.cached("https://a.test/x") is None  # never a truncated page
    assert list((tmp_path / "http").iterdir()) == []  # and no temp file left behind


def test_an_interrupted_negative_write_leaves_no_entry(tmp_path: Path, monkeypatch) -> None:
    fetcher, _ = make({}, tmp_path)
    _fail_replace(monkeypatch)
    with pytest.raises(OSError):
        fetcher.cache_negative("https://a.test/q", 404)
    assert fetcher.cached_negative("https://a.test/q") is None
    assert list((tmp_path / "http").iterdir()) == []


def test_cache_files_are_written_whole(tmp_path: Path) -> None:
    fetcher, _ = make({}, tmp_path)
    fetcher._cache_write("https://a.test/x", FREE_PAGE)
    fetcher.cache_negative("https://a.test/q", 410)
    assert fetcher.cached("https://a.test/x").html == FREE_PAGE
    assert fetcher.cached_negative("https://a.test/q") == 410
    names = sorted(p.suffix for p in (tmp_path / "http").iterdir())
    assert names == [".html", ".json", ".neg"]


@pytest.mark.parametrize("content", [b'{"url": "https://a.test/q", "sta', b"\xff\xfe", b"{}"])
def test_an_unreadable_negative_entry_is_a_miss(tmp_path: Path, content: bytes, caplog) -> None:
    fetcher, _ = make({}, tmp_path)
    fetcher.cache_negative("https://a.test/q", 404)
    neg = fetcher._cache_path("https://a.test/q").with_suffix(".neg")
    neg.write_bytes(content)  # a file cut short by a hard kill (before atomic writes)
    assert fetcher.cached_negative("https://a.test/q") is None
    assert "unreadable" in caplog.text


def test_an_unreadable_cached_page_is_a_miss(tmp_path: Path, caplog) -> None:
    fetcher, _ = make({}, tmp_path)
    fetcher._cache_write("https://a.test/x", "Καλημέρα " * 50)
    page = fetcher._cache_path("https://a.test/x")
    page.write_bytes(page.read_bytes()[:-2])  # cut inside a two-byte character
    assert fetcher.cached("https://a.test/x") is None
    assert "unreadable" in caplog.text
