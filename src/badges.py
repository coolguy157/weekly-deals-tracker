"""
badges.py
Single canonical declarative registry for deal badge priorities, labels, and terminal colors.
"""

from dataclasses import dataclass
from typing import Dict

from contracts.badges import BadgeKey


@dataclass(frozen=True)
class BadgeSpec:
    """Declarative metadata for a deal badge."""

    key: str
    priority: float
    label: str
    color: str = ""
    web_label: str = ""
    css_class: str = ""
    family: str = "neutral"  # "atl" | "points" | "great" | "extended" | "hike" | "neutral"
    tier: str = "routine"    # "best" | "great" | "modest" | "routine"
    is_extended: bool = False
    is_points: bool = False


BADGE_SPECS: Dict[str, BadgeSpec] = {
    BadgeKey.POINTS_FREEBIE.value: BadgeSpec(BadgeKey.POINTS_FREEBIE.value, 0.0, "[🪙 FREEBIE]", "\033[95m", "🪙 FREE W/ POINTS", "points-freebie", family="points", tier="best", is_points=True),
    BadgeKey.NEW_ALL_TIME_LOW.value: BadgeSpec(BadgeKey.NEW_ALL_TIME_LOW.value, 1.0, "[🔥 NEW ATL]", "\033[91m", "🔥 NEW ALL-TIME LOW", "atl new-atl", family="atl", tier="best"),
    BadgeKey.MATCHES_ATL.value: BadgeSpec(BadgeKey.MATCHES_ATL.value, 1.1, "[⭐ MATCH ATL]", "\033[93m", "⭐ MATCHES ATL", "match-atl", family="atl", tier="best"),
    BadgeKey.ALL_TIME_LOW.value: BadgeSpec(BadgeKey.ALL_TIME_LOW.value, 1.2, "[* ALL-TIME LOW]", "\033[92m", "🔥 ALL-TIME LOW", "atl", family="atl", tier="best"),
    BadgeKey.POINTS_DEAL.value: BadgeSpec(BadgeKey.POINTS_DEAL.value, 2.0, "[🪙 POINTS DEAL]", "\033[95m", "🪙 HIGH-YIELD POINTS", "points-deal", family="points", tier="great", is_points=True),
    BadgeKey.POINTS_REWARD.value: BadgeSpec(BadgeKey.POINTS_REWARD.value, 3.0, "[🪙 REWARD]", "\033[95m", "🪙 POINTS REWARD", "points-reward", family="points", tier="great", is_extended=True, is_points=True),
    BadgeKey.SPEND_SAVE.value: BadgeSpec(BadgeKey.SPEND_SAVE.value, 4.0, "[🏷️ SPEND & SAVE]", "\033[93m", "🏷️ SPEND & SAVE", "spend-save", family="extended", tier="routine", is_extended=True),
    BadgeKey.PERCENT_OFF.value: BadgeSpec(BadgeKey.PERCENT_OFF.value, 5.0, "[% DISCOUNT]", "\033[96m", "🏷️ % OFF", "percent-off", family="extended", tier="routine", is_extended=True),
    BadgeKey.BEAT_AVERAGE.value: BadgeSpec(BadgeKey.BEAT_AVERAGE.value, 6.0, "[^ BEAT AVERAGE]", "\033[96m", "✨ GREAT DEAL", "great", family="great", tier="great"),
    BadgeKey.CYCLE_REFRESH.value: BadgeSpec(BadgeKey.CYCLE_REFRESH.value, 7.0, "[~ CYCLE REFRESH]", "\033[94m", "🔄 CYCLE MATCH", "cycle", family="extended", tier="routine", is_extended=True),
    BadgeKey.FIRST_SEEN.value: BadgeSpec(BadgeKey.FIRST_SEEN.value, 8.0, "[+ FIRST SEEN]", "\033[93m", "🌱 FIRST SEEN", "firstseen", family="extended", tier="routine", is_extended=True),
    BadgeKey.POINTS_REDEMPTION.value: BadgeSpec(BadgeKey.POINTS_REDEMPTION.value, 9.0, "[🪙 REDEEM]", "\033[94m", "🪙 REDEEM POINTS", "points-redemption", family="points", tier="routine", is_extended=True, is_points=True),
    BadgeKey.STANDARD_DEAL.value: BadgeSpec(BadgeKey.STANDARD_DEAL.value, 10.0, "[DEAL]", "\033[90m", "", "", family="neutral", tier="routine"),
    BadgeKey.PRICE_HIKE.value: BadgeSpec(BadgeKey.PRICE_HIKE.value, 11.0, "[! PRICE HIKE]", "\033[91m", "⚠️ PRICE HIKE", "hike", family="hike", tier="modest", is_extended=True),
    BadgeKey.SEE_AD.value: BadgeSpec(BadgeKey.SEE_AD.value, 12.0, "[SEE AD]", "\033[90m", "", "", family="neutral", tier="routine"),
    BadgeKey.STORE_COUPON.value: BadgeSpec(BadgeKey.STORE_COUPON.value, 13.0, "[🎟️ COUPON]", "\033[95m", "", "", family="neutral", tier="routine"),
    BadgeKey.BASKET_COUPON.value: BadgeSpec(BadgeKey.BASKET_COUPON.value, 13.0, "[🎟️ COUPON]", "\033[95m", "", "", family="neutral", tier="routine"),
}

