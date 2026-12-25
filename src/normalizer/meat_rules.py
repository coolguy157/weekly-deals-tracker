"""
meat_rules.py
Declarative fresh meat, poultry, beef, pork, and ground-meat normalization rules.
Extracted from rules.py to keep domain rule modules focused and easy to scan.
"""

from dataclasses import dataclass
import re
from typing import Dict, Optional, Pattern, Tuple

from .vocabulary import FRESH_MEAT_STORE_BRANDS, MEAT_KEYWORDS, TOM_THUMB_MEAT_BRANDS


def _extract_lean_pct(
    canonical: str,
    lean_choices: Tuple[str, ...],
    fat_ratio_map: Dict[Tuple[str, ...], str],
) -> Optional[str]:
    """Extract lean percentage from numeric pattern or ratio/fat aliases."""
    choices_re = "|".join(lean_choices)
    m_pct = re.search(rf"\b({choices_re})(?:%|\s*%\s*lean|\s*/\s*\d+)?\b", canonical)
    if m_pct:
        return m_pct.group(1)
    c_lower = canonical.lower()
    for aliases, lean_pct in fat_ratio_map.items():
        if any(alias in c_lower for alias in aliases):
            return lean_pct
    return None


# Commodity fresh-meat store brands sourced from vocabulary.py.
_TOM_THUMB_MEAT_PREFIXES = TOM_THUMB_MEAT_BRANDS
_FRESH_MEAT_STORE_BRANDS = FRESH_MEAT_STORE_BRANDS
_GROUND_BEEF_CLEAR_BRANDS = _FRESH_MEAT_STORE_BRANDS | {"USDA Prime", "USDA Choice"}

_MEAT_PREFIX_MODIFIERS = ("Value Pack", "Family Size", "Small Pack")

_POULTRY_CUT_RULES: Tuple[Tuple[Pattern[str], str], ...] = (
    (re.compile(r"^(?:Fresh\s+)?Chicken\s+Thighs$", re.IGNORECASE), "Bone-In Chicken Thighs"),
    (re.compile(r"^Fresh\s+Chicken\s+Drumsticks$", re.IGNORECASE), "Chicken Drumsticks"),
    (re.compile(r"^(?:deli\s+)?wings$", re.IGNORECASE), "Chicken Wings"),
    (re.compile(r"^(?:deli\s+)?tenders$", re.IGNORECASE), "Chicken Tenders"),
)

_BEEF_CUT_RULES: Tuple[Tuple[Pattern[str], str], ...] = (
    (re.compile(r"^(?:USDA\s+Choice\s+(?:Beef\s+)?)?Bottom\s+Round(?:\s+Roast)?$", re.IGNORECASE), "Beef Bottom Round Roast"),
    (re.compile(r"^(?:USDA\s+Choice\s+(?:Beef\s+)?)?Top\s+Round(?:\s+Roast)?$", re.IGNORECASE), "Beef Top Round Roast"),
    (re.compile(r"^(?:USDA\s+Choice\s+(?:Beef\s+)?)?Eye\s+of\s+Round(?:\s+Roast)?$", re.IGNORECASE), "Beef Eye of Round Roast"),
    (re.compile(r"^(?:USDA\s+Choice\s+(?:Beef\s+)?)?Chuck(?:\s+Roast)?$", re.IGNORECASE), "Beef Chuck Roast"),
    (re.compile(r"^(?:USDA\s+Choice\s+(?:Beef\s+)?)?Short\s+Ribs?(?:\s+Bone-?in)?$", re.IGNORECASE), "Beef Short Ribs"),
    (re.compile(r"^(?:USDA\s+Choice\s+(?:Beef\s+)?)?Chuck\s+Shoulder\s+Roast(?:\s+Bone-?in)?$", re.IGNORECASE), "Beef Chuck Shoulder Roast Bone-In"),
)

_PORK_NOISE_PREFIXES = ("Fresh ", "Value Pack ", "Half ", "Bone-in ", "Bone-In ")
_PORK_NOISE_SUFFIX_RE = re.compile(
    r"\s+(?:Value Pack|Family Size|Sold in the bag|Bone-?In|Bone in)\b",
    re.IGNORECASE,
)
_PORK_PROCESSED_GUARD = (
    "seasoning", "sauce", "marinade", "rice", "beans", "dog food", "treat",
    "roll", "rolls", "soup", "bratwurst", "hot dog",
)
@dataclass(frozen=True)
class _PorkCutRule:
    """Declarative rule mapping pork cut keyword combinations to a canonical name."""

    canonical_name: str
    any_required: Tuple[str, ...] = ()
    all_required: Tuple[str, ...] = ()
    forbidden: Tuple[str, ...] = ()


_PORK_CUT_RULES: Tuple[_PorkCutRule, ...] = (
    _PorkCutRule("Pork Loin Chops", any_required=("pork loin chop", "pork loin chops", "assorted pork loin")),
    _PorkCutRule("Pork Chops", any_required=("pork chop", "pork chops")),
    _PorkCutRule("Boneless Half Pork Loin", any_required=("pork loin",), forbidden=("chop", "chops")),
    _PorkCutRule("Fresh Pork Butt Roast", any_required=("pork butt", "pork shoulder roast", "pork picnic shoulder")),
    _PorkCutRule("Fresh Pork Tenderloin", any_required=("pork tenderloin",), forbidden=("seasoning", "sauce")),
    _PorkCutRule("St. Louis Style Pork Ribs", all_required=("st. louis", "rib")),
    _PorkCutRule("Pork Baby Back Ribs", all_required=("baby back", "rib")),
    _PorkCutRule("Pork Spare Ribs", any_required=("spare rib", "sparerib")),
)

