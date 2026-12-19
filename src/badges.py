"""
badges.py
Single canonical declarative registry for deal badge priorities, labels, and terminal colors.
"""

from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class BadgeSpec:
    """Declarative metadata for a deal badge."""

    key: str
    priority: float
    label: str
    color: str = ""


BADGE_SPECS: Dict[str, BadgeSpec] = {
    "POINTS_FREEBIE": BadgeSpec("POINTS_FREEBIE", 0.0, "[🪙 FREEBIE]", "\033[95m"),
    "NEW_ALL_TIME_LOW": BadgeSpec("NEW_ALL_TIME_LOW", 1.0, "[🔥 NEW ATL]", "\033[91m"),
    "MATCHES_ATL": BadgeSpec("MATCHES_ATL", 1.1, "[⭐ MATCH ATL]", "\033[93m"),
    "ALL_TIME_LOW": BadgeSpec("ALL_TIME_LOW", 1.2, "[* ALL-TIME LOW]", "\033[92m"),
    "POINTS_DEAL": BadgeSpec("POINTS_DEAL", 2.0, "[🪙 POINTS DEAL]", "\033[95m"),
    "POINTS_REWARD": BadgeSpec("POINTS_REWARD", 3.0, "[🪙 REWARD]", "\033[95m"),
    "SPEND_SAVE": BadgeSpec("SPEND_SAVE", 4.0, "[🏷️ SPEND & SAVE]", "\033[93m"),
    "PERCENT_OFF": BadgeSpec("PERCENT_OFF", 5.0, "[% DISCOUNT]", "\033[96m"),
    "BEAT_AVERAGE": BadgeSpec("BEAT_AVERAGE", 6.0, "[^ BEAT AVERAGE]", "\033[96m"),
    "CYCLE_REFRESH": BadgeSpec("CYCLE_REFRESH", 7.0, "[~ CYCLE REFRESH]", "\033[94m"),
    "FIRST_SEEN": BadgeSpec("FIRST_SEEN", 8.0, "[+ FIRST SEEN]", "\033[93m"),
    "POINTS_REDEMPTION": BadgeSpec("POINTS_REDEMPTION", 9.0, "[🪙 REDEEM]", "\033[94m"),
    "STANDARD_DEAL": BadgeSpec("STANDARD_DEAL", 10.0, "[DEAL]", "\033[90m"),
    "PRICE_HIKE": BadgeSpec("PRICE_HIKE", 11.0, "[! PRICE HIKE]", "\033[91m"),
    "SEE_AD": BadgeSpec("SEE_AD", 12.0, "[SEE AD]", "\033[90m"),
    "STORE_COUPON": BadgeSpec("STORE_COUPON", 13.0, "[🎟️ COUPON]", "\033[95m"),
    "BASKET_COUPON": BadgeSpec("BASKET_COUPON", 13.0, "[🎟️ COUPON]", "\033[95m"),
}

BADGE_PRIORITY_MAP: Dict[str, float] = {k: spec.priority for k, spec in BADGE_SPECS.items()}
BADGE_LABELS: Dict[str, str] = {k: spec.label for k, spec in BADGE_SPECS.items()}
BADGE_COLORS: Dict[str, str] = {k: spec.color for k, spec in BADGE_SPECS.items()}


def get_badge_priority(badge: str, default: float = 99.0) -> float:
    """Return the canonical sort priority for a badge (lower is higher priority)."""
    if not badge:
        return default
    return BADGE_PRIORITY_MAP.get(badge.upper(), default)
