"""
sync_pipeline.py
Purpose: Circular ingestion pipeline, store presets resolution, and mobile app enrichment bridge.
"""

import argparse
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional, List, Tuple, Dict, Any

from contracts.promo_types import PromoType
from .database import DealsDatabase
from .fetcher import FlippAdFetcher
from .normalizer import ProductNormalizer
from .stores import (
    DEFAULT_STORE,
    STORE_PRESETS,
    get_all_store_configs,
    get_default_merchant,
    is_giant_banner,
    resolve_store,
)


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
    return preset["merchant"] if preset else get_default_merchant()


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


@dataclass(frozen=True)
class AppEnrichmentBridge:
    """Explicitly injected mobile-app enrichment callbacks keeping deals_tracker free of app_automation imports."""

    get_inapp_weekly_ad_promos: Optional[Callable[..., Any]] = None
    lookup_shelf_prices: Optional[Callable[..., Any]] = None
    enrich_weekly_ad_ambiguous_deals: Optional[Callable[..., Any]] = None


class EnrichmentIngestionSession:
    """Narrow ingestion facade used by mobile-app bridge crawlers.

    Encapsulates placeholder checks, PromoType constants, ProductNormalizer,
    FlyerItem construction, and DealsDatabase writes so app_automation does not
    reach into multiple internal deals_tracker modules.
    """

    def __init__(self, db: Optional[DealsDatabase] = None, merchant: Optional[str] = None) -> None:
        from contracts.promo_types import BOGO_KEYWORDS, PromoType
        from .fetcher import FlyerItem
        from .normalizer.cleaner import GENERIC_PLACEHOLDER_NAMES, is_generic_placeholder

        self.db = db if db is not None else DealsDatabase()
        self.merchant = merchant or get_default_merchant()
        self.normalizer = ProductNormalizer()
        self._flyer_item_cls = FlyerItem
        self._generic_names = GENERIC_PLACEHOLDER_NAMES
        self._is_generic_placeholder = is_generic_placeholder
        self.bogo_keywords = BOGO_KEYWORDS
        self._promo_type = PromoType
        self.latest_flyer_id = self.db.get_latest_flyer_id(merchant=merchant) if self.db else None
        self.unresolved_titles = set()
        if self.db and self.latest_flyer_id:
            try:
                self.unresolved_titles = self.db.get_unresolved_split_raw_titles(self.latest_flyer_id)
            except Exception as e:
                print(f"  [Enrich Bridge] Warning loading unresolved titles: {e}")

    def is_generic_tile(self, desc_lower: str) -> bool:
        """Return True if a circular tile description matches a generic placeholder umbrella."""
        lead_segment = desc_lower.split(",", 1)[0].strip()
        return self._is_generic_placeholder(lead_segment) or any(
            ph in desc_lower for ph in self._generic_names
        )

    def update_tile_promo(
        self,
        *,
        target_title: str,
        qualifying_qty: int,
        buy_count: int,
        free_count: int,
        promo_detail: Optional[str],
    ) -> int:
        """Update existing deal_observations with discovered BOGO / multi-buy mechanics."""
        if not (self.db and self.latest_flyer_id and (qualifying_qty > 1 or free_count > 0)):
            return 0
        ptype = self._promo_type.BOGO.value if free_count > 0 else self._promo_type.MUST_BUY.value
        pdetail = promo_detail or (
            f"BUY {buy_count} GET {free_count} FREE" if free_count > 0 else f"When You Buy {qualifying_qty}"
        )
        updated_count = self.db.update_deal_promo_by_title(
            flyer_id=self.latest_flyer_id,
            target_title=target_title,
            qualifying_qty=qualifying_qty,
            promo_type=ptype,
            promo_detail=pdetail,
        )
        if updated_count > 0:
            print(
                f"  [Enrich Bridge] Updated {updated_count} existing deal_observations "
                f"with promo '{pdetail}' (qty: {qualifying_qty})."
            )
        return updated_count

    def record_eligible_products(
        self,
        *,
        tile_index: int,
        desc: str,
        offer_title: Optional[str],
        products: List[Any],
        promo_price: Optional[float],
        qualifying_qty: int,
        buy_count: int,
        free_count: int,
        promo_detail: Optional[str],
        purge_generic: bool,
    ) -> int:
        """Normalize and persist eligible product cards extracted from an Offer Details modal."""
        if not (self.db and self.latest_flyer_id and products):
            return 0

        new_deals = []
        for p_idx, prod_info in enumerate(products):
            prod_title = prod_info["name"] if isinstance(prod_info, dict) else prod_info
            item_base = prod_info.get("base_price") if isinstance(prod_info, dict) else None
            item_promo = prod_info.get("promo_price") if isinstance(prod_info, dict) else None

            item_eff = promo_price or item_promo
            if free_count > 0 and item_base and (item_eff is None or item_eff == 0.0):
                item_eff = round((item_base * buy_count) / (buy_count + free_count), 2)

            synthetic_item = self._flyer_item_cls(
                id=99000000 + (tile_index * 1000) + p_idx,
                flyer_id=self.latest_flyer_id,
                name=prod_title,
                price=item_eff if (item_eff and item_eff > 0) else None,
                original_price=item_base,
                pre_price_text=None,
                post_price_text=promo_detail or (f"Buy {buy_count} Get {free_count} Free" if free_count > 0 else None),
                description=f"Eligible item for weekly ad promo: {desc}",
                brand=None,
                page_number=1,
                is_front_page=False,
                cutout_image_url=None,
                clean_image_url=None,
            )
            norm_deals = self.normalizer.disaggregate_and_normalize(synthetic_item)
            for nd in norm_deals:
                if free_count > 0:
                    nd.promo_type = self._promo_type.BOGO.value
                    nd.promo_detail = promo_detail or f"BUY {buy_count} GET {free_count} FREE"
                elif qualifying_qty > 1:
                    nd.promo_type = self._promo_type.MUST_BUY.value
                    nd.promo_detail = promo_detail or f"When You Buy {qualifying_qty}"
                else:
                    nd.promo_type = self._promo_type.STANDARD.value
                    nd.promo_detail = None
                nd.qualifying_qty = qualifying_qty
                nd.base_price = item_base
                nd.source_type = "app_eligible_items"
                new_deals.append(nd)

        if not new_deals:
            return 0

        inserted = self.db.record_deals(new_deals)
        print(
            f"  [Enrich Bridge] Recorded {inserted} disambiguated deals "
            f"into deals.db (Flyer ID: {self.latest_flyer_id})."
        )
        try:
            self.db.purge_unpriced_and_generic_observations(
                self.latest_flyer_id,
                offer_title or desc,
                purge_generic=purge_generic,
            )
        except Exception as e:
            print(f"  [Enrich Bridge] Warning clearing generic/parent deal: {e}")
        return inserted


