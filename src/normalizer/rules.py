"""
rules.py
Discrete domain rules and catalog canonicalization overrides for supermarket deals.
Separates domain transformations into declarative rule tables and shared helpers
backed by vocabulary.py rather than repeated procedural if/else chains.
"""

import re
from typing import Optional, Tuple, List, Dict, Pattern
from .vocabulary import (
    MEAT_KEYWORDS,
    SEASONING_KEYWORDS,
    DELI_BRANDS,
    STORE_BRANDS,
    BRAND_ALIASES,
    BARE_BRAND_HEAD_NOUNS,
)
from .units import UNIT_PATTERN, recalc_unit_price as _recalc_unit_price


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


# ---------------------------------------------------------------------------
# Declarative domain tables
# ---------------------------------------------------------------------------

COLLAGE_5_FOR_5_MAP: Dict[str, Tuple[str, str]] = {
    "kraft": ("Kraft Macaroni & Cheese", "Kraft"),
    "maruchan": ("Maruchan Yakisoba or Ramen", "Maruchan"),
    "michelina's": ("Michelina's Entree", "Michelina's"),
    "idahoan": ("Idahoan Mashed Potatoes", "Idahoan"),
    "bowl": ("Maruchan Ramen Bowl", "Maruchan"),
    "crest": ("Crest Toothpaste", "Crest"),
    "banquet": ("Banquet Pot Pies", "Banquet"),
    "snack pack": ("Snack Pack Pudding", "Snack Pack"),
    "chef boyardee": ("Chef Boyardee Canned Pasta", "Chef Boyardee"),
    "ragu": ("Ragu Pasta Sauce", "Ragu"),
}

# Derived from COLLAGE_5_FOR_5_MAP so the staple list cannot drift from its map.
STAPLES_5_FOR_5: Tuple[str, ...] = tuple(k.split("'")[0] for k in COLLAGE_5_FOR_5_MAP)

