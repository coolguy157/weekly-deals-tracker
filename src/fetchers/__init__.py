"""Pluggable circular fetcher package for multi-store ingestion."""

from .base import CircularFetcher, FetchContext, FetchResult
from .registry import FETCHER_REGISTRY, get_fetcher, fetch_with_fallback

__all__ = [
    "CircularFetcher",
    "FETCHER_REGISTRY",
    "FetchContext",
    "FetchResult",
    "fetch_with_fallback",
    "get_fetcher",
]
