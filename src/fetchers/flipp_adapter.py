"""Flipp API circular fetcher adapter."""

from typing import Optional

from ..fetcher import FlippAdFetcher
from ..normalizer import ProductNormalizer
from .base import FetchContext, FetchResult


class FlippFetcherAdapter:
    """Adapter wrapping FlippAdFetcher + ProductNormalizer behind CircularFetcher."""

    source_type = "flipp_api"

    def __init__(self, timeout: int = 30) -> None:
        self._timeout = timeout

    def fetch(self, ctx: FetchContext) -> Optional[FetchResult]:
        fetcher = FlippAdFetcher(timeout=self._timeout)
        normalizer = ProductNormalizer()
        flyers = fetcher.get_flyers_for_zip(
            postal_code=ctx.store.zip,
            merchant_filter=ctx.store.merchant,
            locale=ctx.store.locale,
        )
        if not flyers:
            return None

        weekly_ad = next((f for f in flyers if "weekly" in f.name.lower()), flyers[0])
        normalized_deals = []
        for f in flyers:
            _, items = fetcher.get_flyer_pages_and_items(
                flyer_id=f.id,
                front_page_only=ctx.front_page_only if f.id == weekly_ad.id else False,
                front_page_number=ctx.front_page_number if f.id == weekly_ad.id else None,
            )
            for item in items:
                item.flyer_id = weekly_ad.id
                normalized_deals.extend(normalizer.disaggregate_and_normalize(item))
        return FetchResult(flyer=weekly_ad, deals=normalized_deals, source_type=self.source_type)
