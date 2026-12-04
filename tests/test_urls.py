"""canonical_url: one string per article, whatever variant a listing or archive gives."""

from semval.sampling.urls import canonical_url, declared_canonical

CANONICAL = "https://guardian.test/commentisfree/2025/aug/08/x"


def test_canonical_variants_collapse() -> None:
    variants = [
        "http://www.guardian.test/commentisfree/2025/aug/08/x",
        "https://WWW.Guardian.TEST/commentisfree/2025/aug/08/x/",
        "https://m.guardian.test/commentisfree/2025/aug/08/x",
        "https://amp.guardian.test/commentisfree/2025/aug/08/x",
        "https://guardian.test/commentisfree/2025/aug/08/x/amp",
        "https://guardian.test/commentisfree/2025/aug/08/x/amp/",
        "https://guardian.test/commentisfree/2025/aug/08/x?output=amp",
        (
            "https://guardian.test/commentisfree/2025/aug/08/x?utm_source=tw&utm_medium=social"
            "&fbclid=abc&gclid=1&mc_cid=2&mc_eid=3&ref=home#comments"
        ),
    ]
    assert {canonical_url(v) for v in variants} == {CANONICAL}
    assert canonical_url(CANONICAL) == CANONICAL


def test_query_params_kept_and_sorted() -> None:
    url = "https://a.test/story?page=2&id=5&utm_campaign=x&q=%CE%B1+b"
    assert canonical_url(url) == "https://a.test/story?id=5&page=2&q=%CE%B1+b"
    assert canonical_url("https://a.test/story?b=&a=1") == "https://a.test/story?a=1&b="


def test_root_keeps_its_slash_and_path_case_is_kept() -> None:
    assert canonical_url("http://www.a.test") == "https://a.test/"
    assert canonical_url("https://a.test/") == "https://a.test/"
    assert canonical_url("https://a.test/Opinion/X") == "https://a.test/Opinion/X"
    assert canonical_url("https://a.test:443/x") == "https://a.test/x"
    # A host that is only the prefix plus a top-level domain is not stripped.
    assert canonical_url("https://m.test/x") == "https://m.test/x"


def test_declared_canonical() -> None:
    html = '<html><head><link rel="canonical" href="/2025/story/"></head></html>'
    assert declared_canonical(html, "https://www.a.test/s?id=5") == "https://www.a.test/2025/story/"
    assert declared_canonical("<html></html>", "https://a.test/x") is None
