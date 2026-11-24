"""Per-source adapters. All source-specific parsing lives in this package."""

from semval.sampling.adapters.base import SourceAdapter
from semval.sampling.adapters.conversation import Conversation
from semval.sampling.adapters.efsyn import Efsyn
from semval.sampling.adapters.generic import GenericAdapter, apply_politeness
from semval.sampling.adapters.guardian import Guardian
from semval.sampling.adapters.standard import Standard
from semval.sampling.adapters.tanea import TaNea
from semval.sampling.adapters.tovima import ToVima
from semval.sources import Source

__all__ = ["ADAPTERS", "GenericAdapter", "SourceAdapter", "adapters_for", "apply_politeness"]

ADAPTERS: dict[str, SourceAdapter] = {
    a.source_id: a for a in (ToVima(), TaNea(), Efsyn(), Guardian(), Standard(), Conversation())
}


def adapters_for(registry: list[Source]) -> dict[str, SourceAdapter]:
    """The hand-written adapters, plus a ``GenericAdapter`` per source with ``crawl:``.

    A hand-written adapter always wins, even when its source also has a ``crawl:`` block.
    """
    out: dict[str, SourceAdapter] = dict(ADAPTERS)
    for src in registry:
        if src.crawl is not None and src.id not in out:
            out[src.id] = GenericAdapter(src, src.crawl)
    return out