ATL_BADGE_KEYS = frozenset({
    BadgeKey.NEW_ALL_TIME_LOW.value,
    BadgeKey.MATCHES_ATL.value,
    BadgeKey.ALL_TIME_LOW.value,
})

# Declarative thresholds for points redemption classification in analyzer_scoring.py.
POINTS_REDEMPTION_POLICY = {
    "freebie_max_points": 10,
    "freebie_min_yield_per_pt": 0.10,
    "high_yield_avg_multiplier": 1.3,
    "high_yield_min_per_pt": 0.03,
    "cash_base_point_value": 0.01,
}

BADGE_PRIORITY_MAP: Dict[str, float] = {k: spec.priority for k, spec in BADGE_SPECS.items()}
BADGE_LABELS: Dict[str, str] = {k: spec.label for k, spec in BADGE_SPECS.items()}
BADGE_COLORS: Dict[str, str] = {k: spec.color for k, spec in BADGE_SPECS.items()}
POINTS_BADGE_KEYS = frozenset(k for k, spec in BADGE_SPECS.items() if spec.is_points)
EXTENDED_BADGE_KEYS = frozenset(k for k, spec in BADGE_SPECS.items() if spec.is_extended)

# Threshold (%) above historical average considered a modest/high deal in UI badges.
MODEST_DEAL_ABOVE_AVG_PCT = 15.0

# Canonical thresholds for historical price summary callouts in the web UI.
HISTORY_SUMMARY_POLICY = {
    "near_avg_multiplier": 1.05,
    "modest_above_min_pct": 25,
    "show_vs_low_pill_pct": 20,
}

# Canonical user item rating display metadata shared across badge and categorize views.
RATING_SPECS = {
    "love": {
        "label": "Favorite",
        "tag_label": "❤️ Favorite",
        "badge_prefix": "❤️ FAVORITE",
        "button_label": "❤️ Love",
        "card_class": "is-loved",
        "tag_class": "rating-love",
        "badge_class": "user-loved",
        "btn_class": "btn-love",
    },
    "deal_only": {
        "label": "Deal Only",
        "tag_label": "🎯 Deal Only",
        "badge_prefix": "🎯 DEAL PICK",
        "button_label": "🎯 Deal Only",
        "card_class": "is-deal-only",
        "tag_class": "rating-deal-only",
        "badge_class": "user-deal-only",
        "btn_class": "btn-deal-only",
    },
    "giveaway": {
        "label": "Giveaway",
        "tag_label": "🎁 Giveaway",
        "badge_prefix": "🎁 GIVEAWAY",
        "button_label": "🎁 Giveaway",
        "card_class": "is-giveaway",
        "tag_class": "rating-giveaway",
        "badge_class": "user-giveaway",
        "btn_class": "btn-giveaway",
    },
    "hide": {
        "label": "Hidden",
        "tag_label": "🚫 Hidden",
        "badge_prefix": "🚫 HIDDEN",
        "button_label": "🚫 Hide",
        "card_class": "is-hidden",
        "tag_class": "rating-hide",
        "badge_class": "user-hidden",
        "btn_class": "btn-hide",
    },
}

# Canonical featured-deal scoring weights & thresholds exported to the web frontend.
SCORING_CONFIG = {
    "base_quality": 30,
    "free_giveaway_max_price": 0.25,
    "front_page_bonus": 40,
    "quality_weights": {
        "free": 500,
        "new_atl": 300,
        "match_atl": 200,
        "points_deal": 180,
        "cat_best": 150,
        "great": 120,
        "promo": 80,
    },
    "affinity_weights": {
        "love": 350,
        "deal_only_gated": 150,
        "deal_only_ungated": -50,
        "giveaway_free": 200,
        "giveaway_paid": -200,
    },
}


def get_badge_priority(badge: str, default: float = 99.0) -> float:
    """Return the canonical sort priority for a badge (lower is higher priority)."""
    if not badge:
        return default
    return BADGE_PRIORITY_MAP.get(badge.upper(), default)


def build_badge_registry_payload() -> Dict[str, Dict[str, object]]:
    """Build the JSON-serializable badge_registry dict for web exports and codegen."""
    return {
        key: {
            "priority": spec.priority,
            "label": spec.label,
            "web_label": spec.web_label,
            "css_class": spec.css_class,
            "family": spec.family,
            "tier": spec.tier,
            "is_extended": spec.is_extended,
            "is_points": spec.is_points,
        }
        for key, spec in BADGE_SPECS.items()
    }
