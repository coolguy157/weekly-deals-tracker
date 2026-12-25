"""
Core price-evaluation branches (unpriced, first-seen, and historical) for DealAnalyzer.
"""

import math
from datetime import datetime
from typing import Any, Dict, List

from contracts.badges import BadgeKey
from contracts.promo_types import BASELINE_EXCLUDED_PROMO_TYPES
from .analyzer_history import cluster_episodes, parse_date
from .analyzer_models import DealEvaluation
from .normalizer.cleaner import is_generic_placeholder


def evaluate_unpriced_deal(
    deal_record: Dict[str, Any],
    product_id: int,
    canonical_name: str,
    unit_price: Any,
    unit_type: Any,
    category: str,
    cat_min_unit: Any,
    cat_avg_unit: Any,
    promo_type: Any,
    promo_detail: Any,
    qualifying_qty: Any,
    base_price: Any,
    raw_deal_id: Any,
    ad_id: Any,
    raw_title: Any,
    image_url: Any,
    past_obs: List[Dict[str, Any]],
) -> DealEvaluation:
    """Evaluate a circular deal that has no numeric advertised price."""
    unpriced_reason = "Price not listed numerically in circular"
    if promo_detail:
        unpriced_reason = f"Promo: {promo_detail} (needs shelf price to compute unit cost)"
    return DealEvaluation(
        deal_id=deal_record.get("id", 0),
        product_id=product_id,
        canonical_name=canonical_name,
        brand=deal_record.get("brand"),
        current_price=None,
        unit_price=unit_price,
        page_number=deal_record.get("page_number", 1),
        is_front_page=bool(deal_record.get("is_front_page", 1)),
        historical_min=None,
        historical_avg=None,
        historical_max=None,
        past_observations_count=len(past_obs),
        diff_pct_vs_avg=None,
        badge=BadgeKey.SEE_AD.value,
        summary_reason=unpriced_reason,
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
    )


def evaluate_first_seen_deal(
    deal_record: Dict[str, Any],
    product_id: int,
    current_price: Any,
    unit_price: Any,
    unit_type: Any,
    category: str,
    cat_min_unit: Any,
    cat_avg_unit: Any,
    promo_type: Any,
    promo_detail: Any,
    qualifying_qty: Any,
    base_price: Any,
    raw_deal_id: Any,
    ad_id: Any,
    raw_title: Any,
    image_url: Any,
    promo_note: str,
    cat_note: str,
) -> DealEvaluation:
    """Evaluate a priced deal with no prior historical observations."""
    first_badge = "FIRST_SEEN"
    first_reason = f"First time tracked in circular database{promo_note}{cat_note}"
    if cat_min_unit is not None and cat_avg_unit is not None and unit_price is not None:
        if unit_price <= (cat_min_unit + 0.005):
            first_badge = BadgeKey.FIRST_SEEN.value
            first_reason = f"🌟 Best {category} price! ${unit_price:.2f}/{unit_type} (lowest across all brands){promo_note}"
        elif unit_price <= (cat_avg_unit * 0.85):
            first_badge = BadgeKey.BEAT_AVERAGE.value
            diff_cat = abs(int(((unit_price - cat_avg_unit) / cat_avg_unit) * 100.0))
            first_reason = f"🔥 Great value! {diff_cat}% below {category} category avg of ${cat_avg_unit:.2f}/{unit_type}{promo_note}"
        elif unit_price <= (cat_avg_unit * 1.15):
            first_badge = BadgeKey.STANDARD_DEAL.value
            first_reason = f"Standard deal within normal range for {category} (${unit_price:.2f}/{unit_type} vs ${cat_avg_unit:.2f} avg){promo_note}"
        else:
            first_badge = BadgeKey.FIRST_SEEN.value
            diff_cat = int(((unit_price - cat_avg_unit) / cat_avg_unit) * 100.0)
            first_reason = f"First time tracked in circular database ({category} avg: ${cat_avg_unit:.2f}/{unit_type}, +{diff_cat}%){promo_note}"

    return DealEvaluation(
        deal_id=deal_record.get("id", 0),
        product_id=product_id,
        canonical_name=deal_record.get("canonical_name", ""),
        brand=deal_record.get("brand"),
        current_price=current_price,
        unit_price=unit_price,
        page_number=deal_record.get("page_number", 1),
        is_front_page=bool(deal_record.get("is_front_page", 1)),
        historical_min=current_price,
        historical_avg=current_price,
        historical_max=current_price,
        past_observations_count=0,
        diff_pct_vs_avg=0.0,
        badge=first_badge,
        summary_reason=first_reason,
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
    )


