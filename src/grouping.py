"""
Circular ad grouping and multi-item promotion aggregation for weekly deals.
"""

from collections import defaultdict
from dataclasses import dataclass, field
import re
from typing import Any, Dict, List, Optional

from contracts.badges import BadgeKey
from contracts.promo_types import (
    NON_SPLITTABLE_PROMO_PHRASES,
    NON_STANDALONE_PROMO_TYPES,
    PromoType,
)
from .normalizer.cleaner import build_store_brand_prefix_re, is_generic_placeholder

_STORE_BRAND_PREFIX_RE = build_store_brand_prefix_re(require_whitespace=False)


@dataclass
class GroupedDeal:
    group_id: str
    title: str
    items: List[Any]
    representative: Any
    badge: str
    page_number: int
    pages: List[int]
    is_front_page: bool
    min_price: Optional[float]
    max_price: Optional[float]
    min_unit_price: Optional[float]
    max_unit_price: Optional[float]
    unit_type: Optional[str]
    varieties: List[str]
    category: Optional[str] = None
    brands: List[str] = field(default_factory=list)


COMMODITY_CLUSTERS = [
    ("chicken", "pork", "beef", "turkey", "lamb", "salmon", "tilapia", "shrimp", "cod", "tuna", "seafood"),
    ("roast", "steak", "rib", "ribs", "chop", "chops", "cutlet", "breast", "breasts", "wings", "tenders", "ground", "loin", "sirloin"),
    ("apple", "apples", "orange", "oranges", "pomegranate", "pomegranates", "banana", "bananas", "berry", "berries", "grape", "grapes", "potato", "potatoes", "onion", "onions", "avocado", "avocados", "tomato", "tomatoes"),
    ("soup", "pasta", "sauce", "pizza", "bacon", "frank", "franks", "hot dog", "hot dogs", "lunchmeat", "meatball", "meatballs", "sausage", "sausages"),
    ("deodorant", "haircare", "shampoo", "body wash", "soap", "lotion"),
    ("mop", "mops", "broom", "brooms", "brush", "brushes"),
    ("paper towel", "paper towels", "facial tissue", "bath tissue", "napkin", "napkins", "scrubber", "spray bottle"),
    ("bread", "donut", "donuts", "bagel", "bagels", "muffin", "muffins", "bun", "buns"),
    ("pie", "pies", "cake", "cakes", "cheesecake", "cheesecakes", "brownie", "brownies", "cookie", "cookies"),
    ("chip", "chips", "pretzel", "pretzels", "cracker", "crackers", "popcorn", "dip"),
    ("toothpaste", "mouthwash", "floss", "toothbrush"),
    ("condensed milk", "cornbread", "pancake", "waffle", "syrup"),
    ("beer", "cider", "wine", "spirits", "liquor", "whiskey", "vodka"),
]


def _get_item_attr(item: Any, attr: str, default: Any = None) -> Any:
    """Helper to access attribute from either an object or a dict."""
    if isinstance(item, dict):
        return item.get(attr, default)
    return getattr(item, attr, default)


# Declarative multi-brand / specialty group title overrides (quarantined in one place).
# Keep grouping-only heuristics here; add shared store/national brands to normalizer/vocabulary.py.
_GROUP_TITLE_OVERRIDES = (
    ({"Duncan Hines", "PAM"}, "Duncan Hines & PAM • Cake Mixes, Frosting & Baking Spray"),
    ({"CareOne", "Nature's Promise"}, "Nature's Promise & CareOne • Vitamins & Supplements"),
    ({"Martin's Snacks", "Nature's Own"}, "Martin's Snacks & Nature's Own • Chips, Popcorn & Bread"),
)
_CHIP_BRAND_OVERRIDES = {"Cape Cod", "Snyder's of Hanover", "Late July", "Utz", "Herr's"}
_SEAFOOD_BRANDS = {"Fresh Seafood", "Hannaford"}
_HOLIDAY_TURKEY_TITLE = "Giant Holiday Free Turkey (up to 20 lbs) or Stouffer's / Tofurky Roast"
_HOLIDAY_TURKEY_KEYWORDS = ("turkey", "tofurky", "stouffer")


