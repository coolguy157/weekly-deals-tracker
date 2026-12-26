"""
badges.py
Single canonical declarative enum for deal badge keys shared across deals_tracker,
stack_engine, and web contract generation.

Boundary invariant: modules in `contracts/` must import only Python stdlib modules.
Enforced by test_import_hygiene.py.
"""

from enum import Enum


class BadgeKey(str, Enum):
    """Canonical deal evaluation badge keys."""

    POINTS_FREEBIE = "POINTS_FREEBIE"
    NEW_ALL_TIME_LOW = "NEW_ALL_TIME_LOW"
    MATCHES_ATL = "MATCHES_ATL"
    ALL_TIME_LOW = "ALL_TIME_LOW"
    POINTS_DEAL = "POINTS_DEAL"
    POINTS_REWARD = "POINTS_REWARD"
    SPEND_SAVE = "SPEND_SAVE"
    PERCENT_OFF = "PERCENT_OFF"
    BEAT_AVERAGE = "BEAT_AVERAGE"
    CYCLE_REFRESH = "CYCLE_REFRESH"
    FIRST_SEEN = "FIRST_SEEN"
    POINTS_REDEMPTION = "POINTS_REDEMPTION"
    STANDARD_DEAL = "STANDARD_DEAL"
    PRICE_HIKE = "PRICE_HIKE"
    SEE_AD = "SEE_AD"
    STORE_COUPON = "STORE_COUPON"
    BASKET_COUPON = "BASKET_COUPON"
