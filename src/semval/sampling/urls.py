"""Canonical URLs: one string per article, whatever variant a listing, sitemap or archive gives.

Source-agnostic. The canonical form is a key for the URL index, not necessarily a URL the site
serves (``www.`` is dropped and the scheme is always https), so pages are fetched by the URL as
found and recorded under its canonical form.
"""

from urllib.parse import urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup, SoupStrainer

__all__ = ["canonical_url", "declared_canonical"]

_HOST_PREFIXES = ("www.", "m.", "amp.")
_DEFAULT_PORTS = {"80", "443"}
_TRACKING = frozenset({"fbclid", "gclid", "mc_cid", "mc_eid", "ref"})


def _host(netloc: str) -> str:
    host = netloc.rsplit("@", 1)[-1].lower()
    name, sep, port = host.rpartition(":")
    if sep and port.isdigit() and "]" not in port:
        host = name if port in _DEFAULT_PORTS else host
    changed = True
    while changed:
        changed = False
        for prefix in _HOST_PREFIXES:
            rest = host.removeprefix(prefix)
            if rest != host and "." in rest:  # never strip down to a bare top-level domain
                host, changed = rest, True
    return host


def _path(path: str) -> str:
    for suffix in ("/amp/", "/amp"):
        if path.endswith(suffix):
            path = path[: -len(suffix)]
            break
    path = path.rstrip("/")
    return path or "/"


def _dropped(pair: str) -> bool:
    key, _, value = pair.partition("=")
    key = key.lower()
    return key.startswith("utm_") or key in _TRACKING or (key == "output" and value == "amp")


def _query(query: str) -> str:
    # The pairs are kept as written (no re-encoding), filtered and sorted.
    return "&".join(sorted(p for p in query.split("&") if p and not _dropped(p)))


def canonical_url(url: str) -> str:
    """The canonical form of ``url``.

    https; lowercase host without ``www.``/``m.``/``amp.`` prefixes or a default port; no
    ``/amp`` path suffix or ``output=amp``; no tracking parameters (``utm_*``, ``fbclid``,
    ``gclid``, ``mc_cid``, ``mc_eid``, ``ref``) or fragment; no trailing slash except on the
    root; the remaining query parameters sorted. The path's case is kept.
    """
    parts = urlsplit(url.strip())
    return urlunsplit(("https", _host(parts.netloc), _path(parts.path), _query(parts.query), ""))


def declared_canonical(html: str, base_url: str) -> str | None:
    """The absolute ``<link rel="canonical">`` URL a page declares, or None."""
    links = BeautifulSoup(html, "html.parser", parse_only=SoupStrainer("link"))
    link = links.find("link", rel="canonical", href=True)
    if link is None:
        return None
    href = str(link["href"]).strip()
    return urljoin(base_url, href) if href else None
