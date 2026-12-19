"""
normalizer.py
Core ProductNormalizer class orchestrating unit parsing, text cleaning,
deal disaggregation, commodity categorization, and promotional calculation.
"""

from typing import List, Optional, Tuple
from datetime import datetime
import re
from ..fetcher import FlyerItem
from ..promo_extractor import PromoExtractor
from .models import NormalizedDeal
from .categories import COMMODITY_PATTERNS, infer_category
from .units import PER_LB_PRICE_RE, UNIT_PATTERN, extract_unit_info, recalc_unit_price
from .ast_parser import DealASTParser
from .vocabulary import (
    STORE_BRANDS,
    NATIONAL_BRANDS,
    DEPARTMENT_BANNERS,
    TOM_THUMB_STORE_BRANDS,
    GIANT_STORE_BRANDS,
    BRAND_ALIASES,
    BRAND_CONTINUATION_MODIFIERS,
)
from .rules import (
    COLLAGE_5_FOR_5_MAP,
    STAPLES_5_FOR_5,
    apply_store_brand_meat_stripping,
    apply_poultry_cut_standardization,
    apply_beef_cut_standardization,
    apply_pork_cut_standardization,
    apply_ground_meat_standardization,
    apply_berry_standardization,
    apply_seasoning_standardization,
    apply_egg_standardization,
    apply_brand_specific_rules,
    apply_deli_or_meat_per_lb_fallback,
)
from .cleaner import (
    PACKAGING_SALES_PATTERNS,
    DISCARD_CHUNK_PATTERN,
    normalize_text,
    clean_sales_notes,
)
from .expander import (
    SPLIT_PATTERN,
    COORD_PATTERN,
    COLOR_OR_NOUN_PATTERN,
    PREFIX_COORD_PATTERN,
    expand_chunk,
    pre_expand_deal_string,
)


def format_size_token(val: float) -> str:
    """Format unit size cleanly without binary floating point precision artifacts."""
    rounded = round(val, 3)
    if rounded.is_integer():
        return str(int(rounded))
    return f"{rounded:g}"


