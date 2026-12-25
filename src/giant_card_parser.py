"""Pure parsing and normalization helpers for Giant Food Stores weekly ad grid payloads."""

import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from contracts.promo_types import POINTS_PROMO_TYPES, PromoType
from .fetcher import FlyerItem, FlyerMetadata
from .giant_browser_session import DEPT_PAGE_MAP
from .normalizer.categories import infer_category, infer_department
from .normalizer.cleaner import clean_sales_notes, normalize_text
from .normalizer.models import NormalizedDeal
from .normalizer.normalizer import ProductNormalizer
from .normalizer.units import extract_unit_info, is_per_lb_advertised_price, recalc_unit_price
from .promo_extractor import PromoExtractor

logger = logging.getLogger(__name__)


def merge_ads_batches(
    captured_ads_batches: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], int, str, str, Optional[str]]:
    """Combine and deduplicate paginated circular ad batches into a single list + metadata."""
    all_ads_map: Dict[int, Dict[str, Any]] = {}
    valid_from = "2026-10-02"
    valid_to = "2026-10-08"
    flyer_id = 8159694
    thumbnail_url = None

    for batch in captured_ads_batches:
        if batch.get("adsStartDate"):
            valid_from = batch["adsStartDate"]
        if batch.get("adsEndDate"):
            valid_to = batch["adsEndDate"]
        if batch.get("flyerRunId"):
            flyer_id = int(batch["flyerRunId"])
        if batch.get("thumbnailImageUrl"):
            thumbnail_url = batch["thumbnailImageUrl"]
        for ad in batch.get("ads", []):
            if ad.get("id"):
                all_ads_map[ad["id"]] = ad

    return list(all_ads_map.values()), flyer_id, valid_from, valid_to, thumbnail_url


def build_flyer_metadata(
    flyer_id: int,
    merchant: str,
    zip_code: str,
    valid_from: str,
    valid_to: str,
    thumbnail_url: Optional[str],
) -> FlyerMetadata:
    """Build normalized FlyerMetadata from Giant grid dates."""
    start_date_str = str(valid_from).split("T")[0] if valid_from else "2026-10-02"
    end_date_str = str(valid_to).split("T")[0] if valid_to else "2026-10-08"
    return FlyerMetadata(
        id=flyer_id,
        merchant=merchant,
        merchant_id=2,
        name="Giant Weekly Ad (Grid View)",
        postal_code=zip_code,
        valid_from=f"{start_date_str}T00:00:00-04:00",
        valid_to=f"{end_date_str}T23:59:59-04:00",
        thumbnail_url=thumbnail_url,
    )


def load_flipp_page_map(zip_code: str) -> Dict[str, Tuple[int, bool]]:
    """Build a lowercased ad-name -> (page_number, is_front_page) map from Flipp if available."""
    flipp_page_map: Dict[str, Tuple[int, bool]] = {}
    try:
        from .fetcher import FlippAdFetcher

        flipp_fetcher = FlippAdFetcher()
        flipp_flyers = flipp_fetcher.get_flyers_for_zip(postal_code=zip_code, merchant_filter="Giant")
        for ff in flipp_flyers or []:
            _, f_items = flipp_fetcher.get_flyer_pages_and_items(ff.id)
            for fi in f_items:
                if fi.name:
                    flipp_page_map[fi.name.lower().strip()] = (fi.page_number, fi.is_front_page)
        logger.info(f"Loaded {len(flipp_page_map)} page mappings from Flipp circular.")
    except Exception as e:
        logger.warning(f"Could not load Flipp page map: {e}")
    return flipp_page_map


def resolve_flyer_page(
    name: str,
    desc: str,
    category_name: Optional[str],
    flipp_page_map: Dict[str, Tuple[int, bool]],
) -> Tuple[int, bool]:
    """Resolve true flyer page number via Flipp exact/substring match or department fallback."""
    name_l = name.lower()
    pg_info = flipp_page_map.get(name_l)
    if not pg_info:
        for fk, fv in flipp_page_map.items():
            if len(fk) > 12 and fk in name_l:
                pg_info = fv
                break
            if len(name_l) > 12 and name_l in fk:
                pg_info = fv
                break
    if pg_info:
        return pg_info[0], pg_info[1]
    inferred_dept = infer_department(f"{name} {desc} {category_name or ''}".lower())
    return (DEPT_PAGE_MAP.get(inferred_dept, 15) if inferred_dept else 15), False


def _resolve_product_effective_price(
    promo_info: Any,
    direct_price: Any,
    prod: Dict[str, Any],
    reg_price: float,
) -> Optional[float]:
    effective_price = PromoExtractor.calculate_effective_price(promo_info, base_price=reg_price) if promo_info else None
    if effective_price is not None:
        return effective_price
    if direct_price is not None and direct_price != "":
        return float(direct_price)
    if prod.get("price") and prod.get("price") != reg_price:
        return float(prod["price"])
    if reg_price > 0 and promo_info and promo_info.promo_type == PromoType.BOGO.value:
        buy_qty = promo_info.buy_qty or 1
        free_qty = promo_info.free_qty or 1
        total_qty = promo_info.qualifying_qty or (buy_qty + free_qty)
        return round((buy_qty * reg_price) / total_qty, 2)
    return float(reg_price) if reg_price > 0 else None