def _is_holiday_turkey_points(promo_detail: str, name: str = "") -> bool:
    """Return True when a deal belongs to the 400 Choice points holiday turkey promo."""
    p = (promo_detail or "").lower()
    n = (name or "").lower()
    return "400 choice" in p and any(k in p or k in n for k in _HOLIDAY_TURKEY_KEYWORDS)


def get_group_key(deal: Any) -> str:
    """Generate a stable group key to aggregate circular varieties into promotion families."""
    promo_detail = (_get_item_attr(deal, "promo_detail") or "").strip().lower()
    promo_type = _get_item_attr(deal, "promo_type", "standard") or "standard"
    name = _get_item_attr(deal, "canonical_name") or _get_item_attr(deal, "name") or ""
    page = _get_item_attr(deal, "page_number") or _get_item_attr(deal, "page") or 1

    # Weekly Meal Deal bundle check (canonical PromoType.MEAL_DEAL only; historical rows backfilled)
    if promo_type == PromoType.MEAL_DEAL.value:
        return f"meal_deal_p{page}"

    # Holiday points turkey promotion check (groups Turkey and Stouffer's/Tofurky voucher)
    if _is_holiday_turkey_points(promo_detail, name):
        return f"holiday_turkey_points_p{page}"

    ad_id = _get_item_attr(deal, "ad_id")
    if ad_id:
        return f"ad_{ad_id}"

    raw_id = str(_get_item_attr(deal, "raw_deal_id") or "")
    if len(raw_id) >= 11:
        return f"ad_{raw_id[:10]}"
    if raw_id and raw_id != "0":
        return f"raw_{raw_id}"

    ad_title = (_get_item_attr(deal, "ad_title") or "").strip()
    if ad_title and not is_generic_placeholder(ad_title):
        clean_ad = re.sub(r"[^a-z0-9]", "", ad_title.lower())[:30]
        return f"adtitle_p{page}_{clean_ad}"

    brand = (_get_item_attr(deal, "brand") or "").strip().lower()
    if promo_detail and promo_detail not in ("standard", "(none)"):
        clean_p = re.sub(r"[^a-z0-9]", "", promo_detail)[:25]
        return f"promo_p{page}_{promo_type}_{clean_p}_{brand}"

    deal_id = _get_item_attr(deal, "deal_id")
    return f"deal_{deal_id}"


def clean_flyer_raw_title(title: str) -> str:
    """Clean flyer raw headline, stripping encoding artifacts, trademark symbols, and trailing promo/price tags."""
    if not title:
        return ""
    t = title.replace("\ufffd", "").replace("®", "").replace("™", "").strip()
    t = re.sub(r"\s+", " ", t)
    # Strip promo / price trailers like "- $3.99 /ea." or "- SAVE $15..." or "- $7.99 DIGITAL COUPON"
    t = re.sub(r"\s*-\s*(\$\d+(\.\d{2})?|\d+/\s*\$\d+|SAVE\s+\$\d+|DIGITAL\s+COUPON).*$", "", t, flags=re.I).strip()
    # Strip store brand prefixes on fresh meat & produce (sourced from vocabulary.FRESH_MEAT_STORE_BRANDS)
    t = _STORE_BRAND_PREFIX_RE.sub("", t).strip()
    # Strip value pack prefix
    t = re.sub(r"\bValue\s+Pack\s+", "", t, flags=re.I).strip()
    # Condense verbose poultry descriptions
    t = re.sub(r"\bBoneless\s+Skinless\s+Chicken\s+Breasts\b", "Chicken Breasts", t, flags=re.I)
    return t


