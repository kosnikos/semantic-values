"""Premier Christianity (premierchristianity.com): sitemap discovery from ``crawl:``, its own
page parse.

The yearly Google sitemaps (``googlesitemap.aspx?year=YYYY``) list every story; the URL names
its section (``/opinion/``, ``/columnists/``, ``/interviews/``, ``/reviews/``, ...) since the
2021 relaunch, while older stories were moved under ``/home/`` with no section. The source's
``genre_rules`` take the path. The pages carry no JSON-LD and no ``article:published_time``:
the date is the ``<meta name="pubdate">`` (an RFC 822 date, "Thu, 15 May 2025 10:19 GMT"),
the title the ``div.story_title h1``, the text ``div.storytext``.
"""

from datetime import date
from email.utils import parsedate_to_datetime

from semval.sampling.adapters.generic import GenericAdapter
from semval.sampling.article import ParsedArticle, ParseError
from semval.sampling.parsing import meta, paragraphs, soup, text_of

_NOT_BODY = "script, style, figure, div.inline_image"


def rfc822_date(value: str | None) -> date | None:
    """The date of an RFC 822 timestamp ("Wed, 15 Aug 2012 00:00 GMT"), or None."""
    if not value or not value.strip():
        return None
    try:
        return parsedate_to_datetime(value.strip()).date()
    except (TypeError, ValueError, IndexError):
        return None


class PremierChristianity(GenericAdapter):
    """``GenericAdapter`` discovery (the yearly sitemaps of ``crawl:``); date, title and text
    from the page, genre from the URL path."""

    source_id = "gb-premier-christianity"

    def parse(self, url: str, html: str) -> ParsedArticle:
        page = soup(html)
        day = rfc822_date(meta(page, "pubdate"))
        if day is None:
            raise ParseError(f"no publication date found: {url}")
        return ParsedArticle(
            title=text_of(page, "div.story_title h1") or meta(page, "og:title") or "",
            date=day,
            genre=self.genre(url, {}, page),  # the crawl: genre_rules on the URL path
            text=paragraphs(
                page.select_one("div.storytext"), "p, blockquote:not(:has(p))", drop=_NOT_BODY
            ),
        )
