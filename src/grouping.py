"""
Circular ad grouping and multi-item promotion aggregation for weekly deals.
"""

from collections import defaultdict
from dataclasses import dataclass, field
import re
from typing import Any, Dict, List, Optional

from .normalizer.cleaner import GENERIC_PLACEHOLDER_NAMES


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


def get_group_key(deal: Any) -> str:
    """Generate a stable group key to aggregate circular varieties into promotion families."""
    promo_detail = (_get_item_attr(deal, "promo_detail") or "").strip().lower()
    promo_type = _get_item_attr(deal, "promo_type", "standard") or "standard"
    page = _get_item_attr(deal, "page_number") or _get_item_attr(deal, "page") or 1

    # Weekly Meal Deal bundle check
    if promo_type == "meal_deal" or "meal deal" in promo_detail or "get these free" in promo_detail:
        return f"meal_deal_p{page}"

    # Holiday points turkey promotion check (groups Turkey and Stouffer's/Tofurky voucher on page 6)
    if "400 choice" in promo_detail and ("turkey" in promo_detail or "tofurky" in promo_detail or "stouffer" in promo_detail):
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
    if ad_title and ad_title.lower() not in GENERIC_PLACEHOLDER_NAMES:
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
    # Strip store brand prefixes on fresh meat & produce
    t = re.sub(r"^(?:Signature SELECT|Signature Farms|Our Brand|Giant Brand|Giant)\s*(?:Fresh\s+)?", "", t, flags=re.I).strip()
    # Strip value pack prefix
    t = re.sub(r"\bValue\s+Pack\s+", "", t, flags=re.I).strip()
    # Condense verbose poultry descriptions
    t = re.sub(r"\bBoneless\s+Skinless\s+Chicken\s+Breasts\b", "Chicken Breasts", t, flags=re.I)
    return t