_GROUP_TITLE_KEYWORDS = (
    "Salad Blends or Kits", "Salad Kits", "Salad Blends", "Salad Kit", "Salad",
    "Soda", "Potato Chips", "Tortilla Chips", "Chips", "Cookies", "Cereal",
    "Sausage", "Bratwurst", "Brats", "Shampoo", "Lotion", "Bread", "Dressing",
    "Broth", "Crackers", "Water", "Tea", "Juice", "Vitamins", "Candy", "Dip",
    "Pasta", "Rice", "Ice Cream", "Coffee", "Cheese", "Spices", "Yogurt",
    "Snacks", "Sauce", "Chicken", "Beef", "Pork", "Fish", "Seafood", "Bacon",
)
_GROUP_TITLE_PACKAGES = ("12 pk", "6 pk", "8 pk", "15 ct", "Family Size", "Party Size", "1 Liter", "2 Liter")
_IGNORED_SEGMENT_WORDS = frozenset(
    ("select", "varieties", "assorted", "signature", "farms", "brand", "and", "the", "with")
)
_SMALL_TITLE_WORDS = frozenset(("or", "and", "in", "of", "with", "a", "an", "the"))


def _segment_matches_items(seg_text: str, all_names_text: str) -> bool:
    s_lower = seg_text.lower()
    words = [
        w for w in re.findall(r"[a-z]+", s_lower)
        if len(w) >= 3 and w not in _IGNORED_SEGMENT_WORDS
    ]
    if not any(w in all_names_text for w in words):
        return False
    for cluster in COMMODITY_CLUSTERS:
        segment_commodities = {kw for kw in cluster if re.search(r"\b" + re.escape(kw) + r"\b", s_lower)}
        if segment_commodities and not any(
            re.search(r"\b" + re.escape(kw) + r"\b", all_names_text) for kw in segment_commodities
        ):
            return False
    return True


def _resolve_shared_raw_title(items: List[Any], names: List[str]):
    """Return (concise_headline, raw_shared_title) if all items share one raw flyer headline."""
    raw_titles = {
        clean_flyer_raw_title(_get_item_attr(it, "raw_title") or "")
        for it in items
        if (_get_item_attr(it, "raw_title") or "").strip()
    }
    raw_titles.discard("")
    shared_raw = next(iter(raw_titles)) if len(raw_titles) == 1 else None
    if not shared_raw:
        return None, None

    all_names_text = " ".join(names).lower()
    if " or " in shared_raw.lower() or "," in shared_raw:
        segments = [s.strip(" ,") for s in re.split(r"\s+or\s+", shared_raw) if s.strip(" ,")]
        matched_segments = []
        for s in segments:
            if "," in s:
                kept = [p.strip() for p in s.split(",") if p.strip() and _segment_matches_items(p.strip(), all_names_text)]
                if kept:
                    matched_segments.append(", ".join(kept))
            elif _segment_matches_items(s, all_names_text):
                matched_segments.append(s)
        if matched_segments:
            shared_raw = " or ".join(matched_segments)

    if (
        len(shared_raw) <= 120
        and shared_raw.count(",") <= 5
        and not is_generic_placeholder(shared_raw)
        and not re.match(r"^(?:select|assorted|various|mix\s*&\s*match)\b", shared_raw, re.I)
    ):
        words = shared_raw.split()
        if sum(1 for w in words if w.isupper()) >= 2 and all(
            w.isupper() or w.lower() in (_SMALL_TITLE_WORDS | {"pc", "pk"}) for w in words
        ):
            shared_raw = " ".join(
                w.lower() if w.lower() in _SMALL_TITLE_WORDS else w.capitalize() for w in words
            )
        return shared_raw, shared_raw
    return None, shared_raw


