"""Efimerida ton Syntakton (efsyn.gr): "Απόψεις" (opinion), in the "Στήλες" section.

The /stiles/ listing pages stop at about page 100 (some six months back), so the sample
uses the deeper /stiles/apopseis/ listing.

Interviews (Task 8g): the section "Συνεντεύξεις", in the URL of the old-style pages
(``/politiki/synenteyxeis/<id>_<slug>/``, ``/tehnes/efsyn-city/synenteyxeis/...``,
``/efsyn-city/synenteyxeis/...``) and in the JSON-LD ``articleSection`` of every page
("Πολιτική, Συνεντεύξεις"; the Efsyn City interviews only in the URL). A new-style URL (``/politiki/<id>/<slug>/``) names only the top
section, so its interviews are known only from the page.
"""

import re
from collections.abc import Iterator
from datetime import date

from bs4 import BeautifulSoup

from semval.sampling.article import NOT_SAMPLED, Genre, NotSampled, ParsedArticle
from semval.sampling.fetch import PoliteFetcher
from semval.sampling.jsonld import find_typed
from semval.sampling.listing import Item, paged_spread
from semval.sampling.parsing import clean, dmy_date, iso_date, paragraphs, soup, text_of

BASE = "https://www.efsyn.gr"
LISTING = f"{BASE}/stiles/apopseis/"
N_PAGES = 8
# New-style /stiles/1512727/slug/ and old-style /stiles/apopseis/503905_slug/ article URLs.
_ARTICLE = re.compile(r"^https://www\.efsyn\.gr/stiles/(?:\d+/[^/]+|[a-z-]+/\d+_[^/]+)/$")
# Any article: old-style /<section>[/<sub>...]/<id>_<slug>/ or new-style /<section>/<id>/<slug>/.
_ANY_ARTICLE = re.compile(
    r"^https?://(?:www\.)?efsyn\.gr(?::\d+)?/(?:[a-z0-9-]+/)+(?:\d+_[^/]+|\d+/[^/]+)/$"
)
_INTERVIEW_PATH = re.compile(
    r"^https?://(?:www\.)?efsyn\.gr(?::\d+)?/(?:[a-z0-9-]+/)*synenteyxeis/\d+_[^/]+/$"
)
EDITORIAL_SECTION = "Η άποψη της"  # "Η άποψη της ΕφΣυν": the paper's own view
OPINION_SECTION = "Απόψεις"
INTERVIEW_SECTION = "Συνεντεύξεις"


def genre_of(url: str, section: str) -> Genre | NotSampled:
    if not _ARTICLE.match(url):
        sections = {s.strip() for s in section.split(",")}
        if _INTERVIEW_PATH.match(url) or (
            INTERVIEW_SECTION in sections and _ANY_ARTICLE.match(url)
        ):
            return Genre.INTERVIEW
        return NOT_SAMPLED
    if EDITORIAL_SECTION in section:
        return Genre.EDITORIAL
    return Genre.OPINION if OPINION_SECTION in section else Genre.COLUMNS


def page_items(page: BeautifulSoup) -> list[Item]:
    items = []
    for card in page.select("article.post"):
        link = card.select_one(".post-title a[href]")
        url = str(link.get("href", "")) if link else ""
        if _ARTICLE.match(url):
            stamp = card.select_one("time")
            items.append((url, dmy_date(stamp.get_text()) if stamp else None))
    return items


def page_url(n: int) -> str:
    return LISTING if n == 1 else f"{LISTING}page/{n}/"


class Efsyn:
    source_id = "gr-efsyn-website"

    def list_candidates(self, fetcher: PoliteFetcher, since: date, until: date) -> Iterator[str]:
        return paged_spread(fetcher, page_url, page_items, since, until, N_PAGES)

    def parse(self, url: str, html: str) -> ParsedArticle:
        page = soup(html)
        art = find_typed(html, {"NewsArticle", "OpinionNewsArticle", "Article"}) or {}
        return ParsedArticle(
            title=clean(str(art.get("headline") or text_of(page, "h1") or "")),
            date=iso_date(art.get("datePublished")),
            genre=genre_of(url, str(art.get("articleSection") or "")),
            text=paragraphs(page.select_one("div.article-body"), "div.article-sub.prose p"),
        )
