"""Per-source adapters. All source-specific parsing lives in this package."""

from semval.sampling.adapters.base import SourceAdapter
from semval.sampling.adapters.conversation import Conversation
from semval.sampling.adapters.efsyn import Efsyn
from semval.sampling.adapters.ekklesia import Ekklesia
from semval.sampling.adapters.eleftherotypia import Eleftherotypia
from semval.sampling.adapters.generic import GenericAdapter, apply_politeness
from semval.sampling.adapters.guardian import Guardian
from semval.sampling.adapters.ingr import InGr
from semval.sampling.adapters.lifo import LiFO
from semval.sampling.adapters.lwlies import LittleWhiteLies
from semval.sampling.adapters.newhumanist import NewHumanist
from semval.sampling.adapters.premier import PremierChristianity
from semval.sampling.adapters.protagon import Protagon
from semval.sampling.adapters.rizospastis import Rizospastis
from semval.sampling.adapters.slugger import SluggerOToole
from semval.sampling.adapters.standard import Standard
from semval.sampling.adapters.tanea import TaNea
from semval.sampling.adapters.tovima import ToVima
from semval.sampling.adapters.whitereview import WhiteReview
from semval.sources import Source

__all__ = [
    "ADAPTERS",
    "CONFIGURED",
    "GenericAdapter",
    "SourceAdapter",
    "adapters_for",
    "apply_politeness",
]

ADAPTERS: dict[str, SourceAdapter] = {
    a.source_id: a
    for a in (
        ToVima(),
        TaNea(),
        Efsyn(),
        Guardian(),
        Standard(),
        Conversation(),
        Rizospastis(),
        Eleftherotypia(),
    )
}

# Hand-written adapters that keep GenericAdapter discovery: built from the source's crawl:.
CONFIGURED: dict[str, type[GenericAdapter]] = {
    a.source_id: a
    for a in (
        SluggerOToole,
        LiFO,
        Protagon,
        NewHumanist,
        Ekklesia,
        PremierChristianity,
        LittleWhiteLies,
        WhiteReview,
        InGr,
    )
}


def adapters_for(registry: list[Source]) -> dict[str, SourceAdapter]:
    """The hand-written adapters, plus a ``GenericAdapter`` per source with ``crawl:``.

    A hand-written adapter always wins, even when its source also has a ``crawl:`` block. A
    ``CONFIGURED`` one (a ``GenericAdapter`` subclass) is built from the source's ``crawl:``.
    """
    out: dict[str, SourceAdapter] = dict(ADAPTERS)
    for src in registry:
        if src.crawl is not None and src.id not in out:
            out[src.id] = CONFIGURED.get(src.id, GenericAdapter)(src, src.crawl)
    return out
