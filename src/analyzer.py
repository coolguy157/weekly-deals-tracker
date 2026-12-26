"""
Deal intelligence and historical price trend analyzer.
"""

from typing import List, Optional, Dict, Any, Tuple
from datetime import datetime
from contracts.badges import BadgeKey
from contracts.promo_types import COUPON_PROMO_TYPES, PromoType
from .analyzer_evaluators import (
    evaluate_first_seen_deal,
    evaluate_historical_deal,
    evaluate_unpriced_deal,
)
from .analyzer_history import (
    cluster_episodes,
    compute_dual_scope_metrics,
    parse_date,
    resolve_history_observations,
)
from .analyzer_models import DealEvaluation, PromoEpisode
from .analyzer_scoring import (
    evaluate_percent_off,
    evaluate_points_bonus,
    evaluate_points_redemption,
    evaluate_spend_save,
)
from .database import DealsDatabase
from .stores import get_default_merchant

__all__ = ["DealAnalyzer", "DealEvaluation", "PromoEpisode"]


class DealAnalyzer:
    """Calculates deal quality scores, All-Time Lows (ATL), and historical discounts."""

    def __init__(self, db: DealsDatabase, max_episode_gap_days: int = 10):
        self.db = db
        self.max_episode_gap_days = max_episode_gap_days

    @staticmethod
    def _parse_date(date_str: Optional[str]) -> datetime:
        return parse_date(date_str)

    def cluster_episodes(self, observations: List[Dict[str, Any]]) -> List[PromoEpisode]:
        """Group contiguous circular observations with the same price into a single promotional episode."""
        return cluster_episodes(observations, max_episode_gap_days=self.max_episode_gap_days)

    def _resolve_history_observations(
        self,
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
        return resolve_history_observations(
            self.db,
            deal_record,
            target_flyer_id,
            current_valid_from,
            merchant,
            history_override,
            ad_title_cache,
            group_history_cache,
            preloaded_group_histories,
        )

    def _compute_category_benchmark(
        self,
        category: Optional[str],
        unit_price: Optional[float],
        unit_type: Optional[str],
        target_flyer_id: Optional[int],
        current_valid_from: str,
        flyer_cat_mins: Optional[Dict[Tuple[str, str], float]],
        cat_cache: Optional[Dict[Tuple[str, str], List[Dict[str, Any]]]],
    ) -> Tuple[Optional[float], Optional[float], str]:
        """Compute (cat_min_unit, cat_avg_unit, cat_note) across brands."""
        if not (category and unit_price is not None and unit_type):
            return None, None, ""
        cat_key = (category.lower(), unit_type.lower())
        if cat_cache is not None and cat_key in cat_cache:
            cat_past_obs = cat_cache[cat_key]
        else:
            cat_history = self.db.get_commodity_unit_price_history(category, unit_type=unit_type)
            cat_past_obs = [
                h for h in cat_history
                if h.get("flyer_id") != target_flyer_id
                and (not current_valid_from or (h.get("valid_from") or "")[:10] < current_valid_from)
                and h.get("unit_price") is not None
            ]
            if cat_cache is not None:
                cat_cache[cat_key] = cat_past_obs

        cat_unit_prices = [h["unit_price"] for h in cat_past_obs] if cat_past_obs else []
        f_min = flyer_cat_mins.get(cat_key) if flyer_cat_mins else None
        if f_min is not None:
            cat_unit_prices = list(cat_unit_prices) + [f_min]
        if not cat_unit_prices:
            return None, None, ""

        cat_min_unit = min(cat_unit_prices)
        cat_avg_unit = sum(cat_unit_prices) / len(cat_unit_prices)
        if unit_price <= (cat_min_unit + 0.005):
            cat_note = f" • 🏆 Best {category} price/{unit_type} across all brands"
        elif unit_price <= (cat_avg_unit * 0.85):
            diff_cat = abs(int(((unit_price - cat_avg_unit) / cat_avg_unit) * 100.0))
            cat_note = f" • 🔥 {diff_cat}% below {category} category avg"
        elif unit_price > (cat_avg_unit * 1.15):
            diff_cat = int(((unit_price - cat_avg_unit) / cat_avg_unit) * 100.0)
            cat_note = f" • ⚠️ Above {category} category avg (+{diff_cat}%)"
        else:
            cat_note = ""
        return cat_min_unit, cat_avg_unit, cat_note

    @staticmethod
    def _format_promo_note(
        promo_type: str,
        promo_detail: Optional[str],
        promo_info: Any,
        base_price: Optional[float],
        qualifying_qty: int,
        point_value: float,
        merchant: str,
        raw_title: str,
    ) -> str:
        """Build the concise promotional suffix note for deal evaluation summaries."""
        if promo_type == PromoType.BOGO.value:
            base_str = f" (Base ${base_price:.2f})" if base_price else ""
            return f" • [{promo_detail or 'BOGO Free'}{base_str}]"
        if promo_type == PromoType.POINTS_BONUS.value and promo_info and promo_info.points_multiplier:
            from .promo_extractor import PromoExtractor
            mult = int(promo_info.points_multiplier)
            pct_back = round(mult * point_value * 100, 1)
            loyalty = PromoExtractor.get_loyalty_config(merchant=merchant, text=raw_title or promo_detail or "")
            return f" • 🪙 Earn {mult}X {loyalty['point_name']} (~{pct_back}% back)"
        simple_labels = {
            PromoType.MUST_BUY.value: f"Must Buy {qualifying_qty}",
            PromoType.DIGITAL_COUPON.value: "Digital Coupon",
            PromoType.POINTS_REDEMPTION.value: "Buy with Points",
            PromoType.POINTS_BONUS.value: "Points Reward",
            PromoType.SPEND_SAVE.value: "Spend & Save",
            PromoType.PERCENT_OFF.value: "Percent Off",
            PromoType.MEAL_DEAL.value: "Weekly Meal Deal",
        }
        fallback = simple_labels.get(promo_type)
        if fallback is None:
            return ""
        return f" • [{promo_detail or fallback}]"

    @staticmethod
    def _build_coupon_evaluation(
        deal_record: Dict[str, Any],
        product_id: int,
        canonical_name: str,
        past_obs: List[Dict[str, Any]],
        promo_type: str,
        promo_detail: Optional[str],
        qualifying_qty: int,
        base_price: Optional[float],
        raw_deal_id: Any,
        ad_id: Optional[str],
        raw_title: str,
        image_url: Optional[str],
    ) -> DealEvaluation:
        """Build a standardized DealEvaluation for store/basket digital coupons."""
        return DealEvaluation(
            deal_id=deal_record.get("id", 0),
            product_id=product_id,
            canonical_name=canonical_name,
            brand=deal_record.get("brand"),
            current_price=None,
            unit_price=None,
            page_number=deal_record.get("page_number", 1),
            is_front_page=bool(deal_record.get("is_front_page", 1)),
            historical_min=None,
            historical_avg=None,
            historical_max=None,
            past_observations_count=len(past_obs),
            diff_pct_vs_avg=0.0,
            badge=BadgeKey.STORE_COUPON.value,
            summary_reason=f"🎟️ {promo_detail or 'Store Digital Coupon'}",
            unit_size=None,
            unit_type=None,
            category=None,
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

    def _dispatch_special_promo_evaluation(
        self,
        deal_record: Dict[str, Any],
        product_id: int,
        canonical_name: str,
        current_price: Optional[float],
        base_price: Optional[float],
        promo_info: Any,
        point_value: float,
        unit_price: Optional[float],
        unit_type: Optional[str],
        category: Optional[str],
        cat_min_unit: Optional[float],
        cat_avg_unit: Optional[float],
        promo_type: str,
        promo_detail: Optional[str],
        qualifying_qty: int,
        raw_deal_id: Any,
        ad_id: Optional[str],
        raw_title: str,
        image_url: Optional[str],
        past_obs: List[Dict[str, Any]],
        merchant: str,
    ) -> Optional[DealEvaluation]:
        """Dispatch to specialized promo evaluators, or return None to continue standard evaluation."""
        if promo_type == PromoType.POINTS_REDEMPTION.value and promo_info:
            return self._evaluate_points_redemption(
                deal_record, product_id, canonical_name, base_price, promo_info,
                point_value, cat_min_unit, cat_avg_unit, promo_type, promo_detail,
                qualifying_qty, raw_deal_id, ad_id, raw_title, image_url, past_obs,
                merchant=merchant,
            )
        if promo_type == PromoType.POINTS_BONUS.value and promo_info:
            # Multiplier on priced deal falls through to historical evaluation so real ATLs surface.
            if promo_info.points_multiplier and current_price is not None and current_price > 0:
                return None
            return self._evaluate_points_bonus(
                deal_record, product_id, canonical_name, current_price, promo_info,
                point_value, unit_price, unit_type, category, cat_min_unit,
                cat_avg_unit, promo_type, promo_detail, qualifying_qty, base_price,
                raw_deal_id, ad_id, raw_title, image_url, past_obs,
                merchant=merchant,
            )
        if promo_type in COUPON_PROMO_TYPES:
            return self._build_coupon_evaluation(
                deal_record, product_id, canonical_name, past_obs, promo_type, promo_detail,
                qualifying_qty, base_price, raw_deal_id, ad_id, raw_title, image_url,
            )
        if promo_type == PromoType.SPEND_SAVE.value and promo_info:
            return self._evaluate_spend_save(
                deal_record, product_id, canonical_name, unit_price, unit_type,
                category, cat_min_unit, cat_avg_unit, promo_type, promo_detail,
                qualifying_qty, raw_deal_id, ad_id, raw_title, image_url, past_obs,
                promo_info,
            )
        if promo_type == PromoType.PERCENT_OFF.value and promo_info:
            return self._evaluate_percent_off(
                deal_record, product_id, canonical_name, base_price, promo_info,
                unit_type, category, cat_min_unit, cat_avg_unit, promo_type,
                promo_detail, qualifying_qty, raw_deal_id, ad_id, raw_title,
                image_url, past_obs,
            )
        return None

    def evaluate_deal(
        self,
        deal_record: Dict[str, Any],
        current_flyer_id: Optional[int] = None,
        flyer_cat_mins: Optional[Dict[Tuple[str, str], float]] = None,
        point_value: Optional[float] = None,
        history_override: Optional[List[Dict[str, Any]]] = None,
        ad_title_cache: Optional[Dict[Any, List[Dict[str, Any]]]] = None,
        cat_cache: Optional[Dict[Tuple[str, str], List[Dict[str, Any]]]] = None,
        group_history_cache: Optional[Dict[Any, List[Dict[str, Any]]]] = None,
        preloaded_group_histories: Optional[Dict[str, List[Dict[str, Any]]]] = None,
        merchant: Optional[str] = None,
    ) -> DealEvaluation:
        """Evaluate a deal against its recorded history using episode clustering."""
        from .promo_extractor import PromoExtractor

        merchant = (merchant or deal_record.get("merchant") or "").strip()
        if point_value is None:
            point_value = PromoExtractor.get_loyalty_config(merchant=merchant)["point_value"]

        product_id = deal_record["product_id"]
        current_price = deal_record.get("advertised_price")
        target_flyer_id = current_flyer_id or deal_record.get("flyer_id")
        current_valid_from = (deal_record.get("valid_from") or "")[:10]
        past_obs = self._resolve_history_observations(
            deal_record=deal_record,
            target_flyer_id=target_flyer_id,
            current_valid_from=current_valid_from,
            merchant=merchant.lower(),
            history_override=history_override,
            ad_title_cache=ad_title_cache,
            group_history_cache=group_history_cache,
            preloaded_group_histories=preloaded_group_histories,
        )

        category = deal_record.get("category")
        unit_size = deal_record.get("unit_size")
        unit_type = deal_record.get("unit_type")
        unit_price = deal_record.get("unit_price")
        if unit_price is None and current_price is not None and unit_size and unit_size > 0:
            unit_price = round(current_price / unit_size, 4)

        cat_min_unit, cat_avg_unit, cat_note = self._compute_category_benchmark(
            category, unit_price, unit_type, target_flyer_id, current_valid_from, flyer_cat_mins, cat_cache
        )

        promo_type = deal_record.get("promo_type") or "standard"
        promo_detail = deal_record.get("promo_detail")
        qualifying_qty = deal_record.get("qualifying_qty") or 1
        base_price = deal_record.get("base_price") or deal_record.get("last_shelf_price")
        raw_title = deal_record.get("raw_title") or ""
        canonical_name = deal_record.get("canonical_name") or ""
        raw_deal_id = deal_record.get("raw_deal_id")
        image_url = deal_record.get("image_url")
        raw_id_str = str(raw_deal_id) if raw_deal_id is not None else None
        ad_id = (raw_id_str[:10] if len(raw_id_str) >= 11 else raw_id_str) if raw_id_str is not None else None

        promo_info = PromoExtractor.extract_promo(
            promo_detail or raw_title,
            [raw_title, canonical_name],
            point_value=point_value,
            merchant=merchant,
        )
        if promo_info:
            promo_type = promo_info.promo_type
            if not promo_detail or promo_type in (
                PromoType.POINTS_REDEMPTION.value,
                PromoType.POINTS_BONUS.value,
                PromoType.SPEND_SAVE.value,
                PromoType.PERCENT_OFF.value,
            ):
                promo_detail = promo_info.promo_detail
            qualifying_qty = promo_info.qualifying_qty

        promo_note = self._format_promo_note(
            promo_type, promo_detail, promo_info, base_price, qualifying_qty, point_value, merchant, raw_title
        )

        special_eval = self._dispatch_special_promo_evaluation(
            deal_record, product_id, canonical_name, current_price, base_price, promo_info,
            point_value, unit_price, unit_type, category, cat_min_unit, cat_avg_unit,
            promo_type, promo_detail, qualifying_qty, raw_deal_id, ad_id, raw_title,
            image_url, past_obs, merchant,
        )
        if special_eval is not None:
            return special_eval

        if current_price is None:
            return self._evaluate_unpriced_deal(
                deal_record, product_id, canonical_name, unit_price, unit_type,
                category, cat_min_unit, cat_avg_unit, promo_type, promo_detail,
                qualifying_qty, base_price, raw_deal_id, ad_id, raw_title,
                image_url, past_obs,
            )

        if not past_obs:
            return self._evaluate_first_seen_deal(
                deal_record, product_id, current_price, unit_price, unit_type,
                category, cat_min_unit, cat_avg_unit, promo_type, promo_detail,
                qualifying_qty, base_price, raw_deal_id, ad_id, raw_title,
                image_url, promo_note, cat_note,
            )

        return self._evaluate_historical_deal(
            deal_record, product_id, canonical_name, current_price, unit_price,
            unit_type, category, cat_min_unit, cat_avg_unit, promo_type,
            promo_detail, qualifying_qty, base_price, raw_deal_id, ad_id,
            raw_title, image_url, promo_note, cat_note, past_obs,
            current_valid_from,
        )

    def _evaluate_points_redemption(
        self, deal_record, product_id, canonical_name, base_price, promo_info,
        point_value, cat_min_unit, cat_avg_unit, promo_type, promo_detail,
        qualifying_qty, raw_deal_id, ad_id, raw_title, image_url, past_obs,
        merchant: Optional[str] = None,
    ) -> DealEvaluation:
        return evaluate_points_redemption(
            deal_record, product_id, canonical_name, base_price, promo_info,
            point_value, cat_min_unit, cat_avg_unit, promo_type, promo_detail,
            qualifying_qty, raw_deal_id, ad_id, raw_title, image_url, past_obs,
            merchant=merchant,
        )

    def _evaluate_points_bonus(
        self, deal_record, product_id, canonical_name, current_price, promo_info,
        point_value, unit_price, unit_type, category, cat_min_unit, cat_avg_unit,
        promo_type, promo_detail, qualifying_qty, base_price, raw_deal_id, ad_id,
        raw_title, image_url, past_obs,
        merchant: Optional[str] = None,
    ) -> DealEvaluation:
        return evaluate_points_bonus(
            deal_record, product_id, canonical_name, current_price, promo_info,
            point_value, unit_price, unit_type, category, cat_min_unit, cat_avg_unit,
            promo_type, promo_detail, qualifying_qty, base_price, raw_deal_id, ad_id,
            raw_title, image_url, past_obs,
            merchant=merchant,
        )

    def _evaluate_spend_save(
        self, deal_record, product_id, canonical_name, unit_price, unit_type,
        category, cat_min_unit, cat_avg_unit, promo_type, promo_detail,
        qualifying_qty, raw_deal_id, ad_id, raw_title, image_url, past_obs,
        promo_info,
    ) -> DealEvaluation:
        return evaluate_spend_save(
            deal_record, product_id, canonical_name, unit_price, unit_type,
            category, cat_min_unit, cat_avg_unit, promo_type, promo_detail,
            qualifying_qty, raw_deal_id, ad_id, raw_title, image_url, past_obs,
            promo_info,
        )

    def _evaluate_percent_off(
        self, deal_record, product_id, canonical_name, base_price, promo_info,
        unit_type, category, cat_min_unit, cat_avg_unit, promo_type,
        promo_detail, qualifying_qty, raw_deal_id, ad_id, raw_title,
        image_url, past_obs,
    ) -> DealEvaluation:
        return evaluate_percent_off(
            deal_record, product_id, canonical_name, base_price, promo_info,
            unit_type, category, cat_min_unit, cat_avg_unit, promo_type,
            promo_detail, qualifying_qty, raw_deal_id, ad_id, raw_title,
            image_url, past_obs,
        )

    def _evaluate_unpriced_deal(
        self, deal_record, product_id, canonical_name, unit_price, unit_type,
        category, cat_min_unit, cat_avg_unit, promo_type, promo_detail,
        qualifying_qty, base_price, raw_deal_id, ad_id, raw_title,
        image_url, past_obs,
    ) -> DealEvaluation:
        return evaluate_unpriced_deal(
            deal_record, product_id, canonical_name, unit_price, unit_type,
            category, cat_min_unit, cat_avg_unit, promo_type, promo_detail,
            qualifying_qty, base_price, raw_deal_id, ad_id, raw_title,
            image_url, past_obs,
        )

    def _evaluate_first_seen_deal(
        self, deal_record, product_id, current_price, unit_price, unit_type,
        category, cat_min_unit, cat_avg_unit, promo_type, promo_detail,
        qualifying_qty, base_price, raw_deal_id, ad_id, raw_title,
        image_url, promo_note, cat_note,
    ) -> DealEvaluation:
        return evaluate_first_seen_deal(
            deal_record, product_id, current_price, unit_price, unit_type,
            category, cat_min_unit, cat_avg_unit, promo_type, promo_detail,
            qualifying_qty, base_price, raw_deal_id, ad_id, raw_title,
            image_url, promo_note, cat_note,
        )

    def _evaluate_historical_deal(
        self, deal_record, product_id, canonical_name, current_price, unit_price,
        unit_type, category, cat_min_unit, cat_avg_unit, promo_type,
        promo_detail, qualifying_qty, base_price, raw_deal_id, ad_id,
        raw_title, image_url, promo_note, cat_note, past_obs,
        current_valid_from,
    ) -> DealEvaluation:
        return evaluate_historical_deal(
            deal_record, product_id, canonical_name, current_price, unit_price,
            unit_type, category, cat_min_unit, cat_avg_unit, promo_type,
            promo_detail, qualifying_qty, base_price, raw_deal_id, ad_id,
            raw_title, image_url, promo_note, cat_note, past_obs,
            current_valid_from, max_episode_gap_days=self.max_episode_gap_days,
        )

    def evaluate_flyer(
        self, flyer_id: int, front_page_only: bool = False
    ) -> List[DealEvaluation]:
        """Evaluate all deals in a circular against historical data."""
        deals = self.db.get_deals_for_flyer(flyer_id, front_page_only=front_page_only)
        merchant = (deals[0].get("merchant") or get_default_merchant()) if deals else get_default_merchant()

        # Precompute circular-wide average point valuation from points redemption deals (specifically ignoring 5-point freebies)
        from .promo_extractor import PromoExtractor
        loyalty = PromoExtractor.get_loyalty_config(merchant=merchant)
        avg_point_val = PromoExtractor.calculate_dynamic_point_value(
            deals, default_value=loyalty["point_value"], merchant=merchant
        )

        # Precompute current flyer category min unit prices
        flyer_cat_mins: Dict[Tuple[str, str], float] = {}
        for d in deals:
            c = d.get("category")
            ut = d.get("unit_type")
            up = d.get("unit_price")
            if c and ut and up is not None and up > 0:
                key = (c.lower(), ut.lower())
                if key not in flyer_cat_mins or up < flyer_cat_mins[key]:
                    flyer_cat_mins[key] = up

        # Batch load product, group, ad_title, and category unit histories in 3 queries
        prod_histories = self.db.get_flyer_product_histories(flyer_id)
        current_valid_from = str(deals[0].get("valid_from") or "")[:10] if deals else ""
        if deals:
            preloaded_group_histories, ad_title_index = self.db.get_flyer_batch_histories(
                flyer_id,
                current_valid_from=current_valid_from or None,
                merchant=merchant,
            )
            flyer_cat_keys = {
                (d["category"].lower(), d["unit_type"].lower())
                for d in deals
                if d.get("category") and d.get("unit_type")
            }
            cat_cache = self.db.get_flyer_category_unit_prices(
                flyer_id,
                current_valid_from=current_valid_from or None,
                category_unit_keys=flyer_cat_keys,
            )
        else:
            preloaded_group_histories = {}
            ad_title_index = {}
            cat_cache = {}

        # Pre-populate ad_title_cache for every deal in the flyer
        ad_title_cache: Dict[Any, List[Dict[str, Any]]] = {}
        for d in deals:
            at = (d.get("ad_title") or "").strip().lower()
            if at:
                d_valid = (d.get("valid_from") or "")[:10]
                d_merch = (d.get("merchant") or "").strip().lower()
                cache_key = (at, flyer_id, d_valid, d_merch)
                if cache_key not in ad_title_cache:
                    ad_title_cache[cache_key] = ad_title_index.get(at, [])

        group_history_cache: Dict[Any, List[Dict[str, Any]]] = {}

        evaluations: List[DealEvaluation] = []
        for d in deals:
            ev = self.evaluate_deal(
                d,
                current_flyer_id=flyer_id,
                flyer_cat_mins=flyer_cat_mins,
                point_value=avg_point_val,
                history_override=prod_histories.get(d["product_id"], []),
                ad_title_cache=ad_title_cache,
                cat_cache=cat_cache,
                group_history_cache=group_history_cache,
                preloaded_group_histories=preloaded_group_histories,
                merchant=merchant,
            )
            dual = compute_dual_scope_metrics(
                current_price=ev.current_price,
                deal_record=d,
                history=prod_histories.get(d["product_id"], []),
                target_flyer_id=flyer_id,
                current_valid_from=current_valid_from,
                merchant=(d.get("merchant") or merchant or "").strip().lower(),
            )
            ev.area_historical_min = dual["area_historical_min"]
            ev.area_historical_avg = dual["area_historical_avg"]
            ev.area_best_merchant = dual["area_best_merchant"]
            ev.is_area_atl = dual["is_area_atl"]
            ev.is_store_atl = dual["is_store_atl"]
            ev.atl_scope = dual["atl_scope"]
            evaluations.append(ev)

        # Prioritize 5-Point / Points Freebies, All-Time Lows, High-Yield Points Deals, Points Rewards, and Beat Average deals first
        from .badges import get_badge_priority

        evaluations.sort(key=lambda x: (get_badge_priority(x.badge), x.current_price or 999))
        return evaluations

