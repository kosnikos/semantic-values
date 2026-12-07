"""Small pools and registries for the weighting tests."""

import datetime

from conftest import make_source
from semval.sampling.sample import SampleManifest
from semval.sources import Source
from semval.units import Document


def doc(source_id: str, year: int, month: int = 1, i: int = 0, country: str = "GB") -> Document:
    return Document(
        id=f"{source_id}:{year}{month:02d}{i:04d}",
        source_id=source_id,
        country=country,
        language="en",
        date=datetime.date(year, month, 1 + i % 28),
        genre="opinion",
        url=f"https://example.org/{source_id}/{year}/{month}/{i}",
        text_sha256=f"{source_id}-{year}-{month}-{i}",
    )


def pool(counts: dict[str, int], year: int = 2010, country: str = "GB", months: int = 12):
    """A pool manifest with ``counts[source_id]`` documents in one country-year, spread over
    ``months`` months."""
    docs = [
        doc(sid, year, 1 + i % months, i, country) for sid, n in counts.items() for i in range(n)
    ]
    return SampleManifest(name="pool-test", stats={}, documents=docs)


def registry(categories: dict[str, str | None], country: str = "GB") -> dict[str, Source]:
    return {
        sid: Source(**make_source(id=sid, country=country, category=cat))
        for sid, cat in categories.items()
    }
