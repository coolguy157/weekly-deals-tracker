"""
units.py
Parsing and standardization of package units, numeric sizes, and measurement weights.
"""

from typing import Tuple, Optional
import re

UNIT_WORDS_REGEX = r"oz|ounce|lb|pound|ct|count|pk|pack|ltr|liter|quart|qt|pint|pt|gal|gallon|ml"

# Common grocery unit regex (handles ranges like 12-14 oz as well as single values like 16 oz or .5 ltr)
# Guards against matching dollar prices (e.g. "$9.99 lb" or "$1.99/lb") as package sizes.
UNIT_PATTERN = re.compile(
    rf"(?<![\$\d])(?<!\$\s)((?:\d+(?:\.\d+)?|\.\d+))\s*-\s*((?:\d+(?:\.\d+)?|\.\d+))\s*({UNIT_WORDS_REGEX})\b|"
    rf"(?<![\$\d])(?<!\$\s)((?:\d+(?:\.\d+)?|\.\d+))\s*({UNIT_WORDS_REGEX})\b",
    re.IGNORECASE,
)

# Canonical per-pound rate patterns
PER_LB_PRICE_RE = re.compile(
    r"(?:\$\s*\d+(?:\.\d+)?\s*/?\s*lb\b|(?:/\s*lb\b|\bper\s+(?:lb|pound)\b|\blb\s+member\s+price\b|\bsold\s+by\s+the\s+(?:lb|pound)\b))",
    re.IGNORECASE,
)


def recalc_unit_price(price: Optional[float], unit_size: Optional[float]) -> Optional[float]:
    """Compute rounded unit price ($/unit) when both price and positive size are known."""
    if price is None or not unit_size or unit_size <= 0:
        return None
    return round(price / unit_size, 4)

UNIT_MAP = {
    "ounce": "oz",
    "pound": "lb",
    "count": "ct",
    "pack": "pk",
    "liter": "ltr",
    "quart": "qt",
    "pint": "pt",
    "gallon": "gal",
}


def extract_unit_info(text: str) -> Tuple[Optional[float], Optional[str]]:
    """Extract numeric size and standardized unit of measure from product text."""
    # Check for half gallon references (common in ice cream, milk, iced tea)
    if re.search(r"\b(?:half\s+gal(?:lon)?|1/2\s+gal(?:lon)?)\b", text, re.IGNORECASE):
        return 64.0, "oz"

    # Check for seafood/meat count per pound (e.g., "31-40 ct per lb", "16-20 count/lb", "21-25 count per pound")
    # This denotes shrimp sizing grade, sold by the pound, NOT a fixed count package.
    if re.search(r"\b(?:\d+\s*-\s*\d+|\d+)\s*(?:ct|count)\s*(?:per\s+(?:lb|pound)|/\s*(?:lb|pound))\b", text, re.IGNORECASE):
        return 1.0, "lb"

    # Check for per-unit rate modifiers (e.g. "20% Off/lb.", "$2.00 Off/lb.", "5.00 Off/lb.", "$1.00 Off/ea.", "lb member price")
    if re.search(r"\b(?:lb\s+member\s+price|sold\s+by\s+the\s+lb|sold\s+by\s+the\s+pound)\b", text, re.IGNORECASE):
        return 1.0, "lb"

    m_rate = re.search(r"(?:per\s+|/\s*)(lb|pound|oz|ounce|ea|each|count|ct)\b", text, re.IGNORECASE)
    if m_rate:
        u_raw = m_rate.group(1).lower()
        std_u = UNIT_MAP.get(u_raw, u_raw)
        return 1.0, std_u

    # Strip out any explicit dollar prices (e.g. "$9.99 lb", "$1.99/lb", "$5.00 ea") so prices are never mistaken for package weights
    clean_text = re.sub(r"\$\s*\d+(?:\.\d+)?(?:\s*/?\s*(?:lb|pound|oz|ounce|ea|each|ct|count|pk|pack))?", "", text, flags=re.IGNORECASE)

    # Guard: Diapers / training pants / nighttime underwear wearer body weight (e.g., "43-68 lb", "68-95 lb", "22-37 lbs")
    # This denotes child weight for sizing, NOT package weight.
    if re.search(r"\b(?:diapers?|training\s+pants|underpants|underwear|goodnites|pull-?ups?|pampers|huggies|luvs)\b", clean_text, re.IGNORECASE):
        clean_text = re.sub(r"\b\d+\s*-\s*\d+\s*(?:lbs?|pounds?)\b", "", clean_text, flags=re.IGNORECASE)

    match = UNIT_PATTERN.search(clean_text)
    if not match:
        return None, None

    if match.group(1) and match.group(2):
        # Range like 12-14 oz -> use average
        size = round((float(match.group(1)) + float(match.group(2))) / 2.0, 3)
        unit = match.group(3).lower()
    else:
        size = round(float(match.group(4)), 3)
        unit = match.group(5).lower()

    std_unit = UNIT_MAP.get(unit, unit)
    return size, std_unit


def is_per_lb_advertised_price(text: str) -> bool:
    """Return True if text states a per-pound advertised price (not an off/lb discount)."""
    if not text:
        return False
    if re.search(r"\boff\s*(?:/|\bper\b)\s*(?:lb|pound)\b", text, re.IGNORECASE):
        return False
    return bool(PER_LB_PRICE_RE.search(text))