def _match_specialty_group_title(items: List[Any], brand_set: set, names: List[str]) -> Optional[str]:
    """Match holiday turkey, declarative brand overrides, floral, chip, or seafood titles."""
    if any("holiday_turkey_points" in get_group_key(it) for it in items):
        return _HOLIDAY_TURKEY_TITLE
    for required_brands, title_override in _GROUP_TITLE_OVERRIDES:
        if required_brands.issubset(brand_set):
            return title_override
    if "Floral" in brand_set or any(re.search(r"carnation|mum", n, re.I) for n in names):
        return "Floral • Carnations & Mums (Colors May Vary)"
    if (brand_set & _CHIP_BRAND_OVERRIDES) and any(
        re.search(r"potato chips|tortilla chips|pretzels", n, re.I) for n in names
    ):
        return "Potato Chips, Pretzels & Tortilla Chips"

    if "Cape Cod" in brand_set or any(
        re.search(r"\b(?:chips?|pretzels?|snacks?|crackers?|cookies?|candy)\b", n, re.I) for n in names
    ):
        return None
    has_seafood_term = bool(brand_set & _SEAFOOD_BRANDS) or any(
        re.search(
            r"\b(?:fish|seafood|salmon|shrimp|tilapia|swordfish|tuna|haddock|swai|whiting|flounder)\b|(?<!cape\s)\bcod\b",
            n,
            re.I,
        )
        for n in names
    )
    has_non_meat_fillet = any(re.search(r"\b(?:fillet|filet)s?\b", n, re.I) for n in names) and not any(
        re.search(r"pork|beef|chicken|turkey|steak|chop|loin|chip|pretzel|snack", n, re.I) for n in names
    )
    if has_seafood_term or has_non_meat_fillet:
        return "Fresh & Frozen Seafood Fillets"
    return None


def _format_fallback_group_title(
    items: List[Any], brands: List[str], names: List[str], shared_raw: Optional[str]
) -> str:
    """Format group title from shared keywords, brands, package size, or category."""
    matched_kw = next((kw for kw in _GROUP_TITLE_KEYWORDS if all(kw.lower() in n.lower() for n in names)), None)
    pkg = next((f" ({p})" for p in _GROUP_TITLE_PACKAGES if all(p.lower() in n.lower() for n in names)), "")

    if matched_kw:
        if len(brands) == 1:
            return f"{brands[0]} {matched_kw}{pkg}"
        if len(brands) <= 3:
            return f"{', '.join(brands)} • {matched_kw}{pkg}"
        return f"{brands[0]}, {brands[1]} & more • {matched_kw}{pkg}"

    if len(brands) == 1:
        return f"{brands[0]} Assorted Varieties{pkg} ({len(items)} Items)"
    if 2 <= len(brands) <= 3:
        return f"{', '.join(brands)} Selection{pkg} ({len(items)} Items)"
    if len(brands) > 3:
        return f"{brands[0]}, {brands[1]} & more{pkg} ({len(items)} Items)"
    if shared_raw:
        clean_raw = shared_raw[:60].rsplit(" ", 1)[0].strip(" ,.-")
        return f"{clean_raw}{pkg} ({len(items)} Varieties)"
    cats = sorted({_get_item_attr(it, "category") for it in items if _get_item_attr(it, "category")})
    if len(cats) == 1:
        return f"Assorted {cats[0]}{pkg} ({len(items)} Items)"
    return f"Assorted Selection{pkg} ({len(items)} Items)"


def synthesize_group_title(items: List[Any]) -> str:
    """Synthesize a canonical ad promotion title from a group of circular items."""
    if not items:
        return "Unknown Deal"

    for it in items:
        ad_t = (_get_item_attr(it, "ad_title") or "").strip()
        if ad_t and not is_generic_placeholder(ad_t):
            return ad_t

    if len(items) == 1:
        return _get_item_attr(items[0], "canonical_name") or _get_item_attr(items[0], "name") or "Deal Item"

    if any(_get_item_attr(it, "promo_type") == PromoType.MEAL_DEAL.value for it in items):
        return "Weekly Meal Deal"

    names = [_get_item_attr(it, "canonical_name") or _get_item_attr(it, "name") or "" for it in items]
    concise_headline, shared_raw = _resolve_shared_raw_title(items, names)
    if concise_headline:
        return concise_headline

    brands = sorted({_get_item_attr(it, "brand") for it in items if _get_item_attr(it, "brand")})
    specialty = _match_specialty_group_title(items, set(brands), names)
    if specialty:
        return specialty

    return _format_fallback_group_title(items, brands, names, shared_raw)


def _deal_priority(it: Any) -> float:
    """Numerical priority score for selecting the representative deal for a group."""
    from .badges import get_badge_priority

    badge = (_get_item_attr(it, "badge") or "").upper()
    badge_priority = get_badge_priority(badge, default=20.0)
    if badge_priority < 2.0:
        return badge_priority
    if _get_item_attr(it, "is_category_best", False):
        return 1.5
    return badge_priority


