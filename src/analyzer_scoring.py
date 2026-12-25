"""Pure promotional deal scoring helpers returning DealEvaluation records."""

from typing import Any, Dict, List, Optional

from contracts.badges import BadgeKey
from .analyzer_models import DealEvaluation
from .badges import POINTS_REDEMPTION_POLICY
from .promo_extractor import PromoExtractor


def _build_eval(
    deal_record: Dict[str, Any],
    *,
    product_id: int,
    canonical_name: str,
    current_price: Optional[float],
    unit_price: Optional[float],
    badge: str,
    summary_reason: str,
    unit_type: Optional[str],
    category: Optional[str],
    cat_min_unit: Optional[float],
    cat_avg_unit: Optional[float],
    promo_type: str,
    promo_detail: Optional[str],
    qualifying_qty: int,
    base_price: Optional[float],
    raw_deal_id: Optional[int],
    ad_id: Optional[str],
    raw_title: Optional[str],
    image_url: Optional[str],
    past_obs: List[Dict[str, Any]],
    points_cost: Optional[int] = None,
    points_saved_value: Optional[float] = None,
    points_rate_cents: Optional[float] = None,
) -> DealEvaluation:
    """Construct a DealEvaluation with consistent metadata fields for synthetic promo scores."""
    return DealEvaluation(
        deal_id=deal_record.get("id", 0),
        product_id=product_id,
        canonical_name=canonical_name,
        brand=deal_record.get("brand"),
        current_price=current_price,
        unit_price=unit_price,
        page_number=deal_record.get("page_number", 1),
        is_front_page=bool(deal_record.get("is_front_page", 1)),
        historical_min=current_price,
        historical_avg=current_price,
        historical_max=current_price,
        past_observations_count=len(past_obs),
        diff_pct_vs_avg=0.0,
        badge=badge,
        summary_reason=summary_reason,
        unit_size=deal_record.get("unit_size"),
        unit_type=unit_type,
        category=category,
        category_min_unit_price=round(cat_min_unit, 4) if cat_min_unit is not None else None,
        category_avg_unit_price=round(cat_avg_unit, 4) if cat_avg_unit is not None else None,
        promo_type=promo_type,
        promo_detail=promo_detail,
        qualifying_qty=qualifying_qty,
        base_price=base_price,
        raw_deal_id=raw_deal_id,
        ad_id=ad_id,
        ad_title=deal_record.get("ad_title"),
        raw_title=raw_title,
        image_url=image_url,
        points_cost=points_cost,
        points_saved_value=points_saved_value,
        points_rate_cents=points_rate_cents,
    )


