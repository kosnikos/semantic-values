"""Slugger O'Toole (sluggerotoole.com): sitemap discovery from ``crawl:``, its own page parse.

Old posts carry no publication date in JSON-LD or meta tags, and the only ``<time>`` inside
the post's ``<article>`` belongs to a "recent posts" box, so the generic parse dates them
today. The WordPress permalink (``/2007/02/23/slug/``) is the publication date.
"""

from semval.sampling.adapters.generic import GenericAdapter
from semval.sampling.article import ParsedArticle, ParseError
from semval.sampling.parsing import paragraphs, soup, text_of, url_date

# The author box and the email-subscription box (a group block holding a Jetpack
# subscriptions form) sit inside the body; other group blocks can hold body paragraphs.
_NOT_BODY = (
    ".saboxplugin-wrap, .wp-block-group:has(.wp-block-jetpack-subscriptions),"
    " .wp-block-jetpack-subscriptions, script, style, figure"
)


class SluggerOToole(GenericAdapter):
    """``GenericAdapter`` discovery (the source's ``crawl:`` sitemaps); dates from the URL."""

    source_id = "gb-slugger-otoole"

    def parse(self, url: str, html: str) -> ParsedArticle:
        day = url_date(url)
        if day is None:
            raise ParseError(f"not a dated post URL: {url}")
        page = soup(html)
        return ParsedArticle(
            title=text_of(page, "h1.entry-title") or text_of(page, "h1") or "",
            date=day,
            genre=self.genre(url, {}, page),  # the crawl: genre_rules on the URL path
            text=paragraphs(page.select_one("article div.entry-content"), "p", drop=_NOT_BODY),
        )