def synthesize_group_title(items: List[Any]) -> str:
    """Synthesize a canonical ad promotion title from a group of circular items."""
    if not items:
        return "Unknown Deal"

    # 1. Prefer explicit canonical ad_title if published and not a placeholder
    for it in items:
        ad_t = (_get_item_attr(it, "ad_title") or "").strip()
        if ad_t and ad_t.lower() not in GENERIC_PLACEHOLDER_NAMES:
            return ad_t

    if len(items) == 1:
        return _get_item_attr(items[0], "canonical_name") or _get_item_attr(items[0], "name") or "Deal Item"

    # 2. Meal Deal bundle check
    promo_detail = (_get_item_attr(items[0], "promo_detail") or "").lower()
    if (
        any(_get_item_attr(it, "promo_type") == "meal_deal" for it in items)
        or "meal deal" in promo_detail
        or "get these free" in promo_detail
    ):
        return "Weekly Meal Deal"

    # 3. Check for shared concise raw flyer headline across items
    raw_titles = {
        clean_flyer_raw_title(_get_item_attr(it, "raw_title") or "")
        for it in items
        if (_get_item_attr(it, "raw_title") or "").strip()
    }
    raw_titles.discard("")
    shared_raw = list(raw_titles)[0] if len(raw_titles) == 1 else None
    if shared_raw:
        names = [_get_item_attr(it, "canonical_name") or _get_item_attr(it, "name") or "" for it in items]
        all_names_text = " ".join(names).lower()
        if " or " in shared_raw.lower() or "," in shared_raw:
            def _segment_matches(seg_text: str) -> bool:
                s_lower = seg_text.lower()
                words = [
                    w for w in re.findall(r"[a-z]+", s_lower)
                    if len(w) >= 3 and w not in ("select", "varieties", "assorted", "signature", "farms", "brand", "and", "the", "with")
                ]
                if not any(w in all_names_text for w in words):
                    return False
                for cluster in COMMODITY_CLUSTERS:
                    segment_commodities = {kw for kw in cluster if re.search(r"\b" + re.escape(kw) + r"\b", s_lower)}
                    if segment_commodities:
                        if not any(re.search(r"\b" + re.escape(kw) + r"\b", all_names_text) for kw in segment_commodities):
                            return False
                return True

            segments = [s.strip(" ,") for s in re.split(r"\s+or\s+", shared_raw) if s.strip(" ,")]
            if len(segments) > 1 or "," in shared_raw:
                matched_segments = []
                for s in segments:
                    if "," in s:
                        comma_parts = [p.strip() for p in s.split(",") if p.strip()]
                        kept_parts = [p for p in comma_parts if _segment_matches(p)]
                        if kept_parts:
                            matched_segments.append(", ".join(kept_parts))
                    elif _segment_matches(s):
                        matched_segments.append(s)
                if matched_segments:
                    shared_raw = " or ".join(matched_segments)

        if (
            len(shared_raw) <= 120
            and shared_raw.count(",") <= 5
            and shared_raw.lower() not in GENERIC_PLACEHOLDER_NAMES
            and not re.match(r"^(?:select|assorted|various|mix\s*&\s*match)\b", shared_raw, re.I)
        ):
            words = shared_raw.split()
            if sum(1 for w in words if w.isupper()) >= 2 and all(
                w.isupper() or w.lower() in ("or", "and", "in", "of", "with", "a", "an", "the", "pc", "pk") for w in words
            ):
                shared_raw = " ".join(
                    w.lower() if w.lower() in ("or", "and", "in", "of", "with", "a", "an", "the") else w.capitalize()
                    for w in words
                )
            return shared_raw

    brands = sorted(list({_get_item_attr(it, "brand") for it in items if _get_item_attr(it, "brand")}))
    names = [_get_item_attr(it, "canonical_name") or _get_item_attr(it, "name") or "" for it in items]

    # Holiday points turkey promotion title
    if any("holiday_turkey_points" in get_group_key(it) for it in items):
        return "Giant Holiday Free Turkey (up to 20 lbs) or Stouffer's / Tofurky Roast"

    # 3. Multi-brand specialized categories
    if "Duncan Hines" in brands and "PAM" in brands:
        return "Duncan Hines & PAM • Cake Mixes, Frosting & Baking Spray"
    if "CareOne" in brands and "Nature's Promise" in brands:
        return "Nature's Promise & CareOne • Vitamins & Supplements"
    if "Floral" in brands or any(re.search(r"carnation|mum", n, re.I) for n in names):
        return "Floral • Carnations & Mums (Colors May Vary)"
    if "Martin's Snacks" in brands and "Nature's Own" in brands:
        return "Martin's Snacks & Nature's Own • Chips, Popcorn & Bread"

    has_seafood = (
        "Fresh Seafood" in brands
        or any(
            re.search(
                r"\b(?:fish|seafood|salmon|shrimp|tilapia|swordfish|tuna|haddock|swai|whiting|flounder)\b|(?<!cape\s)\bcod\b",
                n,
                re.I,
            )
            for n in names
        )
        or (
            any(re.search(r"\b(?:fillet|filet)s?\b", n, re.I) for n in names)
            and not any(re.search(r"pork|beef|chicken|turkey|steak|chop|loin|chip|pretzel|snack", n, re.I) for n in names)
        )
    )
    if has_seafood:
        return "Fresh & Frozen Seafood Fillets"

    # 4. Common grocery product types
    keywords = [
        "Soda", "Potato Chips", "Tortilla Chips", "Chips", "Cookies", "Cereal",
        "Sausage", "Bratwurst", "Brats", "Shampoo", "Lotion", "Bread", "Dressing",
        "Broth", "Crackers", "Water", "Tea", "Juice", "Vitamins", "Candy", "Dip",
        "Pasta", "Rice", "Ice Cream", "Coffee", "Cheese", "Spices", "Yogurt",
        "Snacks", "Sauce", "Chicken", "Beef", "Pork", "Fish", "Seafood", "Bacon",
    ]

    matched_keyword = None
    for kw in keywords:
        if all(kw.lower() in n.lower() for n in names):
            matched_keyword = kw
            break

    pkg = ""
    for p in ["12 pk", "6 pk", "8 pk", "15 ct", "Family Size", "Party Size", "1 Liter", "2 Liter"]:
        if all(p.lower() in n.lower() for n in names):
            pkg = f" ({p})"
            break

    if matched_keyword:
        if len(brands) == 1:
            return f"{brands[0]} {matched_keyword}{pkg}"
        elif len(brands) <= 3:
            return f"{', '.join(brands)} • {matched_keyword}{pkg}"
        else:
            return f"{brands[0]}, {brands[1]} & more • {matched_keyword}{pkg}"

    if len(brands) == 1:
        return f"{brands[0]} Assorted Varieties{pkg} ({len(items)} Items)"
    elif 2 <= len(brands) <= 3:
        return f"{', '.join(brands)} Selection{pkg} ({len(items)} Items)"
    elif len(brands) > 3:
        return f"{brands[0]}, {brands[1]} & more{pkg} ({len(items)} Items)"
    elif shared_raw:
        clean_raw = shared_raw[:60].rsplit(" ", 1)[0].strip(" ,.-")
        return f"{clean_raw}{pkg} ({len(items)} Varieties)"
    else:
        cats = sorted(list({_get_item_attr(it, "category") for it in items if _get_item_attr(it, "category")}))
        if len(cats) == 1:
            return f"Assorted {cats[0]}{pkg} ({len(items)} Items)"
        return f"Assorted Selection{pkg} ({len(items)} Items)"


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

        if ptype in ("bogo", "bxgy", "buy_x_get_y", "must_buy", "bundle", "meal_deal", "mix_and_match"):
            return False
        if (_get_item_attr(it, "qualifying_qty") or 1) > 1:
            return False
        if any(
            k in pdetail or k in rtitle
            for k in (
                "bogo", "buy 1 get", "buy 2 get", "buy 3 get", "buy one get",
                "get 1 free", "get 2 free", "get 3 free", "get one free",
                "when you buy", "must buy", "mix & match", "mix and match", "mix or match",
                "participating", "meal deal",
            )
        ):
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

    # Merge redundant meal deal sub-ad tiles on the same page
    meal_deal_groups = {k: v for k, v in groups_map.items() if k.startswith("meal_deal_")}
    to_delete = []
    for k, items in groups_map.items():
        if k.startswith("meal_deal_"):
            continue
        for md_k, md_items in meal_deal_groups.items():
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
                badge = _get_item_attr(it, "badge") or "STANDARD_DEAL"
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
            or any(_get_item_attr(it, "promo_type") == "meal_deal" for it in items)
            or any("meal deal" in (_get_item_attr(it, "promo_detail") or "").lower() for it in items)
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
                    badge=_get_item_attr(representative, "badge") or "STANDARD_DEAL",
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
