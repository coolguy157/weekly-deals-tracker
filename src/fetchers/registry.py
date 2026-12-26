"""Registry resolving store fetcher_type strings to CircularFetcher adapters."""

import logging
from typing import Callable, Dict, Optional

from .base import CircularFetcher, FetchContext, FetchResult
from .flipp_adapter import FlippFetcherAdapter
from .giant_grid_adapter import GiantGridFetcherAdapter

logger = logging.getLogger(__name__)

FETCHER_REGISTRY: Dict[str, Callable[[], CircularFetcher]] = {
    "flipp": FlippFetcherAdapter,
    "giant_grid": GiantGridFetcherAdapter,
}


def get_fetcher(fetcher_type: str) -> CircularFetcher:
    """Instantiate a registered CircularFetcher adapter by type key."""
    factory = FETCHER_REGISTRY.get(fetcher_type)
    if factory is None:
        raise ValueError(f"Unknown fetcher_type {fetcher_type!r}; registered={sorted(FETCHER_REGISTRY)}")
    return factory()


def fetch_with_fallback(ctx: FetchContext) -> Optional[FetchResult]:
    """Execute store's primary fetcher, falling back to ctx.store.fetcher_fallback on error/empty."""
    primary = get_fetcher(ctx.store.fetcher_type)
    try:
        result = primary.fetch(ctx)
        if result and result.deals:
            return result
    except (OSError, RuntimeError, ValueError, KeyError, TimeoutError) as exc:
        logger.warning(f"Primary fetcher {ctx.store.fetcher_type!r} failed for {ctx.store.slug}: {exc}")

    if ctx.store.fetcher_fallback:
        fallback = get_fetcher(ctx.store.fetcher_fallback)
        return fallback.fetch(ctx)
    return None