def should_split_ad_group(items: List[Any]) -> bool:
    """
    Determine if a multi-item ad tile should be split into discrete deal cards in the digest.

    Rules:
    1. NEVER split true promotional bundles or qualifying groups:
       - BXGY / BOGO (e.g. Buy 1 Get 1 Free, Buy 2 Get 3 Free)
       - Multi-Buys / Mix & Match (e.g. "when you buy 4", "must buy 3", "5 for $5", "mix & match")
       - Bundles / Meal Deals
    2. NEVER split pure flavor or sub-cut varieties of the SAME brand and product line:
       - Items sharing the same brand and product category / commodity
         (e.g. Lucerne Shredded vs Chunk vs Sliced Cheese 8 oz, Yoplait Yogurt flavors,
          Huggies Diapers 106 ct styles, Campbell's Chunky Soup flavors).
    3. DO split multi-item promotions featuring distinct products or brands sold at standalone prices
       (e.g. Progresso Soup vs Barilla Pasta vs Prego Sauce at $0.97 each,
        Smithfield Bacon vs Nathan's Franks vs Carando Meatballs at $3.99 each,
        Ore Ida Potatoes vs Red Baron Pizza,
        Navel Oranges vs Granny Smith Apples vs Pomegranates,
        Chicken Breasts vs Pork Loin Chops).
    """
    if len(items) <= 1:
        return False

    # 1. Never split true promotional bundles (BXGY, BOGO, Multi-Buy, Mix & Match)
    for it in items:
        if "holiday_turkey_points" in get_group_key(it):
            return False
        ptype = (_get_item_attr(it, "promo_type", "standard") or "standard").lower()
        pdetail = (_get_item_attr(it, "promo_detail", "") or "").lower()
        rtitle = (_get_item_attr(it, "raw_title", "") or "").lower()

        if ptype in NON_STANDALONE_PROMO_TYPES:
            return False
        if (_get_item_attr(it, "qualifying_qty") or 1) > 1:
            return False
        if any(k in pdetail or k in rtitle for k in NON_SPLITTABLE_PROMO_PHRASES):
            return False

    # 2. Check for distinct brands
    raw_brands = [(_get_item_attr(it, "brand") or "").strip() for it in items]
    all_brands = {b.lower() for b in raw_brands if b}
    if len(all_brands) > 1:
        return True

    # 3. Check for distinct non-empty categories
    cats = {(_get_item_attr(it, "category") or "").strip().lower() for it in items}
    cats.discard("")
    if len(cats) > 1:
        return True

    # 4. Check for distinct commodities / product types in canonical names
    names = [(_get_item_attr(it, "canonical_name") or _get_item_attr(it, "name") or "").lower() for it in items]
    canonical_names = {n.strip() for n in names if n.strip()}
    if len(canonical_names) <= 1:
        return False

    for cluster in COMMODITY_CLUSTERS:
        matched = {kw for kw in cluster if any(re.search(r"\b" + re.escape(kw) + r"\b", n) for n in names)}
        if len(matched) > 1:
            return True

    # 5. Check if raw_title separates distinct products with " or "
    raw_title = (_get_item_attr(items[0], "raw_title") or "").strip()
    if " or " in raw_title.lower() or " | " in raw_title:
        words_per_item = [set(re.findall(r"[a-z]+", n)) - {"oz", "lb", "ct", "pk", "pack", "select", "varieties", "assorted"} for n in names]
        if len(words_per_item) >= 2:
            intersection = set.intersection(*words_per_item)
            if not intersection:
                return True

    # 6. Check different unit types (e.g. lb vs oz, or ct vs oz)
    units = {(_get_item_attr(it, "unit_type") or "").strip().lower() for it in items}
    units.discard("")
    if len(units) > 1:
        return True

    return False


