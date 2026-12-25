"""
stores.py
Single canonical declarative registry for store presets, banner detection, and loyalty configs.
"""

from typing import Any, Dict, Optional, Tuple


_GIANT_PRESET: Dict[str, str] = {
    "zip": "17837",
    "merchant": "Giant Food Stores",
    "name": "Giant (Lewisburg, PA 17837)",
    "store_id": "50000262",
    "store_code": "6332",
}

_TOMTHUMB_PRESET: Dict[str, str] = {
    "zip": "75080",
    "merchant": "Tom Thumb",
    "name": "Tom Thumb (Richardson, TX 75080)",
}

STORE_PRESETS: Dict[str, Dict[str, str]] = {
    "giant": _GIANT_PRESET,
    "lewisburg": _GIANT_PRESET,
    "giant_lewisburg": _GIANT_PRESET,
    "tomthumb": _TOMTHUMB_PRESET,
    "tom_thumb": _TOMTHUMB_PRESET,
}

DEFAULT_STORE = "tomthumb"
DEFAULT_EXPORT_STORE = "giant"

# Normalized substrings (spaces/hyphens/underscores stripped) for Albertsons Companies banners.
ALBERTSONS_BANNER_KEYWORDS: Tuple[str, ...] = (
    "tomthumb",
    "safeway",
    "albertsons",
    "vons",
    "jewelosco",
    "acme",
    "shaw",
)

STORE_LOYALTY_CONFIGS: Dict[str, Dict[str, Any]] = {
    "giant": {
        "program": "Giant Choice",
        "point_name": "CHOICE points",
        "point_value": 0.0274,
        "reward_label": "grocery rewards",
        "text_keywords": ("choice", "point freebie", "point-freebie"),
        "banner_matcher": "giant",
    },
    "tomthumb": {
        "program": "for U",
        "point_name": "for U points",
        "point_value": 0.0150,  # 1.50c/pt realistic weighted (gas + tiered app freebies); 1.00c base cash
        "reward_label": "for U rewards",
        "text_keywords": ("for u", "foru"),
        "banner_matcher": "albertsons",
    },
}


def _normalize_banner(merchant: Optional[str]) -> str:
    if not merchant:
        return ""
    return merchant.lower().replace(" ", "").replace("-", "").replace("_", "")


def is_albertsons_banner(merchant: Optional[str]) -> bool:
    """Return True if the merchant belongs to Albertsons Companies (Tom Thumb, Safeway, etc.)."""
    m_norm = _normalize_banner(merchant)
    return bool(m_norm) and any(k in m_norm for k in ALBERTSONS_BANNER_KEYWORDS)


def is_giant_banner(merchant: Optional[str]) -> bool:
    """Return True if the merchant belongs to Giant Food Stores."""
    return "giant" in _normalize_banner(merchant)


_BANNER_MATCHERS = {
    "giant": is_giant_banner,
    "albertsons": is_albertsons_banner,
}


def resolve_store(store_key: Optional[str]) -> Optional[Dict[str, str]]:
    """Resolve a store preset alias to its zip and merchant configuration."""
    if not store_key:
        return None
    normalized = store_key.lower().strip().replace("-", "_").replace(" ", "_")
    return STORE_PRESETS.get(normalized)


def get_loyalty_config(merchant: Optional[str] = None, text: str = "") -> Dict[str, Any]:
    """Resolve store loyalty configuration declaratively by ad text keywords or merchant banner."""
    text_lower = text.lower() if text else ""
    if text_lower:
        for cfg in STORE_LOYALTY_CONFIGS.values():
            if any(kw in text_lower for kw in cfg["text_keywords"]):
                return cfg
    for cfg in STORE_LOYALTY_CONFIGS.values():
        matcher = _BANNER_MATCHERS.get(cfg["banner_matcher"])
        if matcher and matcher(merchant):
            return cfg
    return STORE_LOYALTY_CONFIGS["giant"]