def _build_disambiguated_deals(
    *,
    ad_id: int,
    flyer_id: int,
    page_num: int,
    is_front: bool,
    name: str,
    sales_text: str,
    direct_price: Any,
    image_url: Optional[str],
    promo_info: Any,
    clean_parent_name: str,
    parent_cat: Optional[str],
    products: List[Dict[str, Any]],
) -> List[NormalizedDeal]:
    deals: List[NormalizedDeal] = []
    for p_idx, prod in enumerate(products):
        raw_pname = (prod.get("name") or name).strip()
        prod_name = clean_sales_notes(normalize_text(raw_pname)) or normalize_text(raw_pname)
        reg_price = prod.get("regularPrice") or prod.get("price") or 0.0
        size_str = prod.get("size", "")
        unit_size, unit_type = extract_unit_info(size_str) if size_str else (None, None)
        effective_price = _resolve_product_effective_price(promo_info, direct_price, prod, reg_price)

        is_per_lb = (
            is_per_lb_advertised_price(sales_text)
            and not (promo_info and promo_info.promo_type in POINTS_PROMO_TYPES)
            and (unit_type == "lb" or unit_size is None)
        )
        if is_per_lb and effective_price is not None:
            unit_size, unit_type, unit_price = 1.0, "lb", round(effective_price, 4)
        else:
            unit_price = recalc_unit_price(effective_price, unit_size)

        if unit_size and unit_type and not is_per_lb:
            existing_sz, _ = extract_unit_info(prod_name)
            if existing_sz is None:
                sz_num = int(unit_size) if unit_size == int(unit_size) else unit_size
                prod_name = f"{prod_name} {sz_num} {unit_type}"

        deals.append(
            NormalizedDeal(
                raw_deal_id=int(f"{ad_id}{p_idx}"),
                flyer_id=flyer_id,
                page_number=page_num,
                is_front_page=is_front,
                canonical_name=prod_name,
                brand=prod.get("brand"),
                advertised_price=effective_price,
                unit_size=unit_size,
                unit_type=unit_type,
                unit_price=unit_price,
                raw_title=f"{prod_name} - {sales_text}",
                image_url=prod.get("image", {}).get("large") or image_url,
                promo_type=promo_info.promo_type if promo_info else "standard",
                is_trusted=True,
                source_type="giant_grid_api",
                category=parent_cat or infer_category(prod_name) or prod.get("rootCatName"),
                promo_detail=promo_info.promo_detail if promo_info else sales_text,
                qualifying_qty=promo_info.qualifying_qty if promo_info else 1,
                base_price=reg_price if reg_price > 0 else None,
                ad_title=clean_parent_name,
            )
        )
    return deals


def normalize_grid_ads(
    ads_list: List[Dict[str, Any]],
    details_cache: Dict[int, List[Dict[str, Any]]],
    flipp_page_map: Dict[str, Tuple[int, bool]],
    flyer_id: int,
    normalizer: ProductNormalizer,
) -> List[NormalizedDeal]:
    """Convert raw Giant grid ads + cached SKU details into NormalizedDeal records."""
    normalized_deals: List[NormalizedDeal] = []
    for idx, item in enumerate(ads_list):
        ad_id = int(item.get("id") or (idx + 1))
        name = (item.get("name") or "").strip()
        desc = (item.get("description") or "").strip()
        sales_text = (item.get("salesText") or "").strip()
        direct_price = item.get("price")
        category_name = item.get("categories", [{}])[0].get("name") if item.get("categories") else None
        images = item.get("images", {})
        image_url = images.get("medium") or images.get("small")
        page_num, is_front = resolve_flyer_page(name, desc, category_name, flipp_page_map)

        try:
            dp_val = float(direct_price) if direct_price is not None and direct_price != "" else None
        except (ValueError, TypeError):
            dp_val = None
        promo_info = PromoExtractor.extract_promo(sales_text, [name, desc], price=dp_val)
        products = details_cache.get(ad_id, [])
        clean_parent_name = clean_sales_notes(normalize_text(name)) or normalize_text(name)

        if products:
            normalized_deals.extend(
                _build_disambiguated_deals(
                    ad_id=ad_id,
                    flyer_id=flyer_id,
                    page_num=page_num,
                    is_front=is_front,
                    name=name,
                    sales_text=sales_text,
                    direct_price=direct_price,
                    image_url=image_url,
                    promo_info=promo_info,
                    clean_parent_name=clean_parent_name,
                    parent_cat=infer_category(clean_parent_name) or category_name,
                    products=products,
                )
            )
            continue

        clean_item_name = normalize_text(name)
        adv_price = dp_val
        if promo_info:
            eff_price = PromoExtractor.calculate_effective_price(promo_info, base_price=adv_price)
            if eff_price is not None:
                adv_price = eff_price
        if adv_price is None and sales_text:
            m_price = re.search(r"\$(\d+(?:\.\d{2})?)", sales_text)
            if m_price:
                adv_price = float(m_price.group(1))
        if adv_price is not None and adv_price > 150.0:
            adv_price = None

        flyer_item = FlyerItem(
            id=ad_id,
            flyer_id=flyer_id,
            name=clean_item_name,
            price=adv_price,
            original_price=None,
            pre_price_text=sales_text,
            post_price_text=desc,
            description=desc,
            brand=item.get("brand"),
            page_number=page_num,
            is_front_page=is_front,
            cutout_image_url=image_url,
            clean_image_url=image_url,
        )
        for norm_item in normalizer.disaggregate_and_normalize(flyer_item):
            norm_item.source_type = "giant_grid_api"
            norm_item.is_trusted = True
            norm_item.ad_title = clean_item_name
            if not norm_item.category and category_name:
                norm_item.category = category_name
            normalized_deals.append(norm_item)
    return normalized_deals
