"""
rules.py
Discrete domain rules and catalog canonicalization overrides for supermarket deals.
Separates domain transformations into declarative rule tables and shared helpers
backed by vocabulary.py rather than repeated procedural if/else chains.
"""

import re
from dataclasses import dataclass
from typing import Optional, Tuple, List, Dict, Pattern
from .meat_rules import (
    apply_beef_cut_standardization,
    apply_ground_meat_standardization,
    apply_pork_cut_standardization,
    apply_poultry_cut_standardization,
    apply_store_brand_meat_stripping,
)
from .vocabulary import (
    BARE_BRAND_HEAD_NOUNS,
    BRAND_ALIASES,
    DELI_BRANDS,
    FRESH_PROTEIN_TERMS,
    SEASONING_KEYWORDS,
)
from .units import PER_LB_PRICE_RE, UNIT_PATTERN, recalc_unit_price as _recalc_unit_price

__all__ = [
    "COLLAGE_5_FOR_5_MAP",
    "DEFAULT_PACK_SIZE_RULES",
    "EGG_SIZE_GRADE_PATTERN",
    "NON_SHELL_EGG_PATTERN",
    "STAPLES_5_FOR_5",
    "apply_beef_cut_standardization",
    "apply_berry_standardization",
    "apply_brand_specific_rules",
    "apply_deli_or_meat_per_lb_fallback",
    "apply_egg_standardization",
    "apply_ground_meat_standardization",
    "apply_pork_cut_standardization",
    "apply_poultry_cut_standardization",
    "apply_seasoning_standardization",
    "apply_store_brand_meat_stripping",
]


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

_FRESH_MEAT_CUT_QUALIFIERS = (
    "boneless", "skinless", "bone-in", "fresh", "whole", "center cut",
    "loin chop", "pork chop", "ribeye", "sirloin", "t-bone", "filet mignon",
    "flank steak", "drumsticks", "tenders", "cutlets", "roast", "steak",
    "chuck", "round", "ribs", "short rib", "brisket",
)


# ---------------------------------------------------------------------------
# Rule applicators
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class _BerryVariantRule:
    token: str
    canonical_name: str
    canonical_brand: Optional[str] = None


@dataclass(frozen=True)
class _BerryStandardizationRule:
    stem: str
    default_name: str
    excluded: Tuple[str, ...] = ()
    variants: Tuple[_BerryVariantRule, ...] = ()


# Declarative berry standardization table
_BERRY_STANDARDIZATION_RULES: Tuple[_BerryStandardizationRule, ...] = (
    _BerryStandardizationRule(
        stem="raspberr",
        excluded=("black raspberr", "blue raspberr"),
        variants=(
            _BerryVariantRule("heart", "Driscoll's Heart Shaped Raspberries 8 oz", "Driscoll's"),
            _BerryVariantRule("12 oz", "Raspberries 12 oz"),
        ),
        default_name="Raspberries 6 oz",
    ),
    _BerryStandardizationRule(
        stem="blackberr",
        variants=(_BerryVariantRule("12 oz", "Blackberries 12 oz"),),
        default_name="Blackberries 6 oz",
    ),
    _BerryStandardizationRule(
        stem="blueberr",
        variants=(
            _BerryVariantRule("pint", "Blueberries Pint"),
            _BerryVariantRule("organic", "Organic Blueberries 6 oz"),
        ),
        default_name="Blueberries 6 oz",
    ),
    _BerryStandardizationRule(
        stem="strawberr",
        variants=(_BerryVariantRule("2 lb", "Strawberries 2 lb"),),
        default_name="Strawberries 1 lb",
    ),
)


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

    for rule in _BERRY_STANDARDIZATION_RULES:
        if rule.stem not in c_lower or any(ex in c_lower for ex in rule.excluded):
            continue
        for variant in rule.variants:
            if variant.token in c_lower:
                return variant.canonical_name, variant.canonical_brand
        return rule.default_name, None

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

@dataclass(frozen=True)
class _ProprietaryPromoOverride:
    """Strictly quarantined proprietary store promo nickname override."""

    pattern: Pattern[str]
    canonical_name: str
    brand: str
    size: float
    unit: str