def merge_meal_deal_sub_groups(groups_map: Dict[str, List[Any]]) -> None:
    """Merge redundant meal deal sub-ad tiles into their canonical meal_deal_ group in place."""
    meal_deal_groups = {k: v for k, v in groups_map.items() if k.startswith("meal_deal_")}
    if not meal_deal_groups:
        return
    to_delete = []
    for k, items in groups_map.items():
        if k.startswith("meal_deal_"):
            continue
        for md_items in meal_deal_groups.values():
            match_count = sum(
                1
                for it in items
                if any(
                    (_get_item_attr(m, "canonical_name") or _get_item_attr(m, "name"))
                    == (_get_item_attr(it, "canonical_name") or _get_item_attr(it, "name"))
                    for m in md_items
                )
            )
            if items and match_count >= min(3, len(items)) and (match_count / len(items)) >= 0.7:
                for it in items:
                    it_name = _get_item_attr(it, "canonical_name") or _get_item_attr(it, "name")
                    if not any(
                        (_get_item_attr(m, "canonical_name") or _get_item_attr(m, "name")) == it_name
                        for m in md_items
                    ):
                        md_items.append(it)
                to_delete.append(k)
                break
    for k in to_delete:
        del groups_map[k]


def resolve_meal_deal_anchor(items: List[Any]) -> Optional[Any]:
    """Select the anchor (main priced purchase) item for a meal-deal group."""
    if not items:
        return None
    priced_items = [
        it
        for it in items
        if (
            (_get_item_attr(it, "current_price") if _get_item_attr(it, "current_price") is not None else _get_item_attr(it, "price"))
            or 0.0
        )
        > 0
    ]
    if priced_items:
        return max(
            priced_items,
            key=lambda it: _get_item_attr(it, "current_price") if _get_item_attr(it, "current_price") is not None else _get_item_attr(it, "price") or 0.0,
        )
    return items[0]


