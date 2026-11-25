"""Authenticated Wayback CDX queries: the owner's keys, never shown. Fake keys and transports."""

import logging
import pickle
from datetime import date
from pathlib import Path

import pytest

from semval.sampling.archive import ArchiveAuth
from semval.sampling.discovery.wayback import WaybackDiscovery
from semval.sampling.fetch import PoliteFetcher, Response
from test_archive_discovery import Router, cdx_json, is_wayback_cdx, source
from test_url_index import NoClock

ACCESS, SECRET = "fake-access-key", "fake-secret-value-123"
ENV = {"IA_S3_ACCESS": ACCESS, "IA_S3_SECRET": SECRET}
CDX = "https://web.archive.org/cdx/search/cdx?url=a.test/opinion/*&output=json"
SINCE, UNTIL = date(2023, 1, 1), date(2023, 12, 31)
NEEDS_AUTH = Response(403, "This type of CDX query requires authorization")


class Recorder(Router):
    """A Router that also keeps the headers of each request."""

    def __init__(self, handler) -> None:
        super().__init__(handler)
        self.headers: list[tuple[str, dict[str, str]]] = []

    def __call__(self, url: str, headers: dict[str, str]) -> Response:
        self.headers.append((url, dict(headers)))
        return super().__call__(url, headers)


def fetcher(tmp_path: Path, transport, auth: ArchiveAuth | None) -> PoliteFetcher:
    return PoliteFetcher("test-agent/0", cache_dir=tmp_path / "http", transport=transport,
                         clock=NoClock(), auth=auth)  # fmt: skip


def test_keys_come_from_the_environment_only_when_both_are_set() -> None:
    assert ArchiveAuth.from_env({}) is None
    assert ArchiveAuth.from_env({"IA_S3_ACCESS": ACCESS}) is None
    assert ArchiveAuth.from_env({"IA_S3_ACCESS": ACCESS, "IA_S3_SECRET": " "}) is None
    auth = ArchiveAuth.from_env(ENV)
    assert auth is not None
    assert ArchiveAuth.from_env() is None  # conftest hides any real keys from every test


def test_keys_are_never_shown() -> None:
    auth = ArchiveAuth(ACCESS, SECRET)
    for shown in (repr(auth), str(auth), f"{auth}", repr([auth])):
        assert SECRET not in shown and ACCESS not in shown
    with pytest.raises(TypeError):
        pickle.dumps(auth)
    with pytest.raises(AttributeError):
        auth.__dict__  # noqa: B018 - slots only: no attribute dump


def test_header_only_on_wayback_cdx_queries() -> None:
    auth = ArchiveAuth(ACCESS, SECRET)
    assert auth.headers_for(CDX) == {"Authorization": f"LOW {ACCESS}:{SECRET}"}
    for url in (
        "https://web.archive.org/web/20090101000000id_/http://a.test/opinion/x",  # a snapshot
        "https://web.archive.org/robots.txt",
        "http://web.archive.org/cdx/search/cdx?url=a.test/*",  # never over plain http
        "https://index.commoncrawl.org/cdx/search/cdx?url=a.test/*",
        "https://a.test/cdx/search/cdx",
    ):
        assert auth.headers_for(url) == {}, url


def test_authenticated_query_leaks_the_secret_nowhere(tmp_path: Path, caplog) -> None:
    def handler(url: str) -> Response:
        assert is_wayback_cdx(url), url
        return Response(200, cdx_json([("https://a.test/opinion/p", "20230301000000")]))

    transport = Recorder(handler)
    f = fetcher(tmp_path, transport, ArchiveAuth.from_env(ENV))
    caplog.set_level(logging.DEBUG)
    src = source(crawl={"archive_prefixes": ["/opinion/"]})
    wayback = WaybackDiscovery()
    found = list(wayback.discover(src, src.crawl, f, SINCE, UNTIL))
    assert [d.url for d in found] == ["https://a.test/opinion/p"]
    assert wayback.status == "ok"

    sent = {url: headers.get("Authorization") for url, headers in transport.headers}
    cdx = [u for u in sent if is_wayback_cdx(u)]
    assert cdx and all(sent[u] == f"LOW {ACCESS}:{SECRET}" for u in cdx)
    assert sent["https://web.archive.org/robots.txt"] is None
    # the secret is in no log line, cached file (pages, metadata, negatives), URL or repr
    assert SECRET not in caplog.text and ACCESS not in caplog.text
    files = [p for p in (tmp_path / "http").rglob("*") if p.is_file()]
    assert files
    for path in files:
        assert SECRET not in path.read_text(encoding="utf-8")
        assert SECRET not in path.name
    assert all(SECRET not in u for u in sent)
    assert SECRET not in repr(f.auth) and SECRET not in repr(vars(f))
    assert SECRET not in repr(found)


def test_a_refused_anonymous_query_is_asked_again_with_keys(tmp_path: Path) -> None:
    answers: list[Response] = [NEEDS_AUTH]

    def handler(url: str) -> Response:
        return answers[-1]

    src = source(crawl={"archive_prefixes": ["/opinion/"]})
    anonymous = Recorder(handler)
    wayback = WaybackDiscovery()
    assert list(wayback.discover(src, src.crawl, fetcher(tmp_path, anonymous, None), SINCE, UNTIL)) == []  # fmt: skip
    assert wayback.status == "error" and wayback.detail == "HTTP 403 on 1 queries"
    assert all("Authorization" not in h for _, h in anonymous.headers)
    assert not list((tmp_path / "http").rglob("*.neg"))  # a 403 is never cached

    answers.append(Response(200, cdx_json([("https://a.test/opinion/p", "20230301000000")])))
    keyed = Recorder(handler)
    wayback = WaybackDiscovery()
    f = fetcher(tmp_path, keyed, ArchiveAuth.from_env(ENV))
    found = list(wayback.discover(src, src.crawl, f, SINCE, UNTIL))
    assert [d.url for d in found] == ["https://a.test/opinion/p"]
    assert wayback.status == "ok"
    assert [u for u in keyed.pages() if is_wayback_cdx(u)]  # asked again, not read from a cache


def test_cli_says_only_whether_keys_were_found(monkeypatch, caplog) -> None:
    from semval.cli import _archive_auth

    caplog.set_level(logging.INFO)
    assert _archive_auth() is None
    assert "anonymous" in caplog.text
    monkeypatch.setenv("IA_S3_ACCESS", ACCESS)
    monkeypatch.setenv("IA_S3_SECRET", SECRET)
    auth = _archive_auth()
    assert isinstance(auth, ArchiveAuth)
    assert "authenticated" in caplog.text
    assert SECRET not in caplog.text and ACCESS not in caplog.text


def test_malformed_keys_are_refused_without_echoing_them() -> None:
    for access, secret in ((ACCESS, "abc\r\nX-Evil: 1"), ("acc ess", SECRET), (ACCESS, "a\tb"),
                           (ACCESS, "sécret")):  # fmt: skip
        with pytest.raises(ValueError) as err:
            ArchiveAuth(access, secret)
        assert secret not in str(err.value) and access not in str(err.value)
    with pytest.raises(ValueError):
        ArchiveAuth.from_env({"IA_S3_ACCESS": ACCESS, "IA_S3_SECRET": "x\ny"})
