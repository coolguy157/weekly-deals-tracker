"""
Historical observation resolution and promotional episode clustering for DealAnalyzer.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from .analyzer_models import PromoEpisode
from .database import DealsDatabase
from .normalizer.cleaner import is_generic_placeholder


def parse_date(date_str: Optional[str]) -> datetime:
    """Parse an ISO date prefix (YYYY-MM-DD), returning datetime.min on missing/invalid input."""
    if not date_str:
        return datetime.min
    try:
        return datetime.strptime(date_str[:10], "%Y-%m-%d")
    except Exception:
        return datetime.min


def cluster_episodes(
    observations: List[Dict[str, Any]],
    max_episode_gap_days: int = 10,
) -> List[PromoEpisode]:
    """Group contiguous circular observations with the same price into a single promotional episode."""
    valid_obs = [obs for obs in observations if obs.get("advertised_price") is not None]
    if not valid_obs:
        return []

    sorted_obs = sorted(valid_obs, key=lambda o: parse_date(o.get("valid_from") or o.get("recorded_at")))
    episodes: List[PromoEpisode] = []

    for obs in sorted_obs:
        price = obs["advertised_price"]
        obs_start = parse_date(obs.get("valid_from") or obs.get("recorded_at"))
        obs_trusted = bool(obs.get("is_trusted", 1))

        if not episodes:
            episodes.append(
                PromoEpisode(
                    price=price,
                    unit_price=obs.get("unit_price"),
                    valid_from=obs.get("valid_from") or "",
                    valid_to=obs.get("valid_to") or "",
                    promo_type=obs.get("promo_type") or "standard",
                    observations_count=1,
                    is_trusted=obs_trusted,
                )
            )
            continue

        last_ep = episodes[-1]
        last_end = parse_date(last_ep.valid_to or last_ep.valid_from)
        days_gap = (obs_start - last_end).days if (obs_start != datetime.min and last_end != datetime.min) else 999

        # Same price and contiguous within max_episode_gap_days
        if abs(price - last_ep.price) < 0.005 and 0 <= days_gap <= max_episode_gap_days:
            last_ep.valid_to = obs.get("valid_to") or last_ep.valid_to
            last_ep.observations_count += 1
            if obs_trusted:
                last_ep.is_trusted = True
            if obs.get("promo_type") in ("doorbuster", "outlier"):
                last_ep.promo_type = obs.get("promo_type")
        else:
            episodes.append(
                PromoEpisode(
                    price=price,
                    unit_price=obs.get("unit_price"),
                    valid_from=obs.get("valid_from") or "",
                    valid_to=obs.get("valid_to") or "",
                    promo_type=obs.get("promo_type") or "standard",
                    observations_count=1,
                    is_trusted=obs_trusted,
                )
            )

    return episodes


def resolve_history_observations(
    db: DealsDatabase,
    deal_record: Dict[str, Any],
    target_flyer_id: Optional[int],
    current_valid_from: str,
    merchant: str,
    history_override: Optional[List[Dict[str, Any]]],
    ad_title_cache: Optional[Dict[Any, List[Dict[str, Any]]]],
    group_history_cache: Optional[Dict[Any, List[Dict[str, Any]]]],
    preloaded_group_histories: Optional[Dict[str, List[Dict[str, Any]]]],
) -> List[Dict[str, Any]]:
    """Resolve comparable prior observations across SKU, ad_title, and canonical family."""
    product_id = deal_record["product_id"]
    history = history_override if history_override is not None else db.get_product_price_history(product_id)

    past_obs = [
        h for h in history
        if h.get("flyer_id") != target_flyer_id
        and (not current_valid_from or (h.get("valid_from") or "")[:10] < current_valid_from)
        and h.get("advertised_price") is not None
    ]

    cur_u_size = deal_record.get("unit_size")
    cur_u_type = deal_record.get("unit_type")

    def _compatible_size(h: Dict[str, Any]) -> bool:
        if not (cur_u_size and cur_u_type):
            return True
        h_size = h.get("unit_size")
        h_type = h.get("unit_type")
        if h_size is None or h_type is None:
            return True
        return h_size == cur_u_size and h_type == cur_u_type

    if merchant:
        same_merchant_obs = [
            h for h in past_obs
            if (h.get("merchant") or "").strip().lower() == merchant
            and _compatible_size(h)
        ]
        if same_merchant_obs:
            past_obs = same_merchant_obs
        elif cur_u_size and cur_u_type:
            past_obs = [
                h for h in past_obs
                if h.get("unit_size") == cur_u_size and h.get("unit_type") == cur_u_type
            ]
        else:
            past_obs = []

    ad_title = (deal_record.get("ad_title") or "").strip()
    if not past_obs and ad_title and not is_generic_placeholder(ad_title):
        if ad_title_cache is not None:
            cache_key = (ad_title.lower(), target_flyer_id, current_valid_from, merchant)
            if cache_key not in ad_title_cache:
                ad_title_cache[cache_key] = db.get_ad_title_price_history(
                    ad_title,
                    target_flyer_id=target_flyer_id,
                    current_valid_from=current_valid_from,
                    merchant=merchant,
                )
            parent_past = ad_title_cache[cache_key]
        else:
            parent_past = db.get_ad_title_price_history(
                ad_title,
                target_flyer_id=target_flyer_id,
                current_valid_from=current_valid_from,
                merchant=merchant,
            )
        if parent_past:
            past_obs = parent_past

    if not past_obs:
        group_key, _ = db._compute_history_group_key(deal_record)
        if group_key and not is_generic_placeholder(group_key):
            if preloaded_group_histories is not None:
                family_past = preloaded_group_histories.get(group_key.lower(), [])
            elif group_history_cache is not None:
                g_cache_key = (group_key.lower(), target_flyer_id, current_valid_from, merchant)
                if g_cache_key not in group_history_cache:
                    group_history_cache[g_cache_key] = db.get_group_price_history(
                        deal_record,
                        target_flyer_id=target_flyer_id,
                        current_valid_from=current_valid_from,
                        merchant=merchant,
                    )
                family_past = group_history_cache[g_cache_key]
            else:
                family_past = db.get_group_price_history(
                    deal_record,
                    target_flyer_id=target_flyer_id,
                    current_valid_from=current_valid_from,
                    merchant=merchant,
                )
            if family_past:
                past_obs = family_past
    return past_obs