def group_evaluations(evaluations: List[Any]) -> List[GroupedDeal]:
    """
    Group a list of DealEvaluation objects or deal dictionaries into consolidated
    circular ad promotion groups.
    """
    groups_map: Dict[str, List[Any]] = defaultdict(list)
    for e in evaluations:
        key = get_group_key(e)
        existing = groups_map[key]
        name = _get_item_attr(e, "canonical_name") or _get_item_attr(e, "name")
        price = _get_item_attr(e, "current_price") or _get_item_attr(e, "price") or 0.0
        # Deduplicate identical items within the same ad tile
        if not any(
            (_get_item_attr(it, "canonical_name") or _get_item_attr(it, "name")) == name
            and abs((_get_item_attr(it, "current_price") or _get_item_attr(it, "price") or 0.0) - price) < 0.01
            for it in existing
        ):
            existing.append(e)

    merge_meal_deal_sub_groups(groups_map)

    grouped_list: List[GroupedDeal] = []
    for k, items in groups_map.items():
        if should_split_ad_group(items):
            for idx, it in enumerate(items):
                cname = _get_item_attr(it, "canonical_name") or _get_item_attr(it, "name") or "Deal Item"
                price = (
                    _get_item_attr(it, "current_price")
                    if _get_item_attr(it, "current_price") is not None
                    else _get_item_attr(it, "price")
                )
                u_price = _get_item_attr(it, "unit_price")
                u_type = _get_item_attr(it, "unit_type")
                page = _get_item_attr(it, "page_number") or _get_item_attr(it, "page") or 1
                is_front = bool(_get_item_attr(it, "is_front_page"))
                badge = _get_item_attr(it, "badge") or BadgeKey.STANDARD_DEAL.value
                cat = _get_item_attr(it, "category")
                brand = _get_item_attr(it, "brand")

                grouped_list.append(
                    GroupedDeal(
                        group_id=f"{k}_{idx}",
                        title=cname,
                        items=[it],
                        representative=it,
                        badge=badge,
                        page_number=page,
                        pages=[page],
                        is_front_page=is_front,
                        min_price=price,
                        max_price=price,
                        min_unit_price=u_price,
                        max_unit_price=u_price,
                        unit_type=u_type,
                        varieties=[cname],
                        category=cat,
                        brands=[brand] if brand else [],
                    )
                )
            continue

        # Handle headline price for meal deal
        is_meal_deal = (
            k.startswith("meal_deal_")
            or any(_get_item_attr(it, "promo_type") == PromoType.MEAL_DEAL.value for it in items)
            or "holiday_turkey_points" in k
        )

        if not is_meal_deal:
            # Partition items by distinct price point so varieties with different prices don't merge into ranges
            price_buckets: Dict[Optional[float], List[Any]] = defaultdict(list)
            for it in items:
                p = (
                    _get_item_attr(it, "current_price")
                    if _get_item_attr(it, "current_price") is not None
                    else _get_item_attr(it, "price")
                )
                p_key = round(p, 2) if p is not None else None
                price_buckets[p_key].append(it)
        else:
            price_buckets = {None: items}

        for p_idx, (p_val, sub_items) in enumerate(price_buckets.items()):
            sub_k = (
                f"{k}_p{int(round(p_val * 100))}"
                if (len(price_buckets) > 1 and p_val is not None)
                else (f"{k}_{p_idx}" if len(price_buckets) > 1 else k)
            )
            title = synthesize_group_title(sub_items)

            # Prices
            prices = [
                _get_item_attr(it, "current_price")
                if _get_item_attr(it, "current_price") is not None
                else _get_item_attr(it, "price")
                for it in sub_items
            ]
            valid_prices = [p for p in prices if p is not None]

            # Unit Prices
            unit_types = [_get_item_attr(it, "unit_type") for it in sub_items if _get_item_attr(it, "unit_type")]
            primary_unit_type = None
            if unit_types:
                # Most common unit type
                counts: Dict[str, int] = defaultdict(int)
                for u in unit_types:
                    counts[u] += 1
                primary_unit_type = max(counts.keys(), key=lambda x: counts[x])

            matching_unit_prices = [
                _get_item_attr(it, "unit_price")
                for it in sub_items
                if _get_item_attr(it, "unit_type") == primary_unit_type and _get_item_attr(it, "unit_price") is not None
            ]

            # Select representative deal: lowest priority number = highest signal
            sorted_by_signal = sorted(sub_items, key=_deal_priority)
            representative = sorted_by_signal[0]

            if is_meal_deal and valid_prices:
                # Anchor price is highest priced qualifying item
                min_p = max(valid_prices)
                max_p = max(valid_prices)
            else:
                min_p = min(valid_prices) if valid_prices else None
                max_p = max(valid_prices) if valid_prices else None

            min_up = min(matching_unit_prices) if matching_unit_prices else None
            max_up = max(matching_unit_prices) if matching_unit_prices else None

            pages = sorted(
                list(
                    {
                        _get_item_attr(it, "page_number") or _get_item_attr(it, "page")
                        for it in sub_items
                        if (_get_item_attr(it, "page_number") or _get_item_attr(it, "page")) is not None
                    }
                )
            )
            is_front = any(bool(_get_item_attr(it, "is_front_page")) for it in sub_items)

            unique_vars = sorted(
                list(
                    {
                        _get_item_attr(it, "canonical_name") or _get_item_attr(it, "name")
                        for it in sub_items
                        if (_get_item_attr(it, "canonical_name") or _get_item_attr(it, "name"))
                    }
                )
            )
            brands = sorted(list({_get_item_attr(it, "brand") for it in sub_items if _get_item_attr(it, "brand")}))
            cat = _get_item_attr(representative, "category") or _get_item_attr(sub_items[0], "category")

            grouped_list.append(
                GroupedDeal(
                    group_id=sub_k,
                    title=title,
                    items=sub_items,
                    representative=representative,
                    badge=_get_item_attr(representative, "badge") or BadgeKey.STANDARD_DEAL.value,
                    page_number=pages[0] if pages else 1,
                    pages=pages,
                    is_front_page=is_front,
                    min_price=min_p,
                    max_price=max_p,
                    min_unit_price=min_up,
                    max_unit_price=max_up,
                    unit_type=primary_unit_type,
                    varieties=unique_vars,
                    category=cat,
                    brands=brands,
                )
            )

    # Default sort by representative signal priority, then front page, then min_price
    grouped_list.sort(
        key=lambda g: (
            0 if g.is_front_page else 1,
            _deal_priority(g.representative),
            g.min_price if g.min_price is not None else 999999,
        )
    )
    return grouped_list
