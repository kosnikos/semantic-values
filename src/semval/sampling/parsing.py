"""Shared, source-agnostic helpers for reading article pages."""

import re
import unicodedata
from datetime import date, datetime

from bs4 import BeautifulSoup, NavigableString, Tag

from semval.sampling.article import ParseError

_SPACE = re.compile(r"\s+")


def soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "html.parser")


def clean(text: str) -> str:
    return _SPACE.sub(" ", text).strip()


def own_text(el: Tag) -> str:
    """Text of ``el`` without text inside nested elements of the same tag, scripts or styles.

    html.parser does not close an unclosed ``<p>`` at the next ``<p>``, so paragraphs can
    nest; taking each paragraph's own text avoids repeating text.
    """
    parts = []
    for node in el.find_all(string=True):
        if type(node) is not NavigableString:  # comments, script and style contents
            continue
        if node.find_parent(el.name) is el and not node.find_parent(["script", "style"]):
            parts.append(str(node))
    return clean("".join(parts))


def paragraphs(container: Tag | None, selector: str = "p", drop: str | None = None) -> str:
    """Text of the ``selector`` elements in ``container``, one paragraph per blank line.

    ``drop`` is a CSS selector for elements (ads, share boxes) removed first.
    """
    if container is None:
        raise ParseError("article body not found")
    if drop:
        for el in container.select(drop):
            el.decompose()
    parts = [own_text(el) for el in container.select(selector)]
    text = "\n\n".join(p for p in parts if p)
    if not text:
        raise ParseError("article body is empty")
    return text


def has_bare_divs(container: Tag | None) -> bool:
    """Does ``container`` hold a child ``<div>`` with no attributes and some text? Such divs
    are paragraphs on some older pages, which have few or no ``<p>`` tags."""
    if container is None:
        return False
    return any(
        not div.attrs and div.get_text(strip=True)
        for div in container.find_all("div", recursive=False)
    )


_BLOCKS = ("p", "div")


def block_paragraphs(container: Tag | None, drop: str | None = None) -> str:
    """Text of ``container`` with one paragraph per block (``<p>`` or ``<div>``), for pages
    whose paragraphs are ``<div>`` elements, alone or mixed with ``<p>``.

    Each text node belongs to its nearest block inside ``container``; text outside any block
    (a loose link or label) is left out. ``<br>`` is a space. ``drop`` as for ``paragraphs``.
    """
    if container is None:
        raise ParseError("article body not found")
    if drop:
        for el in container.select(drop):
            el.decompose()
    for el in container.find_all(["script", "style"]):
        el.decompose()
    for br in container.find_all("br"):
        br.replace_with(" ")
    blocks: dict[int, list[str]] = {}  # by id of the block, in document order
    for node in container.find_all(string=True):
        if type(node) is not NavigableString:  # comments
            continue
        block = node.find_parent(_BLOCKS)
        if block is None or block is container:
            continue
        if not any(parent is container for parent in block.parents):
            continue
        blocks.setdefault(id(block), []).append(str(node))
    text = "\n\n".join(p for parts in blocks.values() if (p := clean("".join(parts))))
    if not text:
        raise ParseError("article body is empty")
    return text


def div_or_p_paragraphs(
    container: Tag | None, drop: str | None = None, block_drop: str | None = None
) -> str:
    """``block_paragraphs`` if ``container`` has paragraphs in bare ``<div>``s, else
    ``paragraphs`` (one per ``<p>``). ``block_drop``: the ``drop`` of the first, if another."""
    if has_bare_divs(container):
        return block_paragraphs(container, drop=block_drop or drop)
    return paragraphs(container, drop=drop)


def meta(page: BeautifulSoup, prop: str) -> str | None:
    """Content of ``<meta property=prop>`` or ``<meta name=prop>``."""
    tag = page.find("meta", attrs={"property": prop}) or page.find("meta", attrs={"name": prop})
    content = tag.get("content") if isinstance(tag, Tag) else None
    return clean(str(content)) if content else None


def iso_date(value: object) -> date | None:
    """The date part of an ISO 8601 date or timestamp, or None."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return datetime.fromisoformat(value.strip()).date()
    except ValueError:
        try:
            return date.fromisoformat(value.strip()[:10])
        except ValueError:
            return None


def dmy_date(text: str | None) -> date | None:
    """The first ``dd.mm.yyyy`` or ``dd/mm/yyyy`` date in ``text``, or None."""
    m = re.search(r"(\d{1,2})[./](\d{1,2})[./](\d{4})", text or "")
    if not m:
        return None
    try:
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None


def url_date(url: str) -> date | None:
    """A ``/yyyy/mm/dd/`` date in a URL path, or None."""
    m = re.search(r"/(\d{4})/(\d{2})/(\d{2})/", url)
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def text_of(page: BeautifulSoup, selector: str) -> str | None:
    el = page.select_one(selector)
    return clean(el.get_text(" ")) if el else None


def greek_key(text: str) -> str:
    """Upper case without accents or diaeresis: "Η άποψή μας" -> "Η ΑΠΟΨΗ ΜΑΣ"."""
    decomposed = unicodedata.normalize("NFD", clean(text))
    return "".join(c for c in decomposed if not unicodedata.combining(c)).upper()


_GREEK_MONTHS = {
    greek_key(name): n
    for n, names in enumerate(
        (
            ("Γενάρη", "Ιανουαρίου"),
            ("Φλεβάρη", "Φεβρουαρίου"),
            ("Μάρτη", "Μαρτίου"),
            ("Απρίλη", "Απριλίου"),
            ("Μάη", "Μαΐου"),
            ("Ιούνη", "Ιουνίου"),
            ("Ιούλη", "Ιουλίου"),
            ("Αυγούστου", "Αύγουστου"),
            ("Σεπτέμβρη", "Σεπτεμβρίου"),
            ("Οκτώβρη", "Οκτωβρίου"),
            ("Νοέμβρη", "Νοεμβρίου"),
            ("Δεκέμβρη", "Δεκεμβρίου"),
        ),
        start=1,
    )
    for name in names
}
_GREEK_DATE = re.compile(r"(\d{1,2})\s+(\S+)\s+(\d{4})")


def greek_date(text: str | None) -> date | None:
    """The first date written out in Greek ("Σάββατο 15 Μάρτη 2008", "16 Νοεμβρίου 2026,
    13:15"), or None."""
    m = _GREEK_DATE.search(text or "")
    month = _GREEK_MONTHS.get(greek_key(m.group(2))) if m else None
    if m is None or month is None:
        return None
    try:
        return date(int(m.group(3)), month, int(m.group(1)))
    except ValueError:
        return None


_BLANK_LINE = re.compile(r"\n\s*\n")


def br_paragraphs(container: Tag | None, drop: str | None = None) -> str:
    """Text of ``container`` split into paragraphs at blank lines made by ``<br><br>`` (old
    pages with no ``<p>`` tags), one paragraph per blank line. ``drop`` as for ``paragraphs``."""
    if container is None:
        raise ParseError("article body not found")
    if drop:
        for el in container.select(drop):
            el.decompose()
    for br in container.find_all("br"):
        br.replace_with("\n")
    for el in container.find_all(["script", "style"]):
        el.decompose()
    parts = [clean(block) for block in _BLANK_LINE.split(container.get_text(""))]
    text = "\n\n".join(p for p in parts if p)
    if not text:
        raise ParseError("article body is empty")
    return text