class ProductNormalizer:

    """Parses raw circular text into normalized product entities with unit sizes and brands."""

    UNIT_PATTERN = UNIT_PATTERN
    SPLIT_PATTERN = SPLIT_PATTERN
    COORD_PATTERN = COORD_PATTERN
    COLOR_OR_NOUN_PATTERN = COLOR_OR_NOUN_PATTERN
    PREFIX_COORD_PATTERN = PREFIX_COORD_PATTERN
    STORE_BRANDS = STORE_BRANDS
    DEPARTMENT_BANNERS = DEPARTMENT_BANNERS
    PACKAGING_SALES_PATTERNS = PACKAGING_SALES_PATTERNS
    DISCARD_CHUNK_PATTERN = DISCARD_CHUNK_PATTERN
    COMMODITY_PATTERNS = COMMODITY_PATTERNS
    NATIONAL_BRANDS = NATIONAL_BRANDS

    def __init__(self):
        self.ast_parser = DealASTParser()

    def infer_category(self, text: str) -> Optional[str]:
        return infer_category(text)

    def normalize_text(self, text: str) -> str:
        return normalize_text(text)

    def clean_sales_notes(self, text: str, preserve_bulk_pkg: bool = False) -> str:
        return clean_sales_notes(text, preserve_bulk_pkg=preserve_bulk_pkg)

    def extract_unit_info(self, text: str) -> Tuple[Optional[float], Optional[str]]:
        return extract_unit_info(text)

    def _expand_chunk(self, chunk: str) -> List[str]:
        return expand_chunk(chunk)

    def _try_special_banner_deal(
        self,
        item: FlyerItem,
        raw_name: str,
        lower_raw: str,
    ) -> Optional[List[NormalizedDeal]]:
        """Handle non-SKU banners (department headers, basket coupons, cafe pairings)."""
        if lower_raw in self.DEPARTMENT_BANNERS or any(lower_raw.startswith(b) for b in self.DEPARTMENT_BANNERS if len(b) > 8):
            return []

        is_basket_coupon = (
            ("digital coupon" in lower_raw or "store coupon" in lower_raw or "coupon for u" in lower_raw)
            and ("exclusive" in lower_raw or "coupon" in lower_raw or "spend" in lower_raw or "off" in lower_raw)
            and not any(w in lower_raw for w in ("chips", "crackers", "bread", "milk", "cheese", "soup", "cereal", "meat", "beef", "chicken", "pork", "fruit", "berries", "apples", "coffee", "water", "soda", "detergent", "paper", "oil", "sauce", "pasta", "butter", "yogurt", "pizza", "ice cream"))
        ) or bool(re.search(r"^\$?\d+\s*off\s+(?:or|on|\$?\d+)\b", (item.pre_price_text or "") + " " + (item.description or "")))

        if is_basket_coupon:
            combined_desc = f"{raw_name} {item.pre_price_text or ''} {item.description or ''}"
            m_ss = PromoExtractor.SPEND_SAVE_PATTERN.search(combined_desc)
            if m_ss:
                save_amt = float(m_ss.group(1) or m_ss.group(3))
                spend_amt = float(m_ss.group(2) or m_ss.group(4))
                c_name = f"Exclusive Digital Coupon - ${int(save_amt)} off ${int(spend_amt)}"
                detail = f"SAVE ${save_amt:.2f} ON ${spend_amt:.2f}+ WITH DIGITAL COUPON"
                return [
                    NormalizedDeal(
                        raw_deal_id=item.id,
                        flyer_id=item.flyer_id,
                        page_number=item.page_number,
                        is_front_page=item.is_front_page,
                        canonical_name=c_name,
                        brand=None,
                        advertised_price=None,
                        unit_size=None,
                        unit_type=None,
                        unit_price=None,
                        raw_title=raw_name,
                        image_url=item.cutout_image_url or item.clean_image_url,
                        promo_type="basket_coupon",
                        promo_detail=detail,
                        qualifying_qty=1,
                        base_price=spend_amt,
                        coupon_discount=save_amt,
                        ad_title=item.name,
                        category=None,
                    )
                ]
            return []

        if re.search(r"\b(?:grande\s+handcrafted\s+drink|handcrafted\s+drink)\b", lower_raw):
            return [
                NormalizedDeal(
                    raw_deal_id=item.id,
                    flyer_id=item.flyer_id,
                    page_number=item.page_number,
                    is_front_page=item.is_front_page,
                    canonical_name="Starbucks Grande Drink & Breakfast or Lunch Food Pairing",
                    brand="Starbucks",
                    advertised_price=item.price,
                    unit_size=None,
                    unit_type=None,
                    unit_price=None,
                    raw_title=raw_name,
                    image_url=item.cutout_image_url or item.clean_image_url,
                    promo_type="bundle",
                    promo_detail="PAIR DRINK WITH FOOD ITEM",
                    qualifying_qty=2,
                    base_price=None,
                    coupon_discount=None,
                    ad_title=item.name,
                    category="Prepared Food",
                )
            ]
        return None

    def disaggregate_and_normalize(self, item: FlyerItem, merchant: Optional[str] = None) -> List[NormalizedDeal]:
        """Split bundled multi-item deal strings into discrete normalized deal entries."""
        raw_name = self.normalize_text(item.name)
        if not raw_name:
            return []

        lower_raw = raw_name.lower().strip()
        special_result = self._try_special_banner_deal(item, raw_name, lower_raw)
        if special_result is not None:
            return special_result

        # Strip packaging and promotional notes before disaggregation (preserving bulk package clauses for pricing)
        cleaned_name = self.clean_sales_notes(raw_name, preserve_bulk_pkg=True)
        if not cleaned_name:
            cleaned_name = raw_name

        # Remove comma between coupled descriptive adjectives (e.g. "Boneless, Skinless" -> "Boneless Skinless")
        cleaned_name = re.sub(
            r"\b(Boneless|Bone-In|Fresh|Wild|Raw|Cooked),\s*(Skinless|Center\s*Cut|Never\s*Frozen|Caught|Peeled)\b",
            r"\1 \2",
            cleaned_name,
            flags=re.IGNORECASE,
        )

        # Remove comma before "Sold in" expressions so bulk rate clause remains attached to preceding item
        cleaned_name = re.sub(
            r",\s*(?=Sold in\b)",
            " ",
            cleaned_name,
            flags=re.IGNORECASE,
        )

        # Remove comma before unit/size/range expressions (e.g. ", 4.75-6 oz." or ", .5 ltr.")
        cleaned_name = re.sub(
            r",\s*(?=(?:\d+(?:\.\d+)?|\.\d+)(?:\s*-\s*(?:\d+(?:\.\d+)?|\.\d+))?\s*(?:ct|count|oz|ounce|lb|pound|pk|pack|ltr|liter|qt|quart|pt|pint|gal|gallon|ml)\b)",
            " ",
            cleaned_name,
            flags=re.IGNORECASE,
        )

        # Separate concatenated items delimited by unit abbreviation periods followed by a capitalized token
        # (e.g. "Red Baron Pizza 14.87-23.45 oz. Kellogg's Eggo Waffles" -> "Red Baron Pizza 14.87-23.45 oz., Kellogg's Eggo Waffles")
        cleaned_name = re.sub(
            r"\b((?:\d+(?:\.\d+)?|\.\d+)(?:\s*-\s*(?:\d+(?:\.\d+)?|\.\d+))?\s*(?i:oz|ounce|ct|count|lb|lbs|pound|pk|pack|gal|gallon|qt|quart|pt|pint|ltr|liter|ml))\.\s+(?!(?i:or|and|package|pkg|bag|box|container|can|bottle|jar|tub|roll|rolls|bar|bars|minis?|per)\b)(?=[A-Z])",
            r"\1, ",
            cleaned_name,
        )

        # Pre-expand compound structures (produce suffixes/prefixes, cheese combos, brand pairs)
        cleaned_name = pre_expand_deal_string(cleaned_name)

        # First split into comma-separated chunks, then expand each chunk
        chunks = [c.strip() for c in re.split(r",\s*", cleaned_name) if len(c.strip()) > 3]
        if not chunks:
            chunks = [cleaned_name]

        # If brand field contains multiple brands joined by '|', split and normalize them
        item_brands = [self.normalize_text(b) for b in (item.brand or "").split("|") if self.normalize_text(b)]

        # Check if deal starts with a known store brand or national brand
        initial_brand = None
        for sb in self.STORE_BRANDS:
            if raw_name.lower().startswith(sb.lower()):
                initial_brand = sb
                break
        if not initial_brand:
            for nb in self.NATIONAL_BRANDS:
                if raw_name.lower().startswith(nb.lower()):
                    initial_brand = nb
                    break
        initial_store_brand = initial_brand if initial_brand in self.STORE_BRANDS else None

        sub_items: List[str] = []
        for chunk in chunks:
            ast_chunk_items = self.ast_parser.disaggregate(chunk)
            if len(ast_chunk_items) > 1:
                expanded = []
                for item_str in ast_chunk_items:
                    if re.search(r"\s+or\s+", item_str, re.IGNORECASE):
                        expanded.extend(self._expand_chunk(item_str))
                    else:
                        expanded.append(item_str)
            else:
                expanded = self._expand_chunk(chunk)
            for sub in expanded:
                sub_clean = sub.replace("__OR__", " or ").strip(" ,.-")
                if not sub_clean or self.DISCARD_CHUNK_PATTERN.search(sub_clean):
                    continue
                # Discard pure numbers or fragments with fewer than 2 letters (e.g. "3.25", "1")
                if not re.search(r"[A-Za-z]{2,}", sub_clean):
                    continue
                # Discard standalone count/unit fragments with no product noun (e.g. "24 ct", "16 ct. minis")
                if re.match(r"^(?:\d+(?:\.\d+)?|\.\d+)\s*(?:ct\.?|count|oz\.?|ounce|lb\.?|pound|pk\.?|pack)(?:\s+minis)?\.?$", sub_clean, re.IGNORECASE):
                    continue
                sub_items.append(sub_clean)

        if not sub_items:
            sub_items = [cleaned_name.replace("__OR__", " or ")]

        normalized_deals: List[NormalizedDeal] = []

        # Mix & Match "5 for $5" collage detection across the entire item
        is_5_for_5 = bool(item.price == 5.0 and sum(1 for s in STAPLES_5_FOR_5 if s in item.name.lower()) >= 4)
        last_seen_brand: Optional[str] = None

        for idx, sub_name in enumerate(sub_items):
            is_per_lb_deal = bool(
                PER_LB_PRICE_RE.search(
                    f"{sub_name} {item.name} {getattr(item, 'pre_price_text', '') or ''} {getattr(item, 'post_price_text', '') or ''}"
                )
            )
            size, unit = self.extract_unit_info(sub_name)
            size_from_desc = False
            if size is None and is_per_lb_deal:
                size, unit = 1.0, "lb"
            elif size is None and getattr(item, "description", None):
                # Inherit size from description with compound deal cross-contamination protection
                desc_size, desc_unit = self.extract_unit_info(item.description)
                if desc_size is not None:
                    should_inherit = True
                    if len(sub_items) > 1:
                        # If description specifies a count (e.g. "16-20 ct") but sub_name is fresh meat/fish sold by lb, don't inherit
                        is_fresh_meat_fish = any(k in sub_name.lower() for k in ("catfish", "salmon", "tilapia", "cod", "fillet", "chicken", "beef", "pork", "steak", "roast", "chop", "turkey"))
                        if is_fresh_meat_fish and desc_unit == "ct":
                            should_inherit = False
                        # If another sub_item already explicitly mentions this unit/size, description belongs to that other item
                        elif any(re.search(r"\b" + re.escape(str(int(desc_size))) + r"\b", other, re.IGNORECASE) for other in sub_items if other != sub_name):
                            should_inherit = False
                    if should_inherit:
                        size, unit = desc_size, desc_unit
                        size_from_desc = True
            if size is None and getattr(item, "post_price_text", None):
                post_size, post_unit = self.extract_unit_info(item.post_price_text)
                if post_size is not None:
                    size, unit = post_size, post_unit
            if size is None and getattr(item, "pre_price_text", None):
                pre_size, pre_unit = self.extract_unit_info(item.pre_price_text)
                if pre_size is not None:
                    size, unit = pre_size, pre_unit

            # Match brand:
            # Check recognized national brands and BRAND_ALIASES (sorted descending by length so "Green Giant" matches before "Giant")
            national_brand_in_sub = None
            matched_brand_alias = None
            all_national_candidates = list(self.NATIONAL_BRANDS) + list(BRAND_ALIASES.keys())
            for nb in sorted(all_national_candidates, key=len, reverse=True):
                if re.search(r"\b" + re.escape(nb) + r"\b", sub_name, re.IGNORECASE):
                    if nb in BRAND_ALIASES:
                        matched_brand_alias = nb
                        national_brand_in_sub = BRAND_ALIASES[nb]
                    else:
                        national_brand_in_sub = nb
                    break

            brand = None
            # If sub_name explicitly mentions a national brand, assign it directly
            if national_brand_in_sub:
                brand = national_brand_in_sub
            else:
                # 1. Look for known item_brands or store brands within sub_name
                for b in item_brands:
                    if re.search(r"\b" + re.escape(b) + r"\b", sub_name, re.IGNORECASE):
                        brand = b
                        break

                if not brand:
                    for sb in sorted(self.STORE_BRANDS, key=len, reverse=True):
                        if sb.lower() == "giant":
                            if re.search(r"(?<!\bGreen\s)\bGiant\b(?!\s+Size\b)", sub_name, re.IGNORECASE):
                                brand = sb
                                break
                        elif re.search(r"\b" + re.escape(sb) + r"\b", sub_name, re.IGNORECASE):
                            brand = sb
                            break

                # 2. In compound deals with multiple brands, resolve brand by finding the nearest preceding brand in the raw title
                if not brand and not is_5_for_5:
                    if len(item_brands) > 1:
                        sub_lead = sub_name.lower().split()[0]
                        pos = raw_name.lower().find(sub_lead)
                        if pos > 0:
                            pre_text = raw_name[:pos].lower()
                            best_b = None
                            best_idx = -1
                            for b in item_brands:
                                idx_b = pre_text.rfind(b.lower())
                                if idx_b > best_idx:
                                    best_idx = idx_b
                                    best_b = b
                            if best_b:
                                brand = best_b

                    # Fallback to initial brand if single brand or no other preceding brand found
                    if not brand and initial_brand:
                        other_brand_in_sub = any(
                            re.search(r"\b" + re.escape(b) + r"\b", sub_name, re.IGNORECASE)
                            for b in item_brands
                            if b.lower() != initial_brand.lower()
                        )
                        if not other_brand_in_sub:
                            brand = initial_brand

                # 3. Inherit preceding chunk's brand for bare continuation-modifier fragments
                # (e.g. "Lay's, 4.75-6 oz., Baked 6.25-7.62 oz." -> "Lay's Baked 6.25-7.62 oz")
                if not brand and not is_5_for_5 and last_seen_brand:
                    sub_lower = sub_name.lstrip(" ,.-").lower()
                    if any(sub_lower.startswith(f"{mod} ") or sub_lower == mod for mod in BRAND_CONTINUATION_MODIFIERS):
                        brand = last_seen_brand

                # 4. If still not found and only 1 item_brand available, assign it
                if not brand and len(item_brands) == 1:
                    brand = item_brands[0]

            if brand:
                last_seen_brand = brand

            # Check for bulk package rate clause: "Sold in 3 lb. Package for $11.97 ea." or "Sold in a 2 lb. bag for $13.98 each"
            pkg_rate_match = re.search(
                r"\bSold in (?:a|the)?\s*(\d+(?:\.\d+)?)\s*(lb|oz|ct|count)\.?\s*(?:bag|package|pkg|box|container)?\s+for\s+\$(\d+(?:\.\d+)?)\b",
                sub_name,
                re.IGNORECASE,
            )
            pkg_promo_detail = None
            pkg_advertised_price = None
            unit_price = None
            if pkg_rate_match and item.price:
                pkg_qty = float(pkg_rate_match.group(1))
                pkg_u = pkg_rate_match.group(2).lower()
                pkg_cost = float(pkg_rate_match.group(3))
                if pkg_qty > 0 and abs(item.price - (pkg_cost / pkg_qty)) < 0.05:
                    pkg_advertised_price = pkg_cost
                    size = pkg_qty
                    unit = "lb" if pkg_u in ("lb", "pound") else pkg_u
                    unit_price = round(pkg_cost / pkg_qty, 4)
                    pkg_promo_detail = f"Sold in {format_size_token(pkg_qty)} {unit} pkg"
            elif is_per_lb_deal and item.price:
                size = 1.0
                unit = "lb"
                unit_price = round(item.price, 4)
            elif item.price and size and size > 0:
                unit_price = recalc_unit_price(item.price, size)

            # Clean sub_name for canonical representation
            canonical = sub_name
            if matched_brand_alias and brand == BRAND_ALIASES[matched_brand_alias]:
                canonical = re.sub(
                    r"\b" + re.escape(matched_brand_alias) + r"\b",
                    brand,
                    canonical,
                    count=1,
                    flags=re.IGNORECASE,
                )
            if size_from_desc and size and unit:
                if unit in ("pk", "pack") and getattr(item, "description", None):
                    desc_range = re.search(r"\b((?:\d+(?:\.\d+)?|\.\d+)\s*-\s*(?:\d+(?:\.\d+)?|\.\d+)\s*(?:pk|pack))\b", item.description, re.IGNORECASE)
                    if desc_range:
                        canonical = f"{canonical} {desc_range.group(1)}"
                    else:
                        size_str = format_size_token(size)
                        canonical = f"{canonical} {size_str} {unit}"
                else:
                    size_str = format_size_token(size)
                    canonical = f"{canonical} {size_str} {unit}"

            has_national_brand = bool(national_brand_in_sub) or any(
                re.search(r"\b" + re.escape(nb) + r"\b", canonical, re.IGNORECASE)
                for nb in self.NATIONAL_BRANDS
            )

            # Strip store brand prefix if a national brand is present (e.g. 'Our Brand Swanson Broth' -> 'Swanson Broth')
            if has_national_brand:
                for sb in sorted(self.STORE_BRANDS, key=len, reverse=True):
                    if re.match(r"^" + re.escape(sb) + r"\s+", canonical, re.IGNORECASE):
                        canonical = re.sub(r"^" + re.escape(sb) + r"\s+", "", canonical, flags=re.IGNORECASE).strip()
                        break
                # Ensure brand is not set to a store brand when a national brand is present
                if brand in self.STORE_BRANDS:
                    brand = national_brand_in_sub or next(
                        (nb for nb in sorted(self.NATIONAL_BRANDS, key=len, reverse=True)
                         if re.search(r"\b" + re.escape(nb) + r"\b", canonical, re.IGNORECASE)),
                        None
                    )

            b_norm = re.sub(r"[&'\s]+", "", brand.lower()) if brand else ""
            c_norm = re.sub(r"[&'\s]+", "", canonical.lower())
            if not is_5_for_5 and brand and b_norm not in c_norm and not initial_store_brand:
                # Architectural guard: Never prepend a store brand onto a canonical name that contains a national brand
                if not (brand in self.STORE_BRANDS and has_national_brand):
                    canonical = f"{brand} {canonical}"

            if is_5_for_5:
                c_key = sub_name.lower().strip()
                if c_key in COLLAGE_5_FOR_5_MAP:
                    canonical, brand = COLLAGE_5_FOR_5_MAP[c_key]

            # Apply structured domain transformations
            canonical = apply_store_brand_meat_stripping(canonical)
            canonical = apply_poultry_cut_standardization(canonical)
            canonical = apply_beef_cut_standardization(canonical)
            canonical, brand = apply_pork_cut_standardization(canonical, brand)
            canonical, brand = apply_ground_meat_standardization(canonical, brand)
            canonical, brand = apply_berry_standardization(canonical, brand)
            canonical = apply_seasoning_standardization(canonical)
            canonical = self.clean_sales_notes(canonical)
            canonical = " ".join(canonical.split()).strip(" ,.-")

            # Apply brand-specific rules
            canonical, brand, size, unit, unit_price = apply_brand_specific_rules(
                canonical=canonical,
                brand=brand,
                size=size,
                unit=unit,
                unit_price=unit_price,
                item_price=item.price,
                item_brands=item_brands,
                item_name=item.name,
            )

            # Apply commodity egg standardization across all brands
            canonical, brand, size, unit, unit_price = apply_egg_standardization(
                canonical=canonical,
                brand=brand,
                size=size,
                unit=unit,
                unit_price=unit_price,
                item_price=item.price,
            )

            # Fallback for butcher meat / deli counter sold by pound
            full_item_text = f"{item.name} {item.description or ''} {item.pre_price_text or ''} {item.post_price_text or ''}"
            size, unit, unit_price = apply_deli_or_meat_per_lb_fallback(
                canonical=canonical,
                brand=brand,
                size=size,
                unit=unit,
                unit_price=unit_price,
                item_price=item.price,
                full_item_text=full_item_text,
            )

            # Extract promo mechanics across item text, pre/post price notes, and description
            m_ctx = merchant or getattr(item, "merchant", None) or (item.raw_payload.get("merchant") if getattr(item, "raw_payload", None) else None)
            add_texts = [item.name, item.pre_price_text, item.post_price_text, item.description]
            if item.price is not None and item.price > 0 and item.pre_price_text:
                m_pref = PromoExtractor.BUNDLE_PREFIX_PATTERN.match(item.pre_price_text)
                if m_pref:
                    add_texts.append(f"{m_pref.group(1)} for ${item.price:.2f}")

            promo_info = PromoExtractor.extract_promo(
                sub_name,
                additional_texts=add_texts,
                merchant=m_ctx,
                price=item.price,
            )

            advertised_price = pkg_advertised_price if pkg_advertised_price is not None else item.price
            promo_type = promo_info.promo_type if promo_info else "standard"
            promo_detail = promo_info.promo_detail if promo_info else None
            if pkg_promo_detail and (not promo_detail or promo_type == "standard"):
                promo_type = "must_buy"
                promo_detail = pkg_promo_detail
            qualifying_qty = promo_info.qualifying_qty if promo_info else 1

            if canonical.strip().upper() == "TURKEY" and promo_info and promo_info.promo_type == "points_redemption":
                canonical = "Giant Brand Frozen Whole Turkey (up to 20 lbs)"
                brand = "Giant"
                size = 20.0
                unit = "lb"
                category = "Turkey"

            if is_5_for_5:
                advertised_price = 1.00
                promo_type = "must_buy"
                promo_detail = "5 for $5.00 ($1.00 ea)"
                qualifying_qty = 5
            coupon_discount = promo_info.coupon_discount if promo_info else None
            base_price = item.original_price

            if promo_info:
                if advertised_price is None:
                    advertised_price = PromoExtractor.calculate_effective_price(promo_info, base_price=item.original_price)
                elif promo_info.qualifying_qty > 1 and promo_info.stated_unit_price is not None:
                    # If advertised_price was populated with the bundle total price (e.g. $6.00 for 2/ $6.00)
                    if promo_info.stated_total_price is not None and abs(advertised_price - promo_info.stated_total_price) < 0.01:
                        advertised_price = promo_info.stated_unit_price
                    elif abs(advertised_price - (promo_info.stated_unit_price * promo_info.qualifying_qty)) < 0.01:
                        advertised_price = promo_info.stated_unit_price

            # Check for short-duration flash/weekend sales (e.g. 3-day sale)
            flash_note = None
            raw_payload = getattr(item, "raw_payload", {}) or {}
            v_from = raw_payload.get("valid_from")
            v_to = raw_payload.get("valid_to")
            if v_from and v_to:
                try:
                    d_from = datetime.fromisoformat(str(v_from)[:10])
                    d_to = datetime.fromisoformat(str(v_to)[:10])
                    span_days = (d_to - d_from).days + 1
                    if 1 <= span_days <= 4:
                        day_start = d_from.strftime("%a")
                        day_end = d_to.strftime("%a")
                        days_label = f"{day_start}-{day_end}" if day_start != day_end else day_start
                        flash_note = f"{span_days}-DAY SALE ({days_label})"
                except Exception:
                    pass

            if flash_note:
                if promo_detail:
                    promo_detail = f"{flash_note} • {promo_detail}"
                else:
                    promo_detail = flash_note
                    if promo_type == "standard":
                        promo_type = "flash_sale"

            if advertised_price is not None and size and size > 0:
                unit_price = recalc_unit_price(advertised_price, size)

            image = item.clean_image_url or item.cutout_image_url
            category = self.infer_category(canonical)

            normalized_deals.append(
                NormalizedDeal(
                    raw_deal_id=item.id,
                    flyer_id=item.flyer_id,
                    page_number=item.page_number,
                    is_front_page=item.is_front_page,
                    canonical_name=canonical,
                    brand=brand,
                    advertised_price=advertised_price,
                    unit_size=size,
                    unit_type=unit,
                    unit_price=unit_price,
                    raw_title=item.name,
                    image_url=image,
                    promo_type=promo_type,
                    category=category,
                    promo_detail=promo_detail,
                    qualifying_qty=qualifying_qty,
                    base_price=base_price,
                    coupon_discount=coupon_discount,
                )
            )

        return normalized_deals
