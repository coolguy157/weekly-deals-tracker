"""
export_service.py
Purpose: Export analyzed circular deals to JSON/CSV formats and catalog re-normalization workflows.
"""

import argparse
import csv
import json
import os
import shutil
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from contracts.promo_types import POINTS_PROMO_TYPES, PromoType
from .database import DealsDatabase
from .analyzer import DealAnalyzer
from .badges import MODEST_DEAL_ABOVE_AVG_PCT, POINTS_BADGE_KEYS, SCORING_CONFIG, build_badge_registry_payload
from .grouping import (
    get_group_key,
    merge_meal_deal_sub_groups,
    resolve_meal_deal_anchor,
    synthesize_group_title,
)
from .normalizer import ProductNormalizer
from .normalizer.categories import infer_department
from .stores import DEFAULT_EXPORT_STORE, resolve_store
from .sync_pipeline import _resolve_merchant_filter


def cmd_export(args: argparse.Namespace) -> None:
    """Export evaluated deals to JSON or CSV."""
    db = DealsDatabase(args.db)
    analyzer = DealAnalyzer(db)

    # Default website export to Giant Food Stores unless explicitly specified
    if getattr(args, "store", None) or getattr(args, "merchant", None):
        merchant = _resolve_merchant_filter(args)
    else:
        default_preset = resolve_store(DEFAULT_EXPORT_STORE)
        merchant = os.environ.get("TRACKER_EXPORT_MERCHANT", default_preset["merchant"])
    flyer_id = args.flyer_id or db.get_latest_flyer_id(merchant)
    if not flyer_id:
        print("No circular found to export.")
        return

    flyer_info = db.get_flyer_info(flyer_id)

    evaluations = analyzer.evaluate_flyer(flyer_id, front_page_only=args.front_page_only)
    grouped_evals = defaultdict(list)
    for e in evaluations:
        grouped_evals[get_group_key(e)].append(e)
    merge_meal_deal_sub_groups(grouped_evals)

    eval_keys = {}
    group_titles = {}
    meal_deal_keys = set()
    meal_deal_anchors = set()
    for gk, items in grouped_evals.items():
        group_titles[gk] = synthesize_group_title(items)
        is_md = gk.startswith("meal_deal_") or any(
            (getattr(it, "promo_type", None) or "") == PromoType.MEAL_DEAL.value for it in items
        )
        if is_md:
            meal_deal_keys.add(gk)
            anchor = resolve_meal_deal_anchor(items)
            if anchor is not None:
                meal_deal_anchors.add(anchor.deal_id)
        for it in items:
            eval_keys[it.deal_id] = gk

    records = [
        {
            "deal_id": e.deal_id,
            "group_key": eval_keys[e.deal_id],
            "group_title": group_titles[eval_keys[e.deal_id]],
            "is_meal_deal": eval_keys[e.deal_id] in meal_deal_keys,
            "is_meal_deal_anchor": e.deal_id in meal_deal_anchors,
            "product_id": e.product_id,
            "ad_id": e.ad_id,
            "ad_title": getattr(e, "ad_title", None),
            "raw_deal_id": e.raw_deal_id,
            "name": e.canonical_name,
            "brand": e.brand,
            "category": e.category or "Other",
            "department": (
                infer_department(f"{e.category or ''} {e.canonical_name or ''} {e.raw_title or ''}")
                or (e.category if e.category and e.category != "Other" else "Other")
            ),
            "price": e.current_price,
            "unit_price": e.unit_price,
            "unit_size": e.unit_size,
            "unit_type": e.unit_type,
            "page": e.page_number,
            "is_front_page": e.is_front_page,
            "historical_min": e.historical_min,
            "historical_avg": e.historical_avg,
            "diff_pct_vs_avg": e.diff_pct_vs_avg,
            "badge": e.badge,
            "is_new_atl": e.is_new_atl,
            "is_match_atl": e.is_match_atl,
            "points_cost": e.points_cost,
            "points_saved_value": e.points_saved_value,
            "points_rate_cents": e.points_rate_cents,
            "analysis": e.summary_reason,
            "promo_type": e.promo_type,
            "promo_detail": e.promo_detail,
            "is_promo_offer": bool(e.promo_type and e.promo_type != PromoType.STANDARD.value),
            "is_points_offer": bool(
                (e.badge or "").upper() in POINTS_BADGE_KEYS
                or (e.promo_type or "") in POINTS_PROMO_TYPES
                or e.points_cost is not None
            ),
            "raw_title": e.raw_title,
            "image_url": e.image_url,
            "is_category_best": e.is_category_best,
            "is_price_above_avg": bool(
                e.diff_pct_vs_avg is not None and e.diff_pct_vs_avg > MODEST_DEAL_ABOVE_AVG_PCT
            ),
        }
        for e in evaluations
    ]

    if args.format == "json":
        store_preset = resolve_store(getattr(args, "store", None) or merchant)
        export_payload = {
            "export_schema_version": 2,
            "flyer": flyer_info,
            "store": store_preset or {"merchant": merchant},
            "scoring_config": SCORING_CONFIG,
            "badge_registry": build_badge_registry_payload(),
            "updated_at": datetime.now().isoformat(),
            "total_deals": len(records),
            "deals": records,
        }
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(export_payload, f, indent=2)
    elif args.format == "csv":
        if records:
            with open(args.output, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=records[0].keys())
                writer.writeheader()
                writer.writerows(records)

    print(f"Exported {len(records)} evaluated deals to {args.output}")


def cmd_renormalize(args: argparse.Namespace) -> None:
    """Disaggregate compound deals across circular history and reconcile product catalog."""
    db = DealsDatabase(args.db)
    normalizer = ProductNormalizer()

    # Backup local database if not in-memory
    if not db.is_memory and Path(db.db_path).exists():
        backup_path = f"{db.db_path}.bak"
        shutil.copyfile(db.db_path, backup_path)
        print(f"📦 Created safety database backup at: {backup_path}")

    print("Re-evaluating circular history and disaggregating multi-product compound deals...")
    disaggregated_obs, new_obs, deleted_orphans = db.renormalize_all_deals(normalizer)

    print("✅ Re-normalization complete!")
    print(f"   • Disaggregated {disaggregated_obs} compound observations into {new_obs} single-product observations.")
    print(f"   • Pruned {deleted_orphans} obsolete compound product records from catalog.")
