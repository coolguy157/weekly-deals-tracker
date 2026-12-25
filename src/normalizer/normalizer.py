"""
normalizer.py
Core ProductNormalizer class orchestrating unit parsing, text cleaning,
deal disaggregation, commodity categorization, and promotional calculation.
"""

from typing import List, Optional, Tuple
from datetime import datetime
import re
from contracts.promo_types import PromoType
from ..fetcher import FlyerItem
from ..promo_extractor import PromoExtractor
from ..promo_patterns import BUNDLE_PREFIX_PATTERN
from .models import NormalizedDeal
from .categories import COMMODITY_PATTERNS, infer_category
from .units import PER_LB_PRICE_RE, UNIT_PATTERN, extract_unit_info, recalc_unit_price
from .ast_parser import DealASTParser
from .vocabulary import (
    STORE_BRANDS,
    NATIONAL_BRANDS,
    DEPARTMENT_BANNERS,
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
from .banner_rules import try_special_banner_deal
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
        return try_special_banner_deal(item, raw_name, lower_raw)

    def _preprocess_for_disaggregation(self, raw_name: str) -> str:
        """Strip sales notes, protect coupled adjectives/sizes, and expand compound lists."""
        cleaned_name = self.clean_sales_notes(raw_name, preserve_bulk_pkg=True) or raw_name
        cleaned_name = re.sub(
            r"\b(Boneless|Bone-In|Fresh|Wild|Raw|Cooked),\s*(Skinless|Center\s*Cut|Never\s*Frozen|Caught|Peeled)\b",
            r"\1 \2",
            cleaned_name,
            flags=re.IGNORECASE,
        )
        cleaned_name = re.sub(r",\s*(?=Sold in\b)", " ", cleaned_name, flags=re.IGNORECASE)
        cleaned_name = re.sub(
            r",\s*(?=(?:\d+(?:\.\d+)?|\.\d+)(?:\s*-\s*(?:\d+(?:\.\d+)?|\.\d+))?\s*(?:ct|count|oz|ounce|lb|pound|pk|pack|ltr|liter|qt|quart|pt|pint|gal|gallon|ml)\b)",
            " ",
            cleaned_name,
            flags=re.IGNORECASE,
        )
        cleaned_name = re.sub(
            r"\b((?:\d+(?:\.\d+)?|\.\d+)(?:\s*-\s*(?:\d+(?:\.\d+)?|\.\d+))?\s*(?i:oz|ounce|ct|count|lb|lbs|pound|pk|pack|gal|gallon|qt|quart|pt|pint|ltr|liter|ml))\.\s+(?!(?i:or|and|package|pkg|bag|box|container|can|bottle|jar|tub|roll|rolls|bar|bars|minis?|per)\b)(?=[A-Z])",
            r"\1, ",
            cleaned_name,
        )
        return pre_expand_deal_string(cleaned_name)

    def _detect_initial_brand(self, raw_name: str) -> Tuple[Optional[str], Optional[str]]:
        """Return (initial_brand, initial_store_brand) if raw_name starts with a known brand."""
        lower_raw = raw_name.lower()
        for sb in self.STORE_BRANDS:
            if lower_raw.startswith(sb.lower()):
                return sb, sb
        for nb in self.NATIONAL_BRANDS:
            if lower_raw.startswith(nb.lower()):
                return nb, None
        return None, None

    def _split_and_expand_sub_items(self, cleaned_name: str) -> List[str]:
        """Split a preprocessed circular string into valid discrete product sub-strings."""
        chunks = [c.strip() for c in re.split(r",\s*", cleaned_name) if len(c.strip()) > 3] or [cleaned_name]
        sub_items: List[str] = []
        for chunk in chunks:
            ast_items = self.ast_parser.disaggregate(chunk)
            if len(ast_items) > 1:
                expanded: List[str] = []
                for item_str in ast_items:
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
                if not re.search(r"[A-Za-z]{2,}", sub_clean):
                    continue
                if re.match(
                    r"^(?:\d+(?:\.\d+)?|\.\d+)\s*(?:ct\.?|count|oz\.?|ounce|lb\.?|pound|pk\.?|pack)(?:\s+minis)?\.?$",
                    sub_clean,
                    re.IGNORECASE,
                ):
                    continue
                sub_items.append(sub_clean)
        return sub_items or [cleaned_name.replace("__OR__", " or ")]

    def _extract_sub_item_unit(
        self,
        sub_name: str,
        item: FlyerItem,
        sub_items: List[str],
        is_per_lb_deal: bool,
    ) -> Tuple[Optional[float], Optional[str], bool]:
        """Extract (size, unit, size_from_desc) from sub_name with guarded fallback inheritance."""
        size, unit = self.extract_unit_info(sub_name)
        if size is not None:
            return size, unit, False
        if is_per_lb_deal:
            return 1.0, "lb", False
        desc = getattr(item, "description", None)
        if desc:
            desc_size, desc_unit = self.extract_unit_info(desc)
            if desc_size is not None and self._can_inherit_desc_unit(sub_name, sub_items, desc_size, desc_unit):
                return desc_size, desc_unit, True
        for field_name in ("post_price_text", "pre_price_text"):
            field_val = getattr(item, field_name, None)
            if field_val:
                f_size, f_unit = self.extract_unit_info(field_val)
                if f_size is not None:
                    return f_size, f_unit, False
        return None, None, False

    @staticmethod
    def _can_inherit_desc_unit(
        sub_name: str,
        sub_items: List[str],
        desc_size: float,
        desc_unit: Optional[str],
    ) -> bool:
        if len(sub_items) <= 1:
            return True
        is_fresh_meat_fish = any(
            k in sub_name.lower()
            for k in ("catfish", "salmon", "tilapia", "cod", "fillet", "chicken", "beef", "pork", "steak", "roast", "chop", "turkey")
        )
        if is_fresh_meat_fish and desc_unit == "ct":
            return False
        return not any(
            re.search(r"\b" + re.escape(str(int(desc_size))) + r"\b", other, re.IGNORECASE)
            for other in sub_items
            if other != sub_name
        )

    def _match_brand_in_sub(self, sub_name: str, item_brands: List[str]) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        """Return (resolved_brand, national_brand_in_sub, matched_brand_alias) found directly inside sub_name."""
        all_national = list(self.NATIONAL_BRANDS) + list(BRAND_ALIASES.keys())
        for nb in sorted(all_national, key=len, reverse=True):
            if re.search(r"\b" + re.escape(nb) + r"\b", sub_name, re.IGNORECASE):
                if nb in BRAND_ALIASES:
                    return BRAND_ALIASES[nb], BRAND_ALIASES[nb], nb
                return nb, nb, None
        for b in item_brands:
            if re.search(r"\b" + re.escape(b) + r"\b", sub_name, re.IGNORECASE):
                return b, None, None
        for sb in sorted(self.STORE_BRANDS, key=len, reverse=True):
            if sb.lower() == "giant":
                if re.search(r"(?<!\bGreen\s)\bGiant\b(?!\s+Size\b)", sub_name, re.IGNORECASE):
                    return sb, None, None
            elif re.search(r"\b" + re.escape(sb) + r"\b", sub_name, re.IGNORECASE):
                return sb, None, None
        return None, None, None

    def _resolve_sub_item_brand(
        self,
        sub_name: str,
        raw_name: str,
        item_brands: List[str],
        initial_brand: Optional[str],
        last_seen_brand: Optional[str],
        is_5_for_5: bool,
    ) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        """Resolve brand from sub_name text, nearest preceding brand, continuation modifiers, or single item_brand."""
        brand, national_brand_in_sub, matched_brand_alias = self._match_brand_in_sub(sub_name, item_brands)
        if brand:
            return brand, national_brand_in_sub, matched_brand_alias
        if not is_5_for_5:
            if len(item_brands) > 1:
                pos = raw_name.lower().find(sub_name.lower().split()[0])
                if pos > 0:
                    pre_text = raw_name[:pos].lower()
                    best = max(((pre_text.rfind(b.lower()), b) for b in item_brands), default=(-1, None))
                    if best[0] > -1:
                        brand = best[1]
            if not brand and initial_brand:
                other_brand_in_sub = any(
                    re.search(r"\b" + re.escape(b) + r"\b", sub_name, re.IGNORECASE)
                    for b in item_brands
                    if b.lower() != initial_brand.lower()
                )
                if not other_brand_in_sub:
                    brand = initial_brand
            if not brand and last_seen_brand:
                sub_lower = sub_name.lstrip(" ,.-").lower()
                if any(sub_lower.startswith(f"{mod} ") or sub_lower == mod for mod in BRAND_CONTINUATION_MODIFIERS):
                    brand = last_seen_brand
        if not brand and len(item_brands) == 1:
            brand = item_brands[0]
        return brand, national_brand_in_sub, matched_brand_alias

    @staticmethod
    def _apply_bulk_pkg_pricing(
        sub_name: str,
        item_price: Optional[float],
        size: Optional[float],
        unit: Optional[str],
        is_per_lb_deal: bool,
    ) -> Tuple[Optional[float], Optional[str], Optional[float], Optional[float], Optional[str]]:
        """Handle 'Sold in X lb. Package for $Y' bulk pricing, per-lb pricing, or default unit price."""
        pkg_match = re.search(
            r"\bSold in (?:a|the)?\s*(\d+(?:\.\d+)?)\s*(lb|oz|ct|count)\.?\s*(?:bag|package|pkg|box|container)?\s+for\s+\$(\d+(?:\.\d+)?)\b",
            sub_name,
            re.IGNORECASE,
        )
        if pkg_match and item_price:
            pkg_qty, pkg_u, pkg_cost = float(pkg_match.group(1)), pkg_match.group(2).lower(), float(pkg_match.group(3))
            if pkg_qty > 0 and abs(item_price - (pkg_cost / pkg_qty)) < 0.05:
                std_u = "lb" if pkg_u in ("lb", "pound") else pkg_u
                return pkg_qty, std_u, round(pkg_cost / pkg_qty, 4), pkg_cost, f"Sold in {format_size_token(pkg_qty)} {std_u} pkg"
        if is_per_lb_deal and item_price:
            return 1.0, "lb", round(item_price, 4), None, None
        unit_price = recalc_unit_price(item_price, size) if (item_price and size and size > 0) else None
        return size, unit, unit_price, None, None

    def _strip_conflicting_store_brand(
        self,
        canonical: str,
        brand: Optional[str],
        national_brand_in_sub: Optional[str],
    ) -> Tuple[str, Optional[str], bool]:
        has_national = bool(national_brand_in_sub) or any(
            re.search(r"\b" + re.escape(nb) + r"\b", canonical, re.IGNORECASE) for nb in self.NATIONAL_BRANDS
        )
        if has_national:
            for sb in sorted(self.STORE_BRANDS, key=len, reverse=True):
                if re.match(r"^" + re.escape(sb) + r"\s+", canonical, re.IGNORECASE):
                    canonical = re.sub(r"^" + re.escape(sb) + r"\s+", "", canonical, flags=re.IGNORECASE).strip()
                    break
            if brand in self.STORE_BRANDS:
                brand = national_brand_in_sub or next(
                    (nb for nb in sorted(self.NATIONAL_BRANDS, key=len, reverse=True)
                     if re.search(r"\b" + re.escape(nb) + r"\b", canonical, re.IGNORECASE)),
                    None,
                )
        return canonical, brand, has_national

    def _extract_flash_note(self, item: FlyerItem) -> Optional[str]:
        raw_payload = getattr(item, "raw_payload", {}) or {}
        v_from, v_to = raw_payload.get("valid_from"), raw_payload.get("valid_to")
        if not (v_from and v_to):
            return None
        try:
            d_from = datetime.fromisoformat(str(v_from)[:10])
            d_to = datetime.fromisoformat(str(v_to)[:10])
            span_days = (d_to - d_from).days + 1
            if 1 <= span_days <= 4:
                day_start, day_end = d_from.strftime("%a"), d_to.strftime("%a")
                days_label = f"{day_start}-{day_end}" if day_start != day_end else day_start
                return f"{span_days}-DAY SALE ({days_label})"
        except Exception:
            pass
        return None

    def _normalize_single_sub_item(
        self,
        sub_name: str,
        item: FlyerItem,
        raw_name: str,
        sub_items: List[str],
        item_brands: List[str],
        initial_brand: Optional[str],
        initial_store_brand: Optional[str],
        last_seen_brand: Optional[str],
        is_5_for_5: bool,
        merchant: Optional[str],
    ) -> Tuple[NormalizedDeal, Optional[str]]:
        full_item_text = f"{item.name} {item.description or ''} {item.pre_price_text or ''} {item.post_price_text or ''}"
        is_per_lb_deal = bool(PER_LB_PRICE_RE.search(f"{sub_name} {full_item_text}"))
        size, unit, size_from_desc = self._extract_sub_item_unit(sub_name, item, sub_items, is_per_lb_deal)
        brand, national_brand_in_sub, matched_brand_alias = self._resolve_sub_item_brand(
            sub_name, raw_name, item_brands, initial_brand, last_seen_brand, is_5_for_5
        )
        updated_last_brand = brand or last_seen_brand
        size, unit, unit_price, pkg_advertised_price, pkg_promo_detail = self._apply_bulk_pkg_pricing(
            sub_name, item.price, size, unit, is_per_lb_deal
        )

        canonical = sub_name
        if matched_brand_alias and brand == BRAND_ALIASES[matched_brand_alias]:
            canonical = re.sub(r"\b" + re.escape(matched_brand_alias) + r"\b", brand, canonical, count=1, flags=re.IGNORECASE)
        if size_from_desc and size and unit:
            desc_range = (
                re.search(r"\b((?:\d+(?:\.\d+)?|\.\d+)\s*-\s*(?:\d+(?:\.\d+)?|\.\d+)\s*(?:pk|pack))\b", item.description, re.IGNORECASE)
                if unit in ("pk", "pack") and getattr(item, "description", None)
                else None
            )
            canonical = f"{canonical} {desc_range.group(1)}" if desc_range else f"{canonical} {format_size_token(size)} {unit}"

        canonical, brand, has_national = self._strip_conflicting_store_brand(canonical, brand, national_brand_in_sub)
        b_norm = re.sub(r"[&'\s]+", "", brand.lower()) if brand else ""
        c_norm = re.sub(r"[&'\s]+", "", canonical.lower())
        if not is_5_for_5 and brand and b_norm not in c_norm and not initial_store_brand:
            if not (brand in self.STORE_BRANDS and has_national):
                canonical = f"{brand} {canonical}"
        if is_5_for_5 and sub_name.lower().strip() in COLLAGE_5_FOR_5_MAP:
            canonical, brand = COLLAGE_5_FOR_5_MAP[sub_name.lower().strip()]

        # Explicit ordered domain transformation passes (all pure str/tuple transforms)
        canonical = apply_store_brand_meat_stripping(canonical)
        canonical = apply_poultry_cut_standardization(canonical)
        canonical = apply_beef_cut_standardization(canonical)
        canonical, brand = apply_pork_cut_standardization(canonical, brand)
        canonical, brand = apply_ground_meat_standardization(canonical, brand)
        canonical, brand = apply_berry_standardization(canonical, brand)
        canonical = apply_seasoning_standardization(canonical)
        canonical = " ".join(self.clean_sales_notes(canonical).split()).strip(" ,.-")
        canonical, brand, size, unit, unit_price = apply_brand_specific_rules(
            canonical=canonical, brand=brand, size=size, unit=unit,
            unit_price=unit_price, item_price=item.price, item_brands=item_brands, item_name=item.name,
        )
        canonical, brand, size, unit, unit_price = apply_egg_standardization(
            canonical=canonical, brand=brand, size=size, unit=unit, unit_price=unit_price, item_price=item.price,
        )
        size, unit, unit_price = apply_deli_or_meat_per_lb_fallback(
            canonical=canonical, brand=brand, size=size, unit=unit,
            unit_price=unit_price, item_price=item.price, full_item_text=full_item_text,
        )

        deal = self._finalize_normalized_deal(
            item=item, sub_name=sub_name, canonical=canonical, brand=brand,
            size=size, unit=unit, unit_price=unit_price,
            pkg_advertised_price=pkg_advertised_price, pkg_promo_detail=pkg_promo_detail,
            is_5_for_5=is_5_for_5, merchant=merchant,
        )
        return deal, updated_last_brand

    def _finalize_normalized_deal(
        self,
        *,
        item: FlyerItem,
        sub_name: str,
        canonical: str,
        brand: Optional[str],
        size: Optional[float],
        unit: Optional[str],
        unit_price: Optional[float],
        pkg_advertised_price: Optional[float],
        pkg_promo_detail: Optional[str],
        is_5_for_5: bool,
        merchant: Optional[str],
    ) -> NormalizedDeal:
        m_ctx = merchant or getattr(item, "merchant", None) or (item.raw_payload.get("merchant") if getattr(item, "raw_payload", None) else None)
        add_texts = [item.name, item.pre_price_text, item.post_price_text, item.description]
        if item.price is not None and item.price > 0 and item.pre_price_text:
            m_pref = BUNDLE_PREFIX_PATTERN.match(item.pre_price_text)
            if m_pref:
                add_texts.append(f"{m_pref.group(1)} for ${item.price:.2f}")
        promo_info = PromoExtractor.extract_promo(sub_name, additional_texts=add_texts, merchant=m_ctx, price=item.price)

        advertised_price = pkg_advertised_price if pkg_advertised_price is not None else item.price
        promo_type = promo_info.promo_type if promo_info else "standard"
        promo_detail = promo_info.promo_detail if promo_info else None
        if pkg_promo_detail and (not promo_detail or promo_type == "standard"):
            promo_type, promo_detail = "must_buy", pkg_promo_detail
        qualifying_qty = promo_info.qualifying_qty if promo_info else 1

        category_override = None
        if canonical.strip().upper() == "TURKEY" and promo_info and promo_info.promo_type == PromoType.POINTS_REDEMPTION.value:
            canonical, brand, size, unit, category_override = "Giant Brand Frozen Whole Turkey (up to 20 lbs)", "Giant", 20.0, "lb", "Turkey"
        if is_5_for_5:
            advertised_price, promo_type, promo_detail, qualifying_qty = 1.00, "must_buy", "5 for $5.00 ($1.00 ea)", 5
        if promo_info:
            if advertised_price is None:
                advertised_price = PromoExtractor.calculate_effective_price(promo_info, base_price=item.original_price)
            elif promo_info.qualifying_qty > 1 and promo_info.stated_unit_price is not None:
                if (
                    (promo_info.stated_total_price is not None and abs(advertised_price - promo_info.stated_total_price) < 0.01)
                    or abs(advertised_price - (promo_info.stated_unit_price * promo_info.qualifying_qty)) < 0.01
                ):
                    advertised_price = promo_info.stated_unit_price

        flash_note = self._extract_flash_note(item)
        if flash_note:
            promo_detail = f"{flash_note} • {promo_detail}" if promo_detail else flash_note
            if not promo_info and promo_type == "standard":
                promo_type = "flash_sale"

        if advertised_price is not None and size and size > 0:
            unit_price = recalc_unit_price(advertised_price, size)

        return NormalizedDeal(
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
            image_url=item.clean_image_url or item.cutout_image_url,
            promo_type=promo_type,
            category=category_override or self.infer_category(canonical),
            promo_detail=promo_detail,
            qualifying_qty=qualifying_qty,
            base_price=item.original_price,
            coupon_discount=promo_info.coupon_discount if promo_info else None,
        )

    def disaggregate_and_normalize(self, item: FlyerItem, merchant: Optional[str] = None) -> List[NormalizedDeal]:
        """Split bundled multi-item deal strings into discrete normalized deal entries."""
        raw_name = self.normalize_text(item.name)
        if not raw_name:
            return []
        special_result = self._try_special_banner_deal(item, raw_name, raw_name.lower().strip())
        if special_result is not None:
            return special_result

        cleaned_name = self._preprocess_for_disaggregation(raw_name)
        item_brands = [self.normalize_text(b) for b in (item.brand or "").split("|") if self.normalize_text(b)]
        initial_brand, initial_store_brand = self._detect_initial_brand(raw_name)
        sub_items = self._split_and_expand_sub_items(cleaned_name)
        is_5_for_5 = bool(item.price == 5.0 and sum(1 for s in STAPLES_5_FOR_5 if s in item.name.lower()) >= 4)

        normalized_deals: List[NormalizedDeal] = []
        last_seen_brand: Optional[str] = None
        for sub_name in sub_items:
            deal, last_seen_brand = self._normalize_single_sub_item(
                sub_name=sub_name,
                item=item,
                raw_name=raw_name,
                sub_items=sub_items,
                item_brands=item_brands,
                initial_brand=initial_brand,
                initial_store_brand=initial_store_brand,
                last_seen_brand=last_seen_brand,
                is_5_for_5=is_5_for_5,
                merchant=merchant,
            )
            normalized_deals.append(deal)
        return normalized_deals
