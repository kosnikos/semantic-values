"""The White Review (thewhitereview.org): sitemap discovery from ``crawl:``, its own body.

Essays, interviews and editorials share ``/feature/<slug>/``; the slug names interviews
(``interview-with-...``, ``an-interview-...``, ``in-conversation-...``), roundtables and
editorials, and the source's ``genre_rules`` take it. The page has no article-type JSON-LD and
no ``article:published_time``; the Yoast ``WebPage`` ``datePublished`` is the date
(``date_fallbacks: [webpage]`` in ``crawl:``).

An interview's questions and answers sit outside the paragraphs a main-text extractor keeps:
the page has several ``div.article-content`` blocks (the introduction, then
``div.interview-block`` rows, then the contributors' notes). In a row, ``div.interviewer``
holds a speaker label (``h3``, e.g. "THE WHITE REVIEW") and the question as loose text;
``div.interviewee`` holds the interviewee's label (``h3``) and the answer, as paragraphs or as
loose text with ``<br>``. The text is therefore read from every ``div.article-content``, in
page order: paragraphs, quotes and list items, subheads, and the loose text of the
interviewer and interviewee boxes; speaker labels and their ``<sup>`` initials, the title
block, contributor notes and print-only parts are left out. Date, title and genre are read
directly (the generic body extractor is not run).
"""

from bs4 import NavigableString, Tag

from semval.sampling.adapters.generic import ARTICLE_TYPES, GenericAdapter, _title
from semval.sampling.article import ParsedArticle, ParseError
from semval.sampling.jsonld import find_typed
from semval.sampling.parsing import clean, own_text, soup

_BLOCKS = "div.article-content"
_BOXES = "div.interviewer, div.interviewee"
_PARTS = f"p, blockquote:not(:has(p, li)), li, h2, h3, h4, {_BOXES}"
_NOT_BODY = (
    "script, style, div.article-title-holder, div.contributor-bios, div.hidden-print, "
    "div.interviewer > h3, div.interviewee > h3, div.interviewer > sup, div.interviewee > sup"
)
# Block children of a box: their text is read as parts of their own, not as loose text.
_BLOCK_TAGS = frozenset({"p", "blockquote", "ul", "ol", "li", "h2", "h3", "h4", "div", "table"})


def loose_text(box: Tag) -> str:
    """A box's own text outside its block children (a question, or a ``<br>`` answer)."""
    parts: list[str] = []
    for child in box.children:
        if isinstance(child, NavigableString):
            if type(child) is NavigableString:  # not a comment
                parts.append(str(child))
        elif isinstance(child, Tag) and child.name not in _BLOCK_TAGS:
            parts.append(child.get_text())
    return clean("".join(parts))


def body_text(html: str) -> str:
    """The text of the page's article-content blocks, in page order."""
    page = soup(html)
    for el in page.select(_NOT_BODY):
        el.decompose()
    for br in page.find_all("br"):
        br.replace_with("\n")
    parts: list[str] = []
    for block in page.select(_BLOCKS):
        if block.find_parent("div", class_="article-content") is not None:
            continue  # nested in a block already read
        for el in block.select(_PARTS):
            parts.append(loose_text(el) if el.name == "div" else own_text(el))
    return "\n\n".join(p for p in parts if p)


class WhiteReview(GenericAdapter):
    """``GenericAdapter`` discovery; date (with the source's ``date_fallbacks``), title and
    genre as the generic parse finds them; the text from the article-content blocks only,
    so an interview keeps its questions and answers. The generic body extractor is not
    run, so a page whose content is all interview blocks still parses."""

    source_id = "gb-the-white-review"

    def parse(self, url: str, html: str) -> ParsedArticle:
        page = soup(html)
        art = find_typed(html, set(ARTICLE_TYPES)) or {}
        day = self.page_date(html, art, page)
        if day is None:
            raise ParseError(f"no publication date found: {url}")
        text = body_text(html)
        if not text:
            raise ParseError(f"article body is empty: {url}")
        return ParsedArticle(
            title=_title(art, page), date=day, genre=self.genre(url, art, page), text=text
        )
