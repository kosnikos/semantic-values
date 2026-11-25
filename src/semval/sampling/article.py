"""What an adapter returns for one article page, and how it says "skip this page"."""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Final, Literal


class Genre(StrEnum):
    """Genres kept in the sample and the pool: the one list of accepted genres.

    Every filter (sampling, depth, the pool plan and collection) accepts a page exactly when
    its genre is a member of this enum; anything else is ``NOT_SAMPLED``.
    """

    OPINION = "opinion"
    LETTERS = "letters"
    COLUMNS = "columns"
    EDITORIAL = "editorial"
    INTERVIEW = "interview"  # owner ruling 2026-11-25: interviews are in the pool


NotSampled = Literal["other"]
# The genre an adapter gives a page outside the sampled genres (news, sport, cartoons...).
NOT_SAMPLED: Final[NotSampled] = "other"

MIN_TEXT_CHARS: Final = 600  # shorter "articles" are usually teasers or parse failures


@dataclass(frozen=True)
class ParsedArticle:
    title: str
    date: date | None
    genre: Genre | NotSampled  # NOT_SAMPLED pages are skipped
    text: str


class ParseError(ValueError):
    """The page is not an article the adapter can read."""


class OutOfScope(ParseError):
    """The page is a readable article, but outside the source's scope (e.g. another edition)."""