def evaluate_historical_deal(
    deal_record: Dict[str, Any],
    product_id: int,
    canonical_name: str,
    current_price: float,
    unit_price: Any,
    unit_type: Any,
    category: str,
    cat_min_unit: Any,
    cat_avg_unit: Any,
    promo_type: Any,
    promo_detail: Any,
    qualifying_qty: Any,
    base_price: Any,
    raw_deal_id: Any,
    ad_id: Any,
    raw_title: Any,
    image_url: Any,
    promo_note: str,
    cat_note: str,
    past_obs: List[Dict[str, Any]],
    current_valid_from: str,
    max_episode_gap_days: int = 10,
) -> DealEvaluation:
    """Evaluate a priced deal against its clustered, time-decayed historical promo baseline."""
    episodes = cluster_episodes(past_obs, max_episode_gap_days=max_episode_gap_days)
    past_prices = [h["advertised_price"] for h in past_obs]
    h_min = min(past_prices)
    h_max = max(past_prices)

    baseline_episodes = [
        ep for ep in episodes if ep.promo_type not in BASELINE_EXCLUDED_PROMO_TYPES
    ]
    if not baseline_episodes:
        baseline_episodes = episodes

    b_min = min(ep.price for ep in baseline_episodes)
    b_max = max(ep.price for ep in baseline_episodes)

    # Time-decayed baseline average:
    # Weights recent promotional episodes more heavily than older ones to account for
    # inflation and macro price drift, with an exponential half-life of 90 days.
    # Untrusted backfill records receive an additional 0.5x discount to phase them out over time.
    curr_dt = parse_date(current_valid_from)
    if curr_dt == datetime.min:
        curr_dt = datetime.now()

    weights = []
    for ep in baseline_episodes:
        ep_dt = parse_date(ep.valid_to or ep.valid_from)
        days_ago = max(0, (curr_dt - ep_dt).days) if ep_dt != datetime.min else 0
        w = math.pow(0.5, days_ago / 90.0)
        if not getattr(ep, "is_trusted", True):
            w *= 0.5
        weights.append(w)

    total_weight = sum(weights)
    if total_weight > 0:
        b_avg = sum(ep.price * w for ep, w in zip(baseline_episodes, weights, strict=False)) / total_weight
    else:
        b_avg = sum(ep.price for ep in baseline_episodes) / len(baseline_episodes)

    diff_vs_avg = ((current_price - b_avg) / b_avg) * 100.0 if b_avg > 0 else 0.0

    sorted_past = sorted(past_obs, key=lambda o: parse_date(o.get("valid_from") or o.get("recorded_at")))
    last_obs = sorted_past[-1]
    last_end = parse_date(last_obs.get("valid_to") or last_obs.get("valid_from"))
    curr_start = parse_date(current_valid_from)
    days_since_last = (curr_start - last_end).days if (curr_start != datetime.min and last_end != datetime.min) else 999
    is_contiguous_continuation = (
        abs(current_price - last_obs["advertised_price"]) < 0.005
        and 0 <= days_since_last <= max_episode_gap_days
    )

    badge = "STANDARD_DEAL"
    reason = f"Past sale range: ${b_min:.2f} - ${b_max:.2f} (avg ${b_avg:.2f}){promo_note}{cat_note}"
    has_price_variation = (h_max - h_min) >= 0.05
    is_generic_placeholder_item = is_generic_placeholder(canonical_name)

    if is_generic_placeholder_item:
        badge = BadgeKey.STANDARD_DEAL.value
        reason = f"Unbranded/assorted circular promo (${current_price:.2f}){promo_note}{cat_note}"
    elif is_contiguous_continuation:
        if current_price <= h_min and has_price_variation:
            badge = BadgeKey.MATCHES_ATL.value
            reason = f"🌟 Multi-week sale at All-Time Low (${h_min:.2f}){promo_note}{cat_note}"
        else:
            badge = BadgeKey.CYCLE_REFRESH.value
            reason = f"🔄 Ongoing multi-week promotion (${current_price:.2f}){promo_note}{cat_note}"
    elif current_price < (h_min - 0.005):
        diff_min = ((current_price - h_min) / h_min) * 100.0
        if round(abs(diff_min)) >= 1 and (h_min - current_price) >= 0.03:
            badge = BadgeKey.NEW_ALL_TIME_LOW.value
            reason = f"🌟 New All-Time Low! {abs(diff_min):.1f}% below past low of ${h_min:.2f}{promo_note}{cat_note}"
        else:
            badge = BadgeKey.MATCHES_ATL.value
            reason = f"🌟 Matches All-Time Low (${h_min:.2f}){promo_note}{cat_note}"
    elif abs(current_price - h_min) <= 0.005:
        if has_price_variation:
            badge = BadgeKey.MATCHES_ATL.value
            reason = f"🌟 Matches All-Time Low (${h_min:.2f}){promo_note}{cat_note}"
        else:
            badge = BadgeKey.CYCLE_REFRESH.value
            reason = f"🔄 Standard promo cycle (typical: ${h_min:.2f}){promo_note}{cat_note}"
    elif current_price <= (b_avg * 0.85):
        badge = BadgeKey.BEAT_AVERAGE.value
        reason = f"🔥 {abs(diff_vs_avg):.1f}% below historical average of ${b_avg:.2f}{promo_note}{cat_note}"
    elif current_price <= b_avg or abs(current_price - b_min) < 0.05:
        badge = BadgeKey.CYCLE_REFRESH.value
        if abs(b_min - b_max) < 0.01:
            reason = f"🔄 Standard promo cycle (typical: ${b_min:.2f}){promo_note}{cat_note}"
        else:
            reason = f"🔄 Standard promo cycle (typical: ${b_min:.2f} - ${b_avg:.2f}){promo_note}{cat_note}"
    elif current_price > (b_avg * 1.15) or current_price > b_max:
        badge = BadgeKey.PRICE_HIKE.value
        reason = f"⚠️ Higher than typical promo average (+{diff_vs_avg:.1f}% vs avg ${b_avg:.2f}){promo_note}{cat_note}"

    return DealEvaluation(
        deal_id=deal_record.get("id", 0),
        product_id=product_id,
        canonical_name=deal_record.get("canonical_name", ""),
        brand=deal_record.get("brand"),
        current_price=current_price,
        unit_price=unit_price,
        page_number=deal_record.get("page_number", 1),
        is_front_page=bool(deal_record.get("is_front_page", 1)),
        historical_min=round(h_min, 2),
        historical_avg=round(b_avg, 2),
        historical_max=round(h_max, 2),
        past_observations_count=len(past_prices),
        diff_pct_vs_avg=round(diff_vs_avg, 1),
        badge=badge,
        summary_reason=reason,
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
    )
