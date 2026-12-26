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
from .stores import DEFAULT_EXPORT_STORE, get_export_store_configs, resolve_store
from .sync_pipeline import _resolve_merchant_filter


def _export_single_store(
    db: DealsDatabase,
    analyzer: DealAnalyzer,
    *,
    merchant: str,
    store_key: str | None,
    flyer_id: int | None,
    front_page_only: bool,
    output_path: str,
    export_format: str,
) -> dict | None:
    """Evaluate and export a single store's latest flyer; return summary metadata for stores.json."""
    target_flyer_id = flyer_id or db.get_latest_flyer_id(merchant)
    if not target_flyer_id:
        print(f"No circular found to export for {merchant}.")
        return None

    flyer_info = db.get_flyer_info(target_flyer_id)
    evaluations = analyzer.evaluate_flyer(target_flyer_id, front_page_only=front_page_only)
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
            "area_historical_min": e.area_historical_min,
            "area_historical_avg": e.area_historical_avg,
            "area_best_merchant": e.area_best_merchant,
            "is_area_atl": e.is_area_atl,
            "is_store_atl": e.is_store_atl,
            "atl_scope": e.atl_scope,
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

    store_preset = resolve_store(store_key or merchant)
    updated_at = datetime.now().isoformat()
    out_p = Path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)

    if export_format == "json":
        export_payload = {
            "export_schema_version": 2,
            "flyer": flyer_info,
            "store": store_preset or {"merchant": merchant},
            "scoring_config": SCORING_CONFIG,
            "badge_registry": build_badge_registry_payload(),
            "updated_at": updated_at,
            "total_deals": len(records),
            "deals": records,
        }
        with open(out_p, "w", encoding="utf-8") as f:
            json.dump(export_payload, f, indent=2)
    elif export_format == "csv" and records:
        with open(out_p, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=records[0].keys())
            writer.writeheader()
            writer.writerows(records)

    print(f"Exported {len(records)} evaluated deals to {output_path}")
    return {
        "slug": (store_preset or {}).get("slug") or (store_key or merchant.lower().replace(" ", "_")),
        "display_name": (store_preset or {}).get("name") or merchant,
        "merchant": merchant,
        "zip": (store_preset or {}).get("zip") or (flyer_info or {}).get("postal_code"),
        "metro_area": (store_preset or {}).get("metro_area") or (flyer_info or {}).get("metro_area"),
        "total_deals": len(records),
        "atl_count": sum(1 for r in records if r["is_new_atl"] or r["is_match_atl"]),
        "area_atl_count": sum(1 for r in records if r["is_area_atl"]),
        "valid_from": (flyer_info or {}).get("valid_from"),
        "valid_to": (flyer_info or {}).get("valid_to"),
        "updated_at": updated_at,
    }


def cmd_export(args: argparse.Namespace) -> None:
    """Export evaluated deals to JSON or CSV (supports single-store and --all-stores)."""
    db = DealsDatabase(args.db)
    analyzer = DealAnalyzer(db)

    if getattr(args, "all_stores", False):
        out_dir = Path(getattr(args, "out_dir", None) or Path(args.output).parent)
        deals_dir = out_dir / "deals"
        deals_dir.mkdir(parents=True, exist_ok=True)
        index_entries = []
        default_preset = resolve_store(DEFAULT_EXPORT_STORE) or {}
        default_merchant = os.environ.get("TRACKER_EXPORT_MERCHANT", default_preset.get("merchant"))

        for cfg in get_export_store_configs():
            store_out = deals_dir / f"{cfg.slug}.json"
            summary = _export_single_store(
                db,
                analyzer,
                merchant=cfg.merchant,
                store_key=cfg.slug,
                flyer_id=None,
                front_page_only=args.front_page_only,
                output_path=str(store_out),
                export_format="json",
            )
            if summary is None:
                continue
            summary["data_url"] = f"deals/{cfg.slug}.json"
            summary["is_default"] = bool(cfg.export.default or cfg.merchant == default_merchant)
            index_entries.append(summary)
            if summary["is_default"]:
                shutil.copyfile(store_out, out_dir / "deals.json")

        stores_index = {
            "schema_version": 1,
            "updated_at": datetime.now().isoformat(),
            "default_store": next((e["slug"] for e in index_entries if e["is_default"]), None),
            "stores": index_entries,
        }
        (out_dir / "stores.json").write_text(json.dumps(stores_index, indent=2), encoding="utf-8")
        print(f"Exported multi-store index ({len(index_entries)} store(s)) to {out_dir / 'stores.json'}")
        return

    # Default website export to Giant Food Stores unless explicitly specified
    if getattr(args, "store", None) or getattr(args, "merchant", None):
        merchant = _resolve_merchant_filter(args)
    else:
        default_preset = resolve_store(DEFAULT_EXPORT_STORE)
        merchant = os.environ.get("TRACKER_EXPORT_MERCHANT", default_preset["merchant"])
    _export_single_store(
        db,
        analyzer,
        merchant=merchant,
        store_key=getattr(args, "store", None),
        flyer_id=args.flyer_id,
        front_page_only=args.front_page_only,
        output_path=args.output,
        export_format=args.format,
    )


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
