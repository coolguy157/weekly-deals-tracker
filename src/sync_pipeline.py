"""
sync_pipeline.py
Purpose: Circular ingestion pipeline, store presets resolution, and mobile app enrichment bridge.
"""

import argparse
import os
import re
import sys
from pathlib import Path
from typing import Optional, List, Tuple, Dict, Any

from .database import DealsDatabase
from .fetcher import FlippAdFetcher
from .normalizer import ProductNormalizer
from .stores import DEFAULT_STORE, STORE_PRESETS, is_giant_banner, resolve_store


def load_dotenv(dotenv_path: str = ".env") -> None:
    """Load key-value pairs from a local .env file if present."""
    p = Path(dotenv_path)
    if not p.is_file():
        return
    try:
        with open(p, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip().strip("'\"")
                if k and k not in os.environ:
                    os.environ[k] = v
    except Exception:
        pass


def _resolve_merchant_filter(args: argparse.Namespace) -> Optional[str]:
    """Resolve merchant banner filter from args, env, or default store preset."""
    if getattr(args, "store", None):
        preset = resolve_store(args.store)
        if preset:
            return preset["merchant"]
    if getattr(args, "merchant", None):
        preset = resolve_store(args.merchant)
        return preset["merchant"] if preset else args.merchant
    if os.environ.get("TRACKER_MERCHANT"):
        return os.environ.get("TRACKER_MERCHANT")
    preset = resolve_store(DEFAULT_STORE)
    return preset["merchant"] if preset else "Tom Thumb"


def parse_store_configs(stores_str: str) -> List[Tuple[str, str]]:
    """Parse comma-separated zip:merchant pairs (e.g. '17837:Giant Food Stores, 75080:Tom Thumb')."""
    stores = []
    for item in stores_str.split(","):
        item = item.strip()
        if not item:
            continue
        if ":" in item:
            z, m = item.split(":", 1)
            stores.append((z.strip(), m.strip()))
        else:
            stores.append((item.strip(), ""))
    return stores


def _get_app_bridge():
    """Attempt clean import of App Automation circular bridge."""
    try:
        from app_automation.src.bridge.circular_bridge import (
            get_inapp_weekly_ad_promos,
            lookup_shelf_prices,
            enrich_weekly_ad_ambiguous_deals,
        )
        return get_inapp_weekly_ad_promos, lookup_shelf_prices, enrich_weekly_ad_ambiguous_deals
    except ImportError:
        try:
            current_file = Path(__file__).resolve()
            workspace_root = current_file.parent.parent.parent
            if str(workspace_root) not in sys.path:
                sys.path.insert(0, str(workspace_root))
            from app_automation.src.bridge.circular_bridge import (
                get_inapp_weekly_ad_promos,
                lookup_shelf_prices,
                enrich_weekly_ad_ambiguous_deals,
            )
            return get_inapp_weekly_ad_promos, lookup_shelf_prices, enrich_weekly_ad_ambiguous_deals
        except Exception as e:
            print(f"Warning: Could not import App Automation bridge: {e}")
    except Exception as e:
        print(f"Warning: Could not import App Automation bridge: {e}")
    return None, None, None


def _enrich_deals_with_app(db: DealsDatabase, flyer_id: int) -> None:
    """Enrich unpriced and BOGO deals by querying the mobile app for promos and shelf prices."""
    from .promo_extractor import PromoExtractor, PromoInfo

    get_promos_fn, lookup_shelf_fn, disambiguate_fn = _get_app_bridge()
    if not lookup_shelf_fn:
        print("  [App Enrichment] Mobile app bridge not available. Resolving unpriced deals via local database cache...")

    deals = db.get_deals_for_flyer(flyer_id)
    from .normalizer.cleaner import GENERIC_PLACEHOLDER_NAMES

    unpriced_deals = [
        d for d in deals
        if (d.get("advertised_price") is None or d.get("advertised_price") == 0)
        and d["canonical_name"].strip().lower() not in GENERIC_PLACEHOLDER_NAMES
    ]

    if unpriced_deals:
        print(f"  [App Enrichment] Found {len(unpriced_deals)} unpriced deals. Resolving shelf prices...")

        def _clean_query(d):
            cname = d.get("canonical_name") or d.get("raw_title") or ""
            clean = re.sub(r"\b\d+(\.\d+)?\s*(oz|lb|ct|pk|count|fl\s*oz|ounce|pound|liter|l|ml|gal)\b.*", "", cname, flags=re.IGNORECASE)
            clean = re.sub(r"[,\(\)\-\:\®\™\.\*\'\"&]", " ", clean)
            clean = re.sub(r"\b(or|and|of|for|with|in)\b", " ", clean, flags=re.IGNORECASE)
            words = [w for w in clean.split() if w.lower() not in ("select", "varieties", "flavor", "flavors", "variety", "assorted", "fresh", "made")]
            return d.get("brand") or " ".join(words[:2]).strip()

        # Build clean search query terms mapped to deal lists
        deal_map: Dict[str, List[Dict[str, Any]]] = {}
        for d in unpriced_deals:
            term = _clean_query(d)
            if term and len(term) >= 2:
                deal_map.setdefault(term, []).append(d)

        def _apply_effective_deal_price(d: Dict[str, Any], base_price: float, label: str) -> None:
            from .normalizer.units import recalc_unit_price

            p_detail = d.get("promo_detail") or ""
            promo_info = PromoExtractor.extract_promo(p_detail)
            if not promo_info and d.get("promo_type") == "bogo":
                promo_info = PromoInfo(
                    promo_type="bogo",
                    promo_detail=p_detail or "BOGO",
                    buy_qty=1,
                    free_qty=1,
                    qualifying_qty=d.get("qualifying_qty") or 2,
                )
            eff_price = PromoExtractor.calculate_effective_price(promo_info, base_price=base_price) if promo_info else None
            unit_price = recalc_unit_price(eff_price, d.get("unit_size"))
            if eff_price is not None:
                db.update_deal_price(d["id"], advertised_price=eff_price, unit_price=unit_price, base_price=base_price)
                print(f"  [{label}] {d['canonical_name']}: Base ${base_price:.2f} -> Effective ${eff_price:.2f}/ea")

        # 1. Check local DB cache first (last_shelf_price and historical observations)
        cached_count = 0
        queries_needing_app = []
        for term, d_list in deal_map.items():
            cached_price = None
            for d in d_list:
                if d.get("last_shelf_price") and d.get("last_shelf_price") > 0:
                    cached_price = d["last_shelf_price"]
                    break

            if not cached_price:
                for d in d_list:
                    hist_price = db.get_historical_shelf_price(d["product_id"], d.get("canonical_name"))
                    if hist_price:
                        cached_price = hist_price
                        break

            if cached_price and cached_price > 0:
                cached_count += 1
                for d in d_list:
                    _apply_effective_deal_price(d, cached_price, "Cached Shelf Price")
            else:
                queries_needing_app.append(term)

        # 2. Query live app for remaining items if app bridge is available
        if queries_needing_app:
            if lookup_shelf_fn:
                print(f"  [App Enrichment] Querying app for {len(queries_needing_app)} uncached items...")
                app_prices = lookup_shelf_fn(queries_needing_app)
                # Batch-duplicate sentinel: flag prices returned identically for >= 3 distinct queries
                price_terms: Dict[float, List[str]] = {}
                for _term, _price in app_prices.items():
                    if _price:
                        price_terms.setdefault(round(float(_price), 2), []).append(_term)
                suspicious_batch_prices = {p for p, terms in price_terms.items() if len(terms) >= 3}

                for term, price in app_prices.items():
                    matching_deals = deal_map.get(term, [])
                    if matching_deals and price:
                        rounded_price = round(float(price), 2)
                        if rounded_price in suspicious_batch_prices:
                            for d in matching_deals:
                                db.queue_deal(
                                    deal_id=d["id"],
                                    flyer_id=flyer_id,
                                    product_id=d["product_id"],
                                    issue_type="shelf_price_batch_duplicate",
                                    severity="warning",
                                    reason=f"App lookup returned identical ${rounded_price:.2f} for {len(price_terms[rounded_price])} distinct queries.",
                                    suggested_action="Verify shelf price in app before caching (possible stale-card bleed).",
                                    quarantine=False,
                                )
                            print(f"  [Review Queue] Flagged duplicate batch price ${rounded_price:.2f} for '{term}'")
                            continue

                        for d in matching_deals:
                            prev_price = db.get_product_shelf_price(d["product_id"])
                            if prev_price and prev_price > 0 and abs(price - prev_price) / prev_price > 0.25:
                                db.queue_deal(
                                    deal_id=d["id"],
                                    flyer_id=flyer_id,
                                    product_id=d["product_id"],
                                    issue_type="base_price_drift",
                                    severity="warning",
                                    reason=f"Shelf price drifted >25%: ${prev_price:.2f} -> ${price:.2f}.",
                                    suggested_action="Check for SKU reassignment, pack-size change, or wrong card match.",
                                    quarantine=False,
                                )
                                print(f"  [Review Queue] Flagged base-price drift for {d['canonical_name']}: ${prev_price:.2f} -> ${price:.2f}")
                            db.update_product_shelf_price(d["product_id"], price)
                            _apply_effective_deal_price(d, price, "App Scraped Price")
            else:
                print(f"  [App Enrichment] Local cache resolved {cached_count} items. ({len(queries_needing_app)} items require live bridge)")
    else:
        print("  [App Enrichment] No unpriced deals requiring shelf price lookup.")

    # 3. Disambiguate multi-buy/BOGO collage tiles, berries, and candidate bundles
    if disambiguate_fn:
        print("  [App Enrichment] Disambiguating circular collage tiles, berries, and multi-buys...")
        try:
            disambiguate_fn(db, disambiguate_all=True)
        except TypeError:
            try:
                disambiguate_fn(db)
            except Exception as e:
                print(f"  [App Enrichment] Warning during collage disambiguation: {e}")
        except Exception as e:
            print(f"  [App Enrichment] Warning during collage disambiguation: {e}")

    print("--- [App Enrichment] Enrichment complete ---\n")


def _sync_single_store(
    zip_code: str,
    merchant: Optional[str],
    front_page_only: bool = False,
    enrich_app: bool = False,
    db_path: Optional[str] = None,
    use_grid: bool = False,
    front_page_number: Optional[int] = None,
) -> None:
    """Ingest active circular for a specific zip code and merchant."""
    db = DealsDatabase(db_path)
    merchant_label = merchant or "Any"

    # If Giant Food Stores or use_grid requested, attempt GiantGridFetcher first
    if is_giant_banner(merchant) or use_grid:
        from .giant_grid_fetcher import GiantGridFetcher
        print(f"Attempting Giant weekly ad grid & BxGy solver for ZIP {zip_code}...")
        weekly_ad = None
        normalized_deals = []
        giant_preset = resolve_store("giant") or {}
        target_store_id = giant_preset.get("store_id") if (zip_code == giant_preset.get("zip") or not merchant or is_giant_banner(merchant)) else None
        try:
            grid_fetcher = GiantGridFetcher()
            weekly_ad, normalized_deals = grid_fetcher.fetch_circular_deals(
                zip_code=zip_code,
                store_id_override=target_store_id,
            )
        except Exception as e:
            print(f"Warning: Giant grid fetcher error ({e}). Falling back to Flipp circular API.")

        if weekly_ad and normalized_deals and len(normalized_deals) > 0:
            db.upsert_flyer_run(weekly_ad, source_type="giant_grid_api")
            purged = db.purge_overlapping_untrusted_flyers(
                merchant=weekly_ad.merchant,
                valid_from=weekly_ad.valid_from,
                valid_to=weekly_ad.valid_to,
                keep_flyer_id=weekly_ad.id,
            )
            if purged:
                print(f"Superseded and purged {len(purged)} overlapping backfill circular(s): {purged}")
                
            db.delete_flyer(weekly_ad.id)
            db.upsert_flyer_run(weekly_ad, source_type="giant_grid_api")
            inserted = db.record_deals(normalized_deals)
            db.purge_empty_flyers(merchant=weekly_ad.merchant)
            print(f"Successfully recorded {inserted} normalized Giant deals (including solved BOGOs & shelf prices) into database.")
            
            from .linter import DealLinter
            linter = DealLinter()
            flagged = linter.audit_and_queue_deals(db, flyer_id=weekly_ad.id)
            if flagged:
                print(f"--- [REVIEW QUEUE] | ⚠️ Flagged and quarantined {len(flagged)} suspicious deal(s) (run 'python -m deals_tracker.src.cli queue list') ---")
            print()
            return

        print("Warning: Giant grid view returned 0 deals (site down or blocked). Falling back to Flipp circular scraper...\n")

    fetcher = FlippAdFetcher()
    normalizer = ProductNormalizer()

    print(f"Fetching weekly circulars for ZIP {zip_code} (Merchant: '{merchant_label}')...")
    flyers = fetcher.get_flyers_for_zip(postal_code=zip_code, merchant_filter=merchant)

    if not flyers:
        print(f"No active flyers found for merchant '{merchant}' at ZIP {zip_code}.\n")
        return

    # Select primary weekly ad and merge all active flyers (including special inserts) into its flyer_id
    weekly_ad = next((f for f in flyers if "weekly" in f.name.lower()), flyers[0])
    purged = db.purge_overlapping_untrusted_flyers(
        merchant=weekly_ad.merchant,
        valid_from=weekly_ad.valid_from,
        valid_to=weekly_ad.valid_to,
        keep_flyer_id=weekly_ad.id,
    )
    if purged:
        print(f"Superseded and purged {len(purged)} overlapping backfill circular(s): {purged}")

    db.delete_flyer(weekly_ad.id)
    db.upsert_flyer_run(weekly_ad)

    normalized_batch = []
    for flyer in flyers:
        print(f"Found Circular: {flyer.name} (ID: {flyer.id}) [{flyer.merchant}] | Valid: {flyer.valid_from[:10]} to {flyer.valid_to[:10]}")
        if flyer.id != weekly_ad.id:
            db.delete_flyer(flyer.id)
        pages, items = fetcher.get_flyer_pages_and_items(
            flyer.id, front_page_only=front_page_only, front_page_number=front_page_number
        )
        print(f"Parsed {len(pages)} pages and {len(items)} items from circular.")

        for it in items:
            it.flyer_id = weekly_ad.id
            deals = normalizer.disaggregate_and_normalize(it)
            normalized_batch.extend(deals)

    inserted = db.record_deals(normalized_batch)
    db.purge_empty_flyers(merchant=weekly_ad.merchant)
    print(f"Successfully recorded {inserted} normalized deal observations into database.")

    from .linter import DealLinter
    linter = DealLinter()
    flagged = linter.audit_and_queue_deals(db, flyer_id=weekly_ad.id)
    if flagged:
        print(f"--- [REVIEW QUEUE] | ⚠️ Flagged and quarantined {len(flagged)} suspicious deal(s) (run 'python -m deals_tracker.src.cli queue list') ---")
    print()

    if enrich_app:
        _enrich_deals_with_app(db, weekly_ad.id)


def _get_sync_single_fn():
    """Retrieve _sync_single_store, supporting mock patch on src.cli._sync_single_store."""
    for mod_name in ["src.cli", "deals_tracker.src.cli"]:
        mod = sys.modules.get(mod_name)
        if mod and hasattr(mod, "_sync_single_store"):
            return mod._sync_single_store
    return _sync_single_store


def is_store_sync_needed(
    store_key: Optional[str] = None,
    db_path: Optional[str] = None,
    db: Optional[DealsDatabase] = None,
) -> Tuple[bool, str]:
    """
    Check if a circular sync is needed for the given store/preset.
    Returns (needed: bool, reason: str).
    """
    from datetime import date
    if db is None:
        if isinstance(db_path, DealsDatabase):
            db = db_path
        else:
            db = DealsDatabase(db_path)
    today_str = date.today().isoformat()

    preset = resolve_store(store_key) if store_key else None
    giant_preset = resolve_store("giant") or {}
    merchant = preset["merchant"] if preset else (store_key or giant_preset.get("merchant", "Giant Food Stores"))
    is_giant = is_giant_banner(merchant)

    row = db.get_latest_flyer_summary(merchant)

    if not row or not row["flyer_id"]:
        return True, f"No active circular found in database for {merchant}."

    v_from = (row["valid_from"] or "")[:10]
    v_to = (row["valid_to"] or "")[:10]
    deal_count = row["deal_count"] or 0
    source_type = row["source_type"] or ""

    # Expired or transition day reached (when today >= v_to and circular started in the past)
    if today_str > v_to or (today_str >= v_to and v_from < today_str):
        return True, f"Active circular expired on {v_to} (today is {today_str}). New ad needed."
    if deal_count == 0:
        return True, "Current circular in database has 0 deals recorded."

    # For Giant: if previously only ingested via fallback, retry until we get giant_grid_api
    if is_giant and source_type != "giant_grid_api":
        return True, f"Current circular (valid {v_from} to {v_to}) is using Flipp fallback. Retrying Giant Grid View & solved BOGOs."

    # Already fully up to date
    return False, f"Current circular (valid {v_from} to {v_to}) is already fully synced via {source_type} with {deal_count} deals."


def cmd_sync(args: argparse.Namespace) -> None:
    """Fetch current circular from Flipp and ingest into SQLite DB."""
    if getattr(args, "if_needed", False):
        store_target = getattr(args, "store", None) or getattr(args, "merchant", None) or DEFAULT_STORE
        needed, reason = is_store_sync_needed(store_target, db_path=args.db)
        if not needed:
            print(f"[SKIP] Sync not needed: {reason}")
            return
        print(f"[INFO] Proceeding with sync: {reason}")

    enrich_app = bool(getattr(args, "enrich_app", False))
    fp_num = getattr(args, "front_page_number", None)
    extra_kwargs = {"front_page_number": fp_num} if fp_num is not None else {}
    sync_fn = _get_sync_single_fn()

    # 1. Preset store alias requested
    if getattr(args, "store", None):
        preset = resolve_store(args.store)
        if not preset:
            valid = ", ".join(STORE_PRESETS.keys())
            print(f"Error: Unknown store preset '{args.store}'. Available presets: {valid}")
            sys.exit(1)
        sync_fn(preset["zip"], preset["merchant"], front_page_only=args.front_page_only, enrich_app=enrich_app, db_path=args.db, **extra_kwargs)
        return

    # 2. Explicit ZIP provided
    if args.zip:
        merchant = args.merchant or os.environ.get("TRACKER_MERCHANT")
        sync_fn(args.zip, merchant, front_page_only=args.front_page_only, enrich_app=enrich_app, db_path=args.db, **extra_kwargs)
        return

    # 3. Explicit --all-stores requested
    if getattr(args, "all_stores", False):
        env_stores = os.environ.get("TRACKER_STORES")
        if env_stores:
            store_list = parse_store_configs(env_stores)
        else:
            store_list = [(p["zip"], p["merchant"]) for p in [STORE_PRESETS["giant"], STORE_PRESETS["tomthumb"]]]
        for z, m in store_list:
            sync_fn(z, m, front_page_only=args.front_page_only, enrich_app=enrich_app, db_path=args.db, **extra_kwargs)
        return

    # 4. Fallback to environment variables
    env_stores = os.environ.get("TRACKER_STORES")
    if env_stores and not args.merchant:
        store_list = parse_store_configs(env_stores)
        for z, m in store_list:
            sync_fn(z, m, front_page_only=args.front_page_only, enrich_app=enrich_app, db_path=args.db, **extra_kwargs)
        return

    zip_code = os.environ.get("TRACKER_ZIP")
    merchant = args.merchant or os.environ.get("TRACKER_MERCHANT")
    if zip_code:
        sync_fn(zip_code, merchant, front_page_only=args.front_page_only, enrich_app=enrich_app, db_path=args.db, **extra_kwargs)
        return

    # 5. Default fallback to Tom Thumb
    preset = resolve_store(DEFAULT_STORE)
    if preset:
        sync_fn(preset["zip"], preset["merchant"], front_page_only=args.front_page_only, enrich_app=enrich_app, db_path=args.db, **extra_kwargs)
        return

    print("Error: Missing ZIP code or store. Provide --store <giant|tomthumb>, --zip <ZIP>, or set TRACKER_ZIP / TRACKER_STORES in .env.")
    sys.exit(1)
