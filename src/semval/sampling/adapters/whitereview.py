"""The White Review (thewhitereview.org): sitemap discovery from ``crawl:``, its own body.

Essays, interviews and editorials share ``/feature/<slug>/``; the slug names interviews
(``interview-with-...``), roundtables and editorials, and the source's ``genre_rules`` take
it. The page has no article-type JSON-LD and no ``article:published_time``; the Yoast
``WebPage`` ``datePublished`` is the date (``date_fallbacks: [webpage]`` in ``crawl:``).

An interview's questions and answers sit outside the paragraphs a main-text extractor keeps:
the page has several ``div.article-content`` blocks (the introduction, then
``div.interview-block`` rows with the question as an ``h3`` in ``div.interviewer`` and the
answer as paragraphs in ``div.interviewee``, then the contributors' notes). The text is
therefore read from every ``div.article-content``: its paragraphs and the interviewer's
questions, in page order, without the title block, contributor notes or print-only parts.
"""

from semval.sampling.adapters.generic import GenericAdapter
from semval.sampling.article import ParsedArticle, ParseError
from semval.sampling.parsing import own_text, soup

_BLOCKS = "div.article-content"
_PARTS = "p, div.interviewer h3"
_NOT_BODY = "script, style, div.article-title-holder, div.contributor-bios, div.hidden-print"


def body_text(html: str) -> str:
    """The paragraphs and interview questions of the page's article-content blocks."""
    page = soup(html)
    for el in page.select(_NOT_BODY):
        el.decompose()
    parts: list[str] = []
    for block in page.select(_BLOCKS):
        if block.find_parent("div", class_="article-content") is not None:
            continue  # nested in a block already read
        parts += [own_text(el) for el in block.select(_PARTS)]
    return "\n\n".join(p for p in parts if p)


class WhiteReview(GenericAdapter):
    """``GenericAdapter`` discovery, date, title and genre; the text from the article-content
    blocks, so an interview keeps its questions and answers."""

    source_id = "gb-the-white-review"

    def parse(self, url: str, html: str) -> ParsedArticle:
        art = super().parse(url, html)
        text = body_text(html)
        if not text:
            raise ParseError(f"article body is empty: {url}")
        return ParsedArticle(title=art.title, date=art.date, genre=art.genre, text=text)