def evaluate_points_redemption(
    deal_record, product_id, canonical_name, base_price, promo_info,
    point_value, cat_min_unit, cat_avg_unit, promo_type, promo_detail,
    qualifying_qty, raw_deal_id, ad_id, raw_title, image_url, past_obs,
    merchant: Optional[str] = None,
) -> DealEvaluation:
    loyalty = PromoExtractor.get_loyalty_config(merchant=merchant, text=raw_title or promo_detail or "")
    pts_label = loyalty["point_name"]

    pts = promo_info.points_cost or 0
    saved = promo_info.points_saved_val or base_price or deal_record.get("advertised_price")
    yield_val = (saved / pts) if (saved and pts > 0) else None
    yield_cents = (yield_val * 100) if yield_val else None
    unit_size = deal_record.get("unit_size")

    policy = POINTS_REDEMPTION_POLICY
    if pts <= policy["freebie_max_points"] or (
        yield_val is not None and yield_val >= policy["freebie_min_yield_per_pt"]
    ):
        badge = BadgeKey.POINTS_FREEBIE.value
        cur_price = 0.0
        u_price = 0.0
        val_str = f" (Save ${saved:.2f} • {yield_cents:.1f}¢/pt)" if (saved and pts > 0) else ""
        summary_reason = f"🪙 FREE with {pts} {pts_label}{val_str}"
    elif (
        yield_val is not None
        and yield_val >= (point_value * policy["high_yield_avg_multiplier"])
        and yield_val >= policy["high_yield_min_per_pt"]
    ):
        badge = BadgeKey.POINTS_DEAL.value
        cur_price = round(pts * policy["cash_base_point_value"], 2)
        u_price = round(cur_price / unit_size, 4) if (unit_size and unit_size > 0) else None
        summary_reason = f"🪙 High-Yield Points Deal: {pts} {pts_label} for ${saved:.2f} value ({yield_cents:.1f}¢/pt vs {point_value*100:.1f}¢ avg)"
    else:
        badge = BadgeKey.POINTS_REDEMPTION.value
        cur_price = round(pts * policy["cash_base_point_value"], 2) if pts > 0 else (saved or 0.0)
        u_price = round(cur_price / unit_size, 4) if (unit_size and unit_size > 0) else None
        val_str = f" for ${saved:.2f} value ({yield_cents:.1f}¢/pt)" if (saved and pts > 0) else ""
        summary_reason = f"🪙 Points Redemption: {pts} {pts_label}{val_str}"

    return _build_eval(
        deal_record,
        product_id=product_id,
        canonical_name=canonical_name,
        current_price=cur_price,
        unit_price=u_price,
        badge=badge,
        summary_reason=summary_reason,
        unit_type=deal_record.get("unit_type"),
        category=deal_record.get("category"),
        cat_min_unit=cat_min_unit,
        cat_avg_unit=cat_avg_unit,
        promo_type=promo_type,
        promo_detail=promo_detail,
        qualifying_qty=qualifying_qty,
        base_price=base_price,
        raw_deal_id=raw_deal_id,
        ad_id=ad_id,
        raw_title=raw_title,
        image_url=image_url,
        past_obs=past_obs,
        points_cost=pts if pts > 0 else None,
        points_saved_value=round(saved, 2) if saved is not None else None,
        points_rate_cents=round(yield_cents, 1) if yield_cents is not None else None,
    )


def evaluate_points_bonus(
    deal_record, product_id, canonical_name, current_price, promo_info,
    point_value, unit_price, unit_type, category, cat_min_unit, cat_avg_unit,
    promo_type, promo_detail, qualifying_qty, base_price, raw_deal_id, ad_id,
    raw_title, image_url, past_obs,
    merchant: Optional[str] = None,
) -> DealEvaluation:
    loyalty = PromoExtractor.get_loyalty_config(merchant=merchant, text=raw_title or promo_detail or "")
    pts_label = loyalty["point_name"]
    rew_label = loyalty["reward_label"]

    pts = promo_info.points_bonus or 0
    spend = promo_info.spend_threshold
    rew = promo_info.est_reward_val or (pts * point_value)
    net_p = promo_info.est_net_price or (round(spend - rew, 2) if spend else None)
    if net_p is not None:
        current_price = net_p
    if promo_info.points_multiplier:
        mult = int(promo_info.points_multiplier)
        pct_back = round(mult * point_value * 100, 1)
        reason_pts = f"🪙 Earn {mult}X {pts_label} (~{pct_back}% back in {rew_label} @ {point_value*100:.2f}¢/pt) [Est. with Points Reward]"
    elif spend and net_p:
        reason_pts = f"🪙 Est. Net ${net_p:.2f} after ~${rew:.2f} in {pts_label} reward (${spend:.0f} spend, {pts} pts @ {point_value*100:.2f}¢/pt) [Est. with Points Reward]"
    else:
        reason_pts = f"🪙 {pts} {pts_label} (~${rew:.2f} reward value @ {point_value*100:.2f}¢/pt) [Est. with Points Reward]"

    return _build_eval(
        deal_record,
        product_id=product_id,
        canonical_name=canonical_name,
        current_price=current_price,
        unit_price=unit_price,
        badge=BadgeKey.POINTS_REWARD.value,
        summary_reason=reason_pts,
        unit_type=unit_type,
        category=category,
        cat_min_unit=cat_min_unit,
        cat_avg_unit=cat_avg_unit,
        promo_type=promo_type,
        promo_detail=promo_detail,
        qualifying_qty=qualifying_qty,
        base_price=base_price,
        raw_deal_id=raw_deal_id,
        ad_id=ad_id,
        raw_title=raw_title,
        image_url=image_url,
        past_obs=past_obs,
    )


