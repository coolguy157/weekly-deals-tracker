"""Giant Food Stores grid circular fetcher adapter."""

from typing import Optional

from ..giant_grid_fetcher import GiantGridFetcher
from .base import FetchContext, FetchResult


class GiantGridFetcherAdapter:
    """Adapter wrapping GiantGridFetcher behind CircularFetcher."""

    source_type = "giant_grid_api"

    def fetch(self, ctx: FetchContext) -> Optional[FetchResult]:
        grid_fetcher = GiantGridFetcher()
        weekly_ad, normalized_deals = grid_fetcher.fetch_circular_deals(
            zip_code=ctx.store.zip,
            store_id_override=ctx.store.store_id,
        )
        if not weekly_ad or not normalized_deals:
            return None
        return FetchResult(flyer=weekly_ad, deals=normalized_deals, source_type=self.source_type)