# Strictly quarantined proprietary store promo nicknames that cannot be derived from text.
# Do NOT add brand spelling aliases (use vocabulary.BRAND_ALIASES), default pack sizes,
# or multi-item expander fixes here.
_PROPRIETARY_PROMO_OVERRIDES: Tuple[_ProprietaryPromoOverride, ...] = (
    _ProprietaryPromoOverride(
        pattern=re.compile(r"\bcheap\s+chicken\b", re.IGNORECASE),
        canonical_name="Cheap Chicken Monday 8 Piece Dark Meat",
        brand="Signature Cafe",
        size=8.0,
        unit="ct",
    ),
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


@dataclass(frozen=True)
class _DefaultPackSizeRule:
    """Declarative rule normalizing standard retail pack sizes when circulars vary slightly."""

    brands: Tuple[str, ...]
    size: float
    unit: str
    label: str
    match_re: Pattern[str]
    required_keyword: Optional[str] = None
    ensure_brand_prefix: bool = False
    exclude_re: Optional[Pattern[str]] = None
    rewrite_re: Optional[Pattern[str]] = None
    name_template: Optional[str] = None


DEFAULT_PACK_SIZE_RULES: Tuple[_DefaultPackSizeRule, ...] = (
    _DefaultPackSizeRule(
        brands=("Lucerne",),
        size=7.0,
        unit="oz",
        label="6-8 oz",
        required_keyword="cheese",
        ensure_brand_prefix=True,
        match_re=re.compile(r"\b(?:Shredded|Chunk|Sliced|Block\s+)?Cheese\s+(?:6-8|[78])\s*oz\b", re.IGNORECASE),
        rewrite_re=re.compile(r"(?<!\d-)\b[78]\s*oz\b", re.IGNORECASE),
    ),
    _DefaultPackSizeRule(
        brands=("Yoplait", "Lucerne"),
        size=5.0,
        unit="oz",
        label="4-6 oz",
        match_re=re.compile(r"\b(Yoplait|Lucerne)\s+Yogurt\b", re.IGNORECASE),
        exclude_re=re.compile(r"\b(?:32|24|4\s*pack|4\s*pk)\b", re.IGNORECASE),
        name_template="{brand} Yogurt {label}",
    ),
)


def _apply_default_pack_sizes(
    canonical: str,
    brand: Optional[str],
    size: Optional[float],
    unit: Optional[str],
    unit_price: Optional[float],
    item_price: Optional[float],
) -> Tuple[str, Optional[str], Optional[float], Optional[str], Optional[float]]:
    """Normalize standard retail pack sizes via declarative DEFAULT_PACK_SIZE_RULES."""
    c_lower = canonical.lower()
    for rule in DEFAULT_PACK_SIZE_RULES:
        if rule.exclude_re and rule.exclude_re.search(canonical):
            continue
        if rule.required_keyword and (brand not in rule.brands or rule.required_keyword not in c_lower):
            continue
        if rule.ensure_brand_prefix and brand in rule.brands and not c_lower.startswith(brand.lower()):
            canonical = f"{brand} {canonical}"
            c_lower = canonical.lower()
        if not rule.match_re.search(canonical):
            continue
        if rule.name_template:
            brand = next((b for b in rule.brands if b.lower() in c_lower), rule.brands[0])
            canonical = rule.name_template.format(brand=brand, label=rule.label)
        elif rule.rewrite_re:
            canonical = rule.rewrite_re.sub(rule.label, canonical)
        c_lower = canonical.lower()
        size, unit = rule.size, rule.unit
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
    for override in _PROPRIETARY_PROMO_OVERRIDES:
        if override.pattern.search(canonical):
            canonical = override.canonical_name
            brand = override.brand
            size = override.size
            unit = override.unit
            unit_price = _recalc_unit_price(item_price, override.size) or unit_price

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
    is_fresh_fish_meat = any(k in c_lower for k in FRESH_PROTEIN_TERMS)
    if is_fresh_fish_meat and not re.search(r"\b(?:portions?|patt(?:y|ies)|cakes?|skewers?|nuggets?)\b", canonical, re.IGNORECASE):
        if (unit == "ct" or (unit == "lb" and size and size > 1.0)) and PER_LB_PRICE_RE.search(full_item_text):
            return 1.0, "lb", _recalc_unit_price(item_price, 1.0)

    if size is None:
        is_portion_or_unit = bool(re.search(r"\b(?:portions?|patt(?:y|ies)|cakes?|skewers?)\b", canonical, re.IGNORECASE))
        is_fresh_meat_cut = (
            not is_portion_or_unit
            and (
                any(k in c_lower for k in ("ground beef", "ground turkey", "whole turkey", "young turkey", "turkey breast"))
                or any(k in c_lower for k in _FRESH_MEAT_CUT_QUALIFIERS)
            )
            and any(k in c_lower for k in FRESH_PROTEIN_TERMS)
        )
        is_raw_banana = bool(re.search(r"^(?:organic\s+)?bananas?$", canonical.strip(), re.IGNORECASE))
        if (
            brand in DELI_BRANDS
            or PER_LB_PRICE_RE.search(full_item_text)
            or is_fresh_meat_cut
            or is_raw_banana
        ):
            return 1.0, "lb", _recalc_unit_price(item_price, 1.0)

        if any(k in c_lower for k in _BERRY_NAMES):
            for token, spec_size, spec_unit in _BERRY_CONTAINER_SPECS:
                if token in c_lower:
                    return spec_size, spec_unit, _recalc_unit_price(item_price, spec_size)

    return size, unit, unit_price
