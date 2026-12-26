"""
Historical observation resolution and promotional episode clustering for DealAnalyzer.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from .analyzer_models import PromoEpisode
from .database import DealsDatabase
from .normalizer.cleaner import is_generic_placeholder
from .stores import resolve_metro_area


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


def _same_metro(obs: Dict[str, Any], target_metro: Optional[str]) -> bool:
    if not target_metro:
        return True
    obs_metro = obs.get("metro_area") or resolve_metro_area(
        postal_code=obs.get("postal_code"),
        merchant=obs.get("merchant"),
    )
    return obs_metro == target_metro


def compute_dual_scope_metrics(
    *,
    current_price: Optional[float],
    deal_record: Dict[str, Any],
    history: List[Dict[str, Any]],
    target_flyer_id: Optional[int],
    current_valid_from: str,
    merchant: str,
) -> Dict[str, Any]:
    """Compute Area/Metro ATL vs. Store ATL metadata without crossing metro boundaries."""
    target_metro = deal_record.get("metro_area") or resolve_metro_area(
        postal_code=deal_record.get("postal_code"),
        merchant=merchant,
    )
    cur_u_size = deal_record.get("unit_size")
    cur_u_type = deal_record.get("unit_type")

    def _compatible(h: Dict[str, Any]) -> bool:
        if h.get("flyer_id") == target_flyer_id or h.get("advertised_price") is None:
            return False
        if current_valid_from and (h.get("valid_from") or "")[:10] >= current_valid_from:
            return False
        if not (cur_u_size and cur_u_type):
            return True
        h_size, h_type = h.get("unit_size"), h.get("unit_type")
        return True if (h_size is None or h_type is None) else (h_size == cur_u_size and h_type == cur_u_type)

    area_obs = [h for h in history if _compatible(h) and _same_metro(h, target_metro)]
    store_obs = [
        h for h in area_obs
        if merchant and (h.get("merchant") or "").strip().lower() == merchant
    ]

    area_min: Optional[float] = None
    area_avg: Optional[float] = None
    area_best_merchant: Optional[str] = None
    if area_obs:
        best_row = min(area_obs, key=lambda r: r["advertised_price"])
        area_min = float(best_row["advertised_price"])
        area_avg = round(sum(float(r["advertised_price"]) for r in area_obs) / len(area_obs), 2)
        area_best_merchant = best_row.get("merchant")

    store_min = min((float(r["advertised_price"]) for r in store_obs), default=None)

    is_area_atl = False
    is_store_atl = False
    if current_price is not None and current_price > 0:
        is_area_atl = bool(area_obs and current_price <= (area_min + 0.005))
        is_store_atl = bool(store_obs and store_min is not None and current_price <= (store_min + 0.005))

    if is_area_atl and is_store_atl:
        scope = "area_and_store"
    elif is_area_atl:
        scope = "area_only"
    elif is_store_atl:
        scope = "store_only"
    else:
        scope = None

    return {
        "area_historical_min": area_min,
        "area_historical_avg": area_avg,
        "area_best_merchant": area_best_merchant,
        "is_area_atl": is_area_atl,
        "is_store_atl": is_store_atl,
        "atl_scope": scope,
    }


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

    target_metro = deal_record.get("metro_area") or resolve_metro_area(
        postal_code=deal_record.get("postal_code"),
        merchant=merchant,
    )
    if merchant:
        same_merchant_obs = [
            h for h in past_obs
            if (h.get("merchant") or "").strip().lower() == merchant
            and _same_metro(h, target_metro)
            and _compatible_size(h)
        ]
        if same_merchant_obs:
            past_obs = same_merchant_obs
        elif cur_u_size and cur_u_type:
            # Never cross metro boundaries (e.g. TX vs PA) when falling back across banners
            past_obs = [
                h for h in past_obs
                if _same_metro(h, target_metro)
                and h.get("unit_size") == cur_u_size
                and h.get("unit_type") == cur_u_type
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
