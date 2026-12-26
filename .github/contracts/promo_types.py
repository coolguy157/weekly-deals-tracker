"""
promo_types.py
Single canonical declarative contract for promotion types and shared BOGO keywords.

Boundary invariant: modules in `contracts/` must import only Python stdlib modules
(no I/O, DB, regex parsers, or subproject imports). Enforced by test_import_hygiene.py.
"""

from enum import Enum
from typing import FrozenSet, Tuple


class PromoType(str, Enum):
    """Canonical promotion classifications emitted by PromoExtractor."""

    STANDARD = "standard"
    BOGO = "bogo"
    MUST_BUY = "must_buy"
    MEAL_DEAL = "meal_deal"
    BUNDLE = "bundle"
    DIGITAL_COUPON = "digital_coupon"
    POINTS_REDEMPTION = "points_redemption"
    POINTS_BONUS = "points_bonus"
    SPEND_SAVE = "spend_save"
    PERCENT_OFF = "percent_off"
    DOLLAR_OFF = "dollar_off"
    BASKET_COUPON = "basket_coupon"
    STORE_COUPON = "store_coupon"
    FLASH_SALE = "flash_sale"


# Promo types whose advertised price is NOT a standalone single-unit retail price.
# Legacy aliases ("bxgy", "buy_x_get_y") are included for historical DB rows.
NON_STANDALONE_PROMO_TYPES: FrozenSet[str] = frozenset({
    PromoType.BOGO.value,
    PromoType.MUST_BUY.value,
    PromoType.MEAL_DEAL.value,
    PromoType.BUNDLE.value,
    "bxgy",
    "buy_x_get_y",
})

# Promo types representing basket- or store-wide digital coupons.
COUPON_PROMO_TYPES: FrozenSet[str] = frozenset({
    PromoType.BASKET_COUPON.value,
    PromoType.STORE_COUPON.value,
})

# Promo types representing points-based offers (redemptions or bonus multipliers).
POINTS_PROMO_TYPES: FrozenSet[str] = frozenset({
    PromoType.POINTS_REDEMPTION.value,
    PromoType.POINTS_BONUS.value,
})

# Historical promo_type tags excluded from normal time-decayed price baselines.
BASELINE_EXCLUDED_PROMO_TYPES: FrozenSet[str] = frozenset({
    "doorbuster",
    "outlier",
})

# Shared lowercase BOGO detection keywords for mobile-app tile scanning.
BOGO_KEYWORDS: Tuple[str, ...] = (
    "buy 1 get 1",
    "buy 2 get 2",
    "buy 2 get 3",
    "buy 3 get 3",
    "bogo",
)

# Phrases marking promotional bundles / qualifying groups that must never be split during ad grouping.
NON_SPLITTABLE_PROMO_PHRASES: Tuple[str, ...] = (
    "bogo",
    "buy 1 get",
    "buy 2 get",
    "buy 3 get",
    "buy one get",
    "get 1 free",
    "get 2 free",
    "get 3 free",
    "get one free",
    "when you buy",
    "must buy",
    "mix & match",
    "mix and match",
    "mix or match",
    "participating",
    "meal deal",
)
