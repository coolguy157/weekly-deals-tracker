"""Protocol and context dataclasses for pluggable circular fetchers."""

from dataclasses import dataclass
from typing import List, Optional, Protocol

from ..fetcher import FlyerMetadata
from ..normalizer.models import NormalizedDeal
from ..stores import StoreConfig


@dataclass(frozen=True)
class FetchContext:
    """Typed context passed to every CircularFetcher adapter."""

    store: StoreConfig
    front_page_only: bool = False
    front_page_number: Optional[int] = None


@dataclass(frozen=True)
class FetchResult:
    """Normalized result returned by a CircularFetcher adapter."""

    flyer: FlyerMetadata
    deals: List[NormalizedDeal]
    source_type: str


class CircularFetcher(Protocol):
    """Minimal interface implemented by every store/platform circular adapter."""

    source_type: str

    def fetch(self, ctx: FetchContext) -> Optional[FetchResult]:
        """Fetch and normalize active circular deals for ctx.store."""
        ...