# Commodity fresh-meat store brands sourced from STORE_BRANDS (+ common circular alias).
_TOM_THUMB_MEAT_PREFIXES = tuple(b for b in STORE_BRANDS if b in ("Signature SELECT", "Signature Farms"))
_FRESH_MEAT_STORE_BRANDS = frozenset(
    b for b in STORE_BRANDS if b in ("Signature SELECT", "Signature Farms", "Our Brand", "Giant")
) | {"Giant Brand"}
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
# (any_required_terms, all_required_terms, forbidden_terms, canonical_name)
_PORK_CUT_RULES: Tuple[Tuple[Tuple[str, ...], Tuple[str, ...], Tuple[str, ...], str], ...] = (
    (("pork loin chop", "pork loin chops", "assorted pork loin"), (), (), "Pork Loin Chops"),
    (("pork chop", "pork chops"), (), (), "Pork Chops"),
    (("pork loin",), (), ("chop", "chops"), "Boneless Half Pork Loin"),
    (("pork butt", "pork shoulder roast", "pork picnic shoulder"), (), (), "Fresh Pork Butt Roast"),
    (("pork tenderloin",), (), ("seasoning", "sauce"), "Fresh Pork Tenderloin"),
    ((), ("st. louis", "rib"), (), "St. Louis Style Pork Ribs"),
    ((), ("baby back", "rib"), (), "Pork Baby Back Ribs"),
    (("spare rib", "sparerib"), (), (), "Pork Spare Ribs"),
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

_BERRY_PROCESSED_GUARD = (
    "tea", "ice cream", "mix", "brownie", "candy", "chocolate", "gummies", "water", "bar",
)
_BERRY_NAMES = ("raspberries", "blackberries", "blueberries", "strawberries")
_BERRY_CONTAINER_SPECS: Tuple[Tuple[str, float, str], ...] = (
    ("6 oz", 6.0, "oz"),
    ("12 oz", 12.0, "oz"),
    ("1 lb", 1.0, "lb"),
    ("2 lb", 2.0, "lb"),
    ("pint", 1.0, "pt"),
)

NON_SHELL_EGG_PATTERN = re.compile(
    r"\b(white|whites|salad|bites|liquid|noodles?|rolls?|waffles?|omelets?|quiche|deli|sub|sandwich|sandwiches|wrap|wraps|potato\s+salad|pasta\s+salad|food\s+color|dye|pickled|frittatas?|loaf|dog\s+food|cat\s+food|pet|treats?|skillet|bowl|creamer|butter)\b",
    re.IGNORECASE,
)
EGG_SIZE_GRADE_PATTERN = re.compile(r"\b(large|extra\s+large|jumbo|medium)\b", re.IGNORECASE)

_PER_LB_PRICE_RE = re.compile(
    r"(?:\blb\s+member\s+price\b|/\s*lb\b|\bper\s+lb\b|\bsold\s+by\s+the\s+lb\b|\bsold\s+by\s+the\s+pound\b)",
    re.IGNORECASE,
)
_PER_LB_FALLBACK_RE = re.compile(
    r"(?:per\s+lb|sold\s+by\s+the\s+lb|/\s*lb|\$?\d+(?:\.\d+)?\s*/?\s*lb\b|lb\s+member\s+price)",
    re.IGNORECASE,
)
_FRESH_PROTEIN_TERMS = (
    "chicken", "beef", "pork", "turkey", "salmon", "tilapia", "cod", "catfish", "fillet", "shrimp",
)
_FRESH_MEAT_CUT_QUALIFIERS = (
    "boneless", "skinless", "bone-in", "fresh", "whole", "center cut",
    "loin chop", "pork chop", "ribeye", "sirloin", "t-bone", "filet mignon",
    "flank steak", "drumsticks", "tenders", "cutlets", "roast", "steak",
    "chuck", "round", "ribs", "short rib", "brisket",
)


# ---------------------------------------------------------------------------
# Rule applicators
# ---------------------------------------------------------------------------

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

    for any_req, all_req, forbidden, std_name in _PORK_CUT_RULES:
        if any_req and not any(k in c_clean_lower for k in any_req):
            continue
        if all_req and not all(k in c_clean_lower for k in all_req):
            continue
        if forbidden and any(k in c_clean_lower for k in forbidden):
            continue
        return std_name, brand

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


def apply_berry_standardization(
    canonical: str,
    brand: Optional[str],
) -> Tuple[str, Optional[str]]:
    """
    Standardize fresh supermarket berries (Raspberries, Blackberries, Blueberries, Strawberries).
    Unifies standard produce clamshell sizes (6 oz for raspberries/blackberries, 1 lb for strawberries).
    """
    c_lower = canonical.lower()
    if any(k in c_lower for k in _BERRY_PROCESSED_GUARD):
        return canonical, brand

    if "raspberr" in c_lower and not any(k in c_lower for k in ("black raspberr", "blue raspberr")):
        if "heart" in c_lower:
            return "Driscoll's Heart Shaped Raspberries 8 oz", "Driscoll's"
        return ("Raspberries 12 oz" if "12 oz" in c_lower else "Raspberries 6 oz"), None

    if "blackberr" in c_lower:
        return ("Blackberries 12 oz" if "12 oz" in c_lower else "Blackberries 6 oz"), None

    if "blueberr" in c_lower:
        if "pint" in c_lower:
            return "Blueberries Pint", None
        return ("Organic Blueberries 6 oz" if "organic" in c_lower else "Blueberries 6 oz"), None

    if "strawberr" in c_lower:
        return ("Strawberries 2 lb" if "2 lb" in c_lower else "Strawberries 1 lb"), None

    return canonical, brand


def apply_seasoning_standardization(canonical: str) -> str:
    """Standardize seasoning and mix packet names by stripping minor weight ranges."""
    if any(k in canonical.lower() for k in SEASONING_KEYWORDS):
        return UNIT_PATTERN.sub("", canonical).strip(" ,.-")
    return canonical


def apply_egg_standardization(
    canonical: str,
    brand: Optional[str],
    size: Optional[float],
    unit: Optional[str],
    unit_price: Optional[float],
    item_price: Optional[float],
) -> Tuple[str, Optional[str], Optional[float], Optional[str], Optional[float]]:
    """
    Standardize shell egg products across all brands.
    - Normalizes 'Brand Eggs' -> 'Brand Large Eggs' when size grade is omitted.
    - Infers standard 1-dozen (12 ct) carton size when count is omitted in weekly circulars.
    - Excludes non-shell egg items (noodles, rolls, bites, salad, liquid whites).
    """
    if unit in ("oz", "lb", "ml", "ltr", "gal", "qt", "pt"):
        return canonical, brand, size, unit, unit_price

    if re.search(r"\b(?<!['’])eggs?\b(?!['’])", canonical, re.IGNORECASE) and not NON_SHELL_EGG_PATTERN.search(canonical):
        if (brand == "Lucerne" or "lucerne" in canonical.lower()) and not canonical.lower().startswith("lucerne"):
            canonical = f"Lucerne {canonical}"
            brand = "Lucerne"

        if not EGG_SIZE_GRADE_PATTERN.search(canonical):
            canonical = re.sub(r"\b(?<!['’])eggs?\b(?!['’])", "Large Eggs", canonical, flags=re.IGNORECASE)

        if size is None and not re.search(r"\b\d+\s*ct\b", canonical, re.IGNORECASE):
            size = 12.0
            unit = "ct"
            canonical = f"{canonical} 12 ct"
            unit_price = _recalc_unit_price(item_price, size) or unit_price

    return canonical, brand, size, unit, unit_price


# Multi-pack total weight conversion: (keyword, pack_count, total_size, target_unit)
_MULTIPACK_UNIT_WEIGHTS: Tuple[Tuple[str, float, float, str], ...] = (
    ("cream cheese", 2.0, 16.0, "oz"),
)

# Commodity brand+head-noun collapsing: (brand_token, head_noun, canonical_brand, canonical_name)
_STAPLE_BRAND_HEAD_NOUNS: Tuple[Tuple[str, str, str, str], ...] = (
    ("value corner", "milk", "Value Corner", "Value Corner Milk"),
    ("challenge", "butter", "Challenge", "Challenge Butter"),
)

# Strictly quarantined proprietary store promo nicknames that cannot be derived from text.
# Do NOT add brand spelling aliases (use vocabulary.BRAND_ALIASES), default pack sizes,
# or multi-item expander fixes here.
_PROPRIETARY_PROMO_OVERRIDES: Tuple[Tuple[Pattern[str], str, str, float, str], ...] = (
    (re.compile(r"\bcheap\s+chicken\b", re.IGNORECASE), "Cheap Chicken Monday 8 Piece Dark Meat", "Signature Cafe", 8.0, "ct"),
)


def _apply_brand_aliases(canonical: str, brand: Optional[str]) -> Tuple[str, Optional[str]]:
    """Normalize truncated/alternate brand spellings and complete bare brand names."""
    if brand in BRAND_ALIASES:
        brand = BRAND_ALIASES[brand]

    # Match full canonical names that are just a bare brand (or alias of one)
    c_strip = canonical.strip()
    for alias, canon_brand in BRAND_ALIASES.items():
        if re.search(rf"^{re.escape(alias)}(?:\s+{re.escape(canon_brand.replace(alias, '').strip())})?$", c_strip, re.IGNORECASE):
            brand = canon_brand
            suffix = BARE_BRAND_HEAD_NOUNS.get(canon_brand)
            canonical = f"{canon_brand} {suffix}" if suffix else canon_brand
            return canonical, brand
        if re.search(rf"\b{re.escape(canon_brand)}\b", c_strip, re.IGNORECASE):
            brand = canon_brand

    for canon_brand, head_noun in BARE_BRAND_HEAD_NOUNS.items():
        if re.search(rf"^{re.escape(canon_brand)}(?:\s+{re.escape(head_noun)})?$", c_strip, re.IGNORECASE):
            return f"{canon_brand} {head_noun}", canon_brand

    return canonical, brand


def _apply_cream_form_disambiguation(canonical: str, size: Optional[float], unit: Optional[str]) -> str:
    """Distinguish liquid carton whipping cream from aerosol/topping whipped cream by size/unit."""
    c_lower = canonical.lower()
    if "whipping cream" not in c_lower and "whipped cream" not in c_lower:
        return canonical

    is_liquid_cream = bool(
        re.search(r"\b(?:16|32|quart|qt|pint|pt|half\s*gallon|gallon)\b", canonical, re.IGNORECASE)
        or size in (16.0, 32.0)
        or unit in ("pt", "pint", "qt", "quart")
    )
    if is_liquid_cream:
        canonical = re.sub(r"\bwhipp(?:ed|ing)\s+cream\b", "Heavy Whipping Cream", canonical, flags=re.IGNORECASE)
        return re.sub(r"\bHeavy\s+Heavy\b", "Heavy", canonical, flags=re.IGNORECASE)
    if size in (6.5, 7.0, 13.0) or not size:
        return re.sub(r"\bwhipp(?:ed|ing)\s+cream\b", "Whipped Cream", canonical, flags=re.IGNORECASE)
    return canonical


def _apply_multipack_weight_resolution(
    canonical: str,
    size: Optional[float],
    unit: Optional[str],
    unit_price: Optional[float],
    item_price: Optional[float],
) -> Tuple[Optional[float], Optional[str], Optional[float]]:
    """Resolve multi-pack counts into total weight when the per-unit weight is standard."""
    c_lower = canonical.lower()
    for keyword, pack_count, total_size, target_unit in _MULTIPACK_UNIT_WEIGHTS:
        pack_token = f"{int(pack_count)} pack"
        pk_token = f"{int(pack_count)} pk"
        if keyword in c_lower and (unit in ("pk", "pack", "ct", "count") or pack_token in c_lower or pk_token in c_lower):
            if size == pack_count or (size is None and pack_token in c_lower):
                return total_size, target_unit, _recalc_unit_price(item_price, total_size) or unit_price
    return size, unit, unit_price


_ELLIPTICAL_HEAD_NOUN_RULES: Tuple[Tuple[re.Pattern, str], ...] = (
    # Circular drops "Rolls" after "Pillsbury Crescents"
    (re.compile(r"\bPillsbury\s+Crescents?\b(?!\s+(?:Rolls?|Dough|Dinner))", re.IGNORECASE), "Pillsbury Crescent Rolls"),
)


def _apply_default_pack_sizes(
    canonical: str,
    brand: Optional[str],
    size: Optional[float],
    unit: Optional[str],
    unit_price: Optional[float],
    item_price: Optional[float],
) -> Tuple[str, Optional[str], Optional[float], Optional[str], Optional[float]]:
    """Normalize standard retail pack sizes when circulars omit or vary slightly."""
    # Lucerne Cheese: unify standard 6-8 oz / 7 oz / 8 oz pack sizing
    if brand == "Lucerne" and "cheese" in canonical.lower():
        if not canonical.lower().startswith("lucerne"):
            canonical = f"Lucerne {canonical}"
        if re.search(r"\b(?:Shredded|Chunk|Sliced|Block\s+)?Cheese\s+(?:6-8|[78])\s*oz\b", canonical, re.IGNORECASE):
            canonical = re.sub(r"(?<!\d-)\b[78]\s*oz\b", "6-8 oz", canonical, flags=re.IGNORECASE)
            size, unit = 7.0, "oz"
            unit_price = _recalc_unit_price(item_price, size) or unit_price

    # Single-serve yogurt cups (4-6 oz -> 5.0 oz)
    if re.search(r"\b(Yoplait|Lucerne)\s+Yogurt\b", canonical, re.IGNORECASE) and not re.search(r"\b(?:32|24|4\s*pack|4\s*pk)\b", canonical, re.IGNORECASE):
        brand_name = "Yoplait" if "yoplait" in canonical.lower() else "Lucerne"
        brand = brand_name
        canonical = f"{brand_name} Yogurt 4-6 oz"
        size, unit = 5.0, "oz"
        unit_price = _recalc_unit_price(item_price, size) or unit_price

    return canonical, brand, size, unit, unit_price


def apply_brand_specific_rules(
    canonical: str,
    brand: Optional[str],
    size: Optional[float],
    unit: Optional[str],
    unit_price: Optional[float],
    item_price: Optional[float],
    item_brands: List[str],
    item_name: str,
) -> Tuple[str, Optional[str], Optional[float], Optional[str], Optional[float]]:
    """
    Apply general normalization passes (brand aliases, cream form, multi-pack weights,
    default pack sizes, staple collapsing) followed by strictly quarantined promo overrides.
    Returns (canonical, brand, size, unit, unit_price).
    """
    # 1. Commodity staple brand+head-noun collapsing
    c_lower = canonical.lower()
    b_lower = (brand or "").lower()
    for brand_token, head_noun, canon_brand, canon_name in _STAPLE_BRAND_HEAD_NOUNS:
        if (brand_token in b_lower or brand_token in c_lower) and head_noun in c_lower:
            canonical, brand = canon_name, canon_brand

    # 2. Brand alias & bare-brand head-noun completion (vocabulary.BRAND_ALIASES)
    canonical, brand = _apply_brand_aliases(canonical, brand)

    # 3. General product-form, multi-pack weight, and default retail pack-size passes
    canonical = _apply_cream_form_disambiguation(canonical, size, unit)
    size, unit, unit_price = _apply_multipack_weight_resolution(canonical, size, unit, unit_price, item_price)
    canonical, brand, size, unit, unit_price = _apply_default_pack_sizes(canonical, brand, size, unit, unit_price, item_price)

    # 4. Elliptical head-noun completion rules
    for pattern, replacement in _ELLIPTICAL_HEAD_NOUN_RULES:
        canonical = pattern.sub(replacement, canonical)

    # 5. Proprietary store promo nicknames (quarantined; avoid adding one-offs here)
    for pattern, canon_name, promo_brand, promo_size, promo_unit in _PROPRIETARY_PROMO_OVERRIDES:
        if pattern.search(canonical):
            canonical, brand, size, unit = canon_name, promo_brand, promo_size, promo_unit
            unit_price = _recalc_unit_price(item_price, promo_size) or unit_price

    return canonical, brand, size, unit, unit_price


def apply_deli_or_meat_per_lb_fallback(
    canonical: str,
    brand: Optional[str],
    size: Optional[float],
    unit: Optional[str],
    unit_price: Optional[float],
    item_price: Optional[float],
    full_item_text: str,
) -> Tuple[Optional[float], Optional[str], Optional[float]]:
    """Deli counter cheese & meat / fresh butcher meat sold by the pound fallback."""
    c_lower = canonical.lower()
    is_fresh_fish_meat = any(k in c_lower for k in ("catfish", "salmon", "tilapia", "cod", "fillet", "chicken", "beef", "pork", "steak", "roast", "loin chop", "turkey"))
    if is_fresh_fish_meat and not re.search(r"\b(?:portions?|patt(?:y|ies)|cakes?|skewers?|nuggets?)\b", canonical, re.IGNORECASE):
        if (unit == "ct" or (unit == "lb" and size and size > 1.0)) and _PER_LB_PRICE_RE.search(full_item_text):
            return 1.0, "lb", _recalc_unit_price(item_price, 1.0)

    if size is None:
        is_portion_or_unit = bool(re.search(r"\b(?:portions?|patt(?:y|ies)|cakes?|skewers?)\b", canonical, re.IGNORECASE))
        is_fresh_meat_cut = (
            not is_portion_or_unit
            and (
                any(k in c_lower for k in ("ground beef", "ground turkey", "whole turkey", "young turkey", "turkey breast"))
                or any(k in c_lower for k in _FRESH_MEAT_CUT_QUALIFIERS)
            )
            and any(k in c_lower for k in _FRESH_PROTEIN_TERMS)
        )
        is_raw_banana = bool(re.search(r"^(?:organic\s+)?bananas?$", canonical.strip(), re.IGNORECASE))
        if (
            brand in DELI_BRANDS
            or _PER_LB_FALLBACK_RE.search(full_item_text)
            or is_fresh_meat_cut
            or is_raw_banana
        ):
            return 1.0, "lb", _recalc_unit_price(item_price, 1.0)

        if any(k in c_lower for k in _BERRY_NAMES):
            for token, spec_size, spec_unit in _BERRY_CONTAINER_SPECS:
                if token in c_lower:
                    return spec_size, spec_unit, _recalc_unit_price(item_price, spec_size)

    return size, unit, unit_price