_GROUND_BEEF_LEAN_CHOICES = ("73", "80", "85", "90", "93")
_GROUND_BEEF_FAT_MAP: Dict[Tuple[str, ...], str] = {
    ("80/20", "20% fat"): "80",
    ("85/15", "15% fat"): "85",
    ("90/10", "10% fat"): "90",
    ("93/7", "7% fat"): "93",
    ("73/27", "27% fat"): "73",
}
_GROUND_BEEF_GOURMET_BRANDS = frozenset(("Schweid & Sons", "Rastelli's"))
_GROUND_BEEF_GOURMET_KEYWORDS = ("schweid", "rastelli", "wagyu", "meatloaf mix")

_GROUND_TURKEY_LEAN_CHOICES = ("85", "90", "93", "99")
_GROUND_TURKEY_FAT_MAP: Dict[Tuple[str, ...], str] = {
    ("99/1", "1% fat"): "99",
    ("93/7", "7% fat"): "93",
    ("85/15", "15% fat"): "85",
}


def apply_store_brand_meat_stripping(canonical: str) -> str:
    """Strip store brand prefix on fresh meat cuts (e.g. 'Signature Farms Boneless Chicken Breast')."""
    c_lower = canonical.lower()
    for prefix in _TOM_THUMB_MEAT_PREFIXES + _MEAT_PREFIX_MODIFIERS:
        if c_lower.startswith(prefix.lower()):
            remainder = canonical[len(prefix):].strip(" ,.-")
            if any(k in remainder.lower() for k in MEAT_KEYWORDS):
                return remainder
    return canonical


def apply_poultry_cut_standardization(canonical: str) -> str:
    """Standardize fresh meat/poultry cut descriptions and value pack suffixes."""
    c_lower = canonical.lower()
    if any(c_lower.startswith(p) for p in ("fresh boneless", "fresh whole", "fresh diced")):
        canonical = canonical[6:].strip()

    if "chicken" in canonical.lower() and canonical.lower().endswith(" value pack"):
        canonical = canonical[:-11].strip()

    for pattern, replacement in _POULTRY_CUT_RULES:
        if pattern.search(canonical):
            return replacement
    return canonical


def apply_beef_cut_standardization(canonical: str) -> str:
    """Standardize beef roast and cut descriptions."""
    has_usda_choice = "usda choice" in canonical.lower()
    for pattern, std_name in _BEEF_CUT_RULES:
        if pattern.search(canonical):
            return f"USDA Choice {std_name}" if has_usda_choice else std_name
    return canonical


def apply_pork_cut_standardization(
    canonical: str,
    brand: Optional[str],
) -> Tuple[str, Optional[str]]:
    """
    Standardize fresh supermarket pork cuts across flyer naming variations.
    Unifies Pork Loin Chops (Assorted, Value Pack, Bone-In, Boneless), Pork Butt Roasts, and Loins.
    """
    c_lower = canonical.lower()
    if not any(k in c_lower for k in ("pork", "sparerib", "spare rib", "baby back")):
        return canonical, brand
    if any(k in c_lower for k in _PORK_PROCESSED_GUARD):
        return canonical, brand

    if brand in _FRESH_MEAT_STORE_BRANDS:
        brand = None

    cleaned = canonical
    for noise in _PORK_NOISE_PREFIXES:
        if cleaned.lower().startswith(noise.lower()):
            cleaned = cleaned[len(noise):].strip()

    cleaned = _PORK_NOISE_SUFFIX_RE.sub("", cleaned).strip()
    c_clean_lower = cleaned.lower()

    for rule in _PORK_CUT_RULES:
        if rule.any_required and not any(k in c_clean_lower for k in rule.any_required):
            continue
        if rule.all_required and not all(k in c_clean_lower for k in rule.all_required):
            continue
        if rule.forbidden and any(k in c_clean_lower for k in rule.forbidden):
            continue
        return rule.canonical_name, brand

    return canonical, brand


def apply_ground_meat_standardization(
    canonical: str,
    brand: Optional[str],
) -> Tuple[str, Optional[str]]:
    """
    Standardize ground beef and ground turkey across supermarket naming variations.
    Unifies lean/fat percentages, strips store brand prefixes and noise suffixes (Value Pack, Fresh, etc.).
    """
    c_lower = canonical.lower()

    if "ground beef" in c_lower:
        if brand in _GROUND_BEEF_GOURMET_BRANDS or any(k in c_lower for k in _GROUND_BEEF_GOURMET_KEYWORDS):
            return canonical, brand

        is_patties = bool(re.search(r"\b(patties|burgers?)\b", c_lower))
        lean_pct = _extract_lean_pct(canonical, _GROUND_BEEF_LEAN_CHOICES, _GROUND_BEEF_FAT_MAP)
        suffix = " Patties" if is_patties else ""

        if brand in _GROUND_BEEF_CLEAR_BRANDS:
            brand = None

        if lean_pct:
            return f"{lean_pct}% Lean Ground Beef{suffix}", brand
        return f"Ground Beef{suffix}", brand

    if "ground turkey" in c_lower:
        lean_pct = _extract_lean_pct(canonical, _GROUND_TURKEY_LEAN_CHOICES, _GROUND_TURKEY_FAT_MAP)
        org_prefix = "Organic " if "organic" in c_lower else ""
        breast_suffix = " Breast" if "breast" in c_lower else ""
        brand_prefix = f"{brand} " if brand and brand not in _FRESH_MEAT_STORE_BRANDS else ""

        if lean_pct:
            return f"{brand_prefix}{org_prefix}{lean_pct}% Lean Ground Turkey{breast_suffix}".strip(), brand

    return canonical, brand