def _apply_effective_deal_price(db: DealsDatabase, d: Dict[str, Any], base_price: float, label: str) -> None:
    """Compute effective promo price from a shelf base_price and persist to DealsDatabase."""
    from .normalizer.units import recalc_unit_price
    from .promo_extractor import PromoExtractor
    from .promo_patterns import PromoInfo

    p_detail = d.get("promo_detail") or ""
    promo_info = PromoExtractor.extract_promo(p_detail)
    if not promo_info and d.get("promo_type") == PromoType.BOGO.value:
        promo_info = PromoInfo(
            promo_type=PromoType.BOGO.value,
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


def _resolve_cached_shelf_prices(db: DealsDatabase, deal_map: Dict[str, List[Dict[str, Any]]]):
    """Resolve unpriced deals from local DB shelf-price cache; return (cached_count, remaining_queries)."""
    cached_count = 0
    queries_needing_app = []
    for term, d_list in deal_map.items():
        cached_price = next((d["last_shelf_price"] for d in d_list if d.get("last_shelf_price") and d["last_shelf_price"] > 0), None)
        if not cached_price:
            for d in d_list:
                hist_price = db.get_historical_shelf_price(d["product_id"], d.get("canonical_name"))
                if hist_price:
                    cached_price = hist_price
                    break
        if cached_price and cached_price > 0:
            cached_count += 1
            for d in d_list:
                _apply_effective_deal_price(db, d, cached_price, "Cached Shelf Price")
        else:
            queries_needing_app.append(term)
    return cached_count, queries_needing_app


def _apply_app_shelf_prices(
    db: DealsDatabase,
    flyer_id: int,
    deal_map: Dict[str, List[Dict[str, Any]]],
    app_prices: Dict[str, float],
) -> None:
    """Persist app-scraped shelf prices, queuing batch duplicates and >25% base-price drifts."""
    price_terms: Dict[float, List[str]] = {}
    for _term, _price in app_prices.items():
        if _price:
            price_terms.setdefault(round(float(_price), 2), []).append(_term)
    suspicious_batch_prices = {p for p, terms in price_terms.items() if len(terms) >= 3}

    for term, price in app_prices.items():
        matching_deals = deal_map.get(term, [])
        if not (matching_deals and price):
            continue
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
            _apply_effective_deal_price(db, d, price, "App Scraped Price")


def _run_disambiguation(db: DealsDatabase, disambiguate_fn) -> None:
    """Invoke app collage/bundle disambiguation with backwards-compatible signature fallback."""
    if not disambiguate_fn:
        return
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


def enrich_deals_with_app(
    db: DealsDatabase,
    flyer_id: int,
    *,
    bridge: Optional[AppEnrichmentBridge] = None,
) -> None:
    """Enrich unpriced and BOGO deals via an explicit AppEnrichmentBridge or local DB cache fallback."""
    from .normalizer.cleaner import clean_search_term, is_generic_placeholder

    lookup_shelf_fn = bridge.lookup_shelf_prices if bridge is not None else None
    disambiguate_fn = bridge.enrich_weekly_ad_ambiguous_deals if bridge is not None else None
    if not lookup_shelf_fn:
        print("  [App Enrichment] No mobile app bridge provided. Resolving unpriced deals via local database cache...")

    unpriced_deals = [
        d for d in db.get_deals_for_flyer(flyer_id)
        if (d.get("advertised_price") is None or d.get("advertised_price") == 0)
        and not is_generic_placeholder(d["canonical_name"])
    ]

    if unpriced_deals:
        print(f"  [App Enrichment] Found {len(unpriced_deals)} unpriced deals. Resolving shelf prices...")
        deal_map: Dict[str, List[Dict[str, Any]]] = {}
        for d in unpriced_deals:
            term = d.get("brand") or clean_search_term(d.get("canonical_name") or d.get("raw_title") or "")
            if term and len(term) >= 2:
                deal_map.setdefault(term, []).append(d)

        cached_count, queries_needing_app = _resolve_cached_shelf_prices(db, deal_map)
        if queries_needing_app:
            if lookup_shelf_fn:
                print(f"  [App Enrichment] Querying app for {len(queries_needing_app)} uncached items...")
                _apply_app_shelf_prices(db, flyer_id, deal_map, lookup_shelf_fn(queries_needing_app))
            else:
                print(f"  [App Enrichment] Local cache resolved {cached_count} items. ({len(queries_needing_app)} items require live bridge)")
    else:
        print("  [App Enrichment] No unpriced deals requiring shelf price lookup.")

    _run_disambiguation(db, disambiguate_fn)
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
        print("  [App Enrichment] Running local DB cache resolution (pass --no-enrich-app to skip, or run app_automation.src.bridge.circular_bridge for live mobile enrichment).")
        enrich_deals_with_app(db, weekly_ad.id, bridge=None)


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
            store_list = [(c.zip, c.merchant) for c in get_all_store_configs(enabled_only=True)]
        for z, m in store_list:
            try:
                sync_fn(z, m, front_page_only=args.front_page_only, enrich_app=enrich_app, db_path=args.db, **extra_kwargs)
            except (OSError, RuntimeError, ValueError, KeyError) as exc:
                print(f"[ERROR] Failed syncing {m} ({z}): {exc}")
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