def evaluate_spend_save(
    deal_record, product_id, canonical_name, unit_price, unit_type,
    category, cat_min_unit, cat_avg_unit, promo_type, promo_detail,
    qualifying_qty, raw_deal_id, ad_id, raw_title, image_url, past_obs,
    promo_info,
) -> DealEvaluation:
    save_a = promo_info.coupon_discount or 0.0
    spend_a = promo_info.spend_threshold or 0.0
    pct = int((save_a / spend_a) * 100) if (save_a and spend_a) else 0

    adv_p = deal_record.get("advertised_price")
    if adv_p is not None and adv_p > 0:
        discount_pct = (save_a / spend_a) if (spend_a > 0 and save_a > 0) else 0.0
        effective_item_price = max(0.0, round(adv_p * (1.0 - discount_pct) + 1e-9, 2))
        u_size = deal_record.get("unit_size")
        item_unit_price = round(effective_item_price / u_size, 4) if (u_size and u_size > 0) else unit_price
        price_to_use = effective_item_price
    else:
        price_to_use = None
        item_unit_price = None

    return _build_eval(
        deal_record,
        product_id=product_id,
        canonical_name=canonical_name,
        current_price=price_to_use,
        unit_price=item_unit_price,
        badge=BadgeKey.SPEND_SAVE.value,
        summary_reason=f"🏷️ Save ${save_a:.2f} when you spend ${spend_a:.2f} ({pct}% off participating items)",
        unit_type=unit_type,
        category=category,
        cat_min_unit=cat_min_unit,
        cat_avg_unit=cat_avg_unit,
        promo_type=promo_type,
        promo_detail=promo_detail,
        qualifying_qty=qualifying_qty,
        base_price=adv_p,
        raw_deal_id=raw_deal_id,
        ad_id=ad_id,
        raw_title=raw_title,
        image_url=image_url,
        past_obs=past_obs,
    )


def evaluate_percent_off(
    deal_record, product_id, canonical_name, base_price, promo_info,
    unit_type, category, cat_min_unit, cat_avg_unit, promo_type,
    promo_detail, qualifying_qty, raw_deal_id, ad_id, raw_title,
    image_url, past_obs,
) -> DealEvaluation:
    pct = promo_info.discount_pct or 0.0
    eff_p = round(base_price * (1.0 - pct / 100.0), 2) if (base_price and base_price > 0) else None
    unit_p = round(eff_p / deal_record.get("unit_size"), 4) if (eff_p and deal_record.get("unit_size")) else None
    reason = f"🏷️ {int(pct)}% Off regular ${base_price:.2f} -> Net ${eff_p:.2f}" if (base_price and eff_p) else f"🏷️ {int(pct)}% Off"

    return _build_eval(
        deal_record,
        product_id=product_id,
        canonical_name=canonical_name,
        current_price=eff_p,
        unit_price=unit_p,
        badge=BadgeKey.PERCENT_OFF.value,
        summary_reason=reason,
        unit_type=unit_type,
        category=category,
        cat_min_unit=cat_min_unit,
        cat_avg_unit=cat_avg_unit,
        promo_type=promo_type,
        promo_detail=promo_detail,
        qualifying_qty=qualifying_qty,
        base_price=base_price,
        raw_deal_id=raw_deal_id,
        ad_id=ad_id,
        raw_title=raw_title,
        image_url=image_url,
        past_obs=past_obs,
    )
