"""Data models for deal evaluation and promo episode clustering."""

from dataclasses import dataclass
from typing import Optional

from contracts.badges import BadgeKey


@dataclass
class PromoEpisode:
    price: float
    unit_price: Optional[float]
    valid_from: str
    valid_to: str
    promo_type: str
    observations_count: int
    is_trusted: bool = True


@dataclass
class DealEvaluation:
    deal_id: int
    product_id: int
    canonical_name: str
    brand: Optional[str]
    current_price: Optional[float]
    unit_price: Optional[float]
    page_number: int
    is_front_page: bool
    historical_min: Optional[float]
    historical_avg: Optional[float]
    historical_max: Optional[float]
    past_observations_count: int
    diff_pct_vs_avg: Optional[float]
    badge: str
    summary_reason: str
    unit_size: Optional[float] = None
    unit_type: Optional[str] = None
    category: Optional[str] = None
    category_min_unit_price: Optional[float] = None
    category_avg_unit_price: Optional[float] = None
    promo_type: str = "standard"
    promo_detail: Optional[str] = None
    qualifying_qty: int = 1
    base_price: Optional[float] = None
    raw_deal_id: Optional[int] = None
    ad_id: Optional[str] = None
    ad_title: Optional[str] = None
    raw_title: Optional[str] = None
    image_url: Optional[str] = None
    points_cost: Optional[int] = None
    points_saved_value: Optional[float] = None
    points_rate_cents: Optional[float] = None
    area_historical_min: Optional[float] = None
    area_historical_avg: Optional[float] = None
    area_best_merchant: Optional[str] = None
    is_area_atl: bool = False
    is_store_atl: bool = False
    atl_scope: Optional[str] = None

    @property
    def is_new_atl(self) -> bool:
        """Returns True if this deal sets a new all-time low."""
        return (self.badge or "").upper() == BadgeKey.NEW_ALL_TIME_LOW.value

    @property
    def is_match_atl(self) -> bool:
        """Returns True if this deal matches an existing all-time low."""
        return (self.badge or "").upper() == BadgeKey.MATCHES_ATL.value

    @property
    def is_category_best(self) -> bool:
        """Returns True if this deal is the lowest unit price across all brands in its commodity category."""
        if self.category and self.unit_price is not None and self.category_min_unit_price is not None:
            return self.unit_price <= (self.category_min_unit_price + 0.005)
        return False
