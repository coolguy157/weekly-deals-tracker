"""
Command-Line Interface for Weekly Deals & Price History Tracker.
"""

import argparse
import sys

from contracts.badges import BadgeKey
from .badges import ATL_BADGE_KEYS
from .database import DealsDatabase
from .analyzer import DealAnalyzer
from .formatter import (
    format_unit_price,
    render_filtered_report,
    render_smart_digest,
)
from .normalizer.cleaner import is_generic_placeholder
from .normalizer.categories import (
    ALCOHOL_KEYWORDS,
    BEER_SELTZER_BRAND_PATTERN,
    WINE_BRAND_PATTERN,
    is_alcohol_deal,
)

# Modular services & pipeline imports
from .stores import STORE_PRESETS, get_all_store_configs, resolve_store  # noqa: F401
from .sync_pipeline import (
    load_dotenv,
    _resolve_merchant_filter,
    _sync_single_store,  # noqa: F401
    parse_store_configs,  # noqa: F401
    enrich_deals_with_app,
    cmd_sync,
)
from .export_service import (
    cmd_export,
    cmd_renormalize,
)

if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass


def cmd_lint(args: argparse.Namespace) -> None:
    """Audit database for data quality issues, fused chimera products, and categorization anomalies."""
    from .linter import DealLinter
    db = DealsDatabase(args.db)
    linter = DealLinter()
    issues = linter.lint_database(db)
    if not issues:
        print("--- [LINT AUDIT] | All products passed quality checks (0 issues found) ---")
        return

    errors = [i for i in issues if i.severity == "error"]
    warnings = [i for i in issues if i.severity == "warning"]

    print(f"--- [LINT AUDIT] | Found {len(issues)} issues ({len(errors)} errors, {len(warnings)} warnings) ---")
    for issue in issues:
        p_info = f"[PID: {issue.product_id}] " if issue.product_id else ""
        b_info = f" (Brand: {issue.brand})" if issue.brand else ""
        c_info = f" [Cat: {issue.category}]" if issue.category else ""
        print(f"  • [{issue.severity.upper()}] {issue.issue_type}: {p_info}'{issue.canonical_name}'{b_info}{c_info}")
        print(f"    -> {issue.message}")

    if errors and getattr(args, "strict", False):
        sys.exit(1)


def _queue_list(db: DealsDatabase, args: argparse.Namespace) -> None:
    items = db.get_review_queue(status=args.status, flyer_id=args.flyer_id)
    if not items:
        status_desc = f"'{args.status}' " if args.status and args.status != "all" else ""
        print(f"--- [REVIEW QUEUE] | No {status_desc}deals in queue (all clear) ---")
        return

    print(f"--- [REVIEW QUEUE] | Found {len(items)} {args.status.upper() if args.status else 'PENDING'} item(s) ---")
    for it in items:
        p_str = f"${it['advertised_price']:.2f}" if it.get("advertised_price") is not None else "See ad"
        u_str = f" (${it['unit_price']:.4f}/{it['unit_type']})" if it.get("unit_price") and it.get("unit_type") else ""
        size_str = f" [{it['unit_size']} {it['unit_type']}]" if it.get("unit_size") and it.get("unit_type") else ""
        m_str = f" [{it['merchant']}]" if it.get("merchant") else ""
        q_status = "QUARANTINED" if it.get("is_quarantined") else "ACTIVE"
        print(f"  • [#{it['review_id']}] Deal ID: {it['deal_id']} | '{it['canonical_name']}'{size_str}{m_str}")
        print(f"    Price: {p_str}{u_str} | Status: {it['status'].upper()} ({q_status}) | Flagged: {str(it['flagged_at'] or '')[:19]}")
        print(f"    Issue: {it['issue_type']} ({it['severity'].upper()}) -> {it['reason']}")
        if it.get("suggested_action"):
            print(f"    Action: {it['suggested_action']}")
        if it.get("resolution_notes"):
            print(f"    Notes: {it['resolution_notes']}")
        print()


def _queue_show(db: DealsDatabase, args: argparse.Namespace) -> None:
    item = db.get_review_item(args.id)
    if not item:
        print(f"Review item / Deal ID {args.id} not found in queue.")
        return

    print(f"--- [REVIEW QUEUE ITEM #{item['review_id']}] ---")
    print(f"Deal ID:           {item['deal_id']}")
    print(f"Flyer ID:          {item['flyer_id']} ({item.get('merchant', 'N/A')}) | Valid: {str(item.get('valid_from', ''))[:10]} to {str(item.get('valid_to', ''))[:10]}")
    print(f"Product ID:        {item['product_id']}")
    print(f"Canonical Name:    {item['canonical_name']}")
    print(f"Brand / Commodity: {item.get('brand') or 'N/A'} / {item.get('category') or 'N/A'}")
    print(f"Raw Title:         {item.get('raw_title') or 'N/A'}")
    p_val = f"${item['advertised_price']:.2f}" if item.get('advertised_price') is not None else "See ad"
    print(f"Advertised Price:  {p_val}")
    u_val = f"${item['unit_price']:.4f}/{item.get('unit_type')}" if item.get('unit_price') is not None else "N/A"
    print(f"Unit Price:        {u_val}")
    print(f"Unit Size / Type:  {item.get('unit_size')} {item.get('unit_type')}")
    print(f"Status:            {item['status'].upper()} (Quarantined: {bool(item.get('is_quarantined'))})")
    print(f"Issue Type:        {item['issue_type']} ({item['severity'].upper()})")
    print(f"Reason:            {item['reason']}")
    if item.get("suggested_action"):
        print(f"Suggested Action:  {item['suggested_action']}")
    if item.get("resolved_at"):
        print(f"Resolved At:       {item['resolved_at']}")
    if item.get("resolution_notes"):
        print(f"Resolution Notes:  {item['resolution_notes']}")


def _queue_approve(db: DealsDatabase, args: argparse.Namespace) -> None:
    if db.approve_deal(args.id, notes=args.notes):
        print(f"Successfully approved item {args.id} and released deal from quarantine.")
    else:
        print(f"Review item / Deal ID {args.id} not found.")


def _queue_dismiss(db: DealsDatabase, args: argparse.Namespace) -> None:
    if db.dismiss_deal(args.id, notes=args.notes):
        print(f"Successfully dismissed item {args.id} as invalid (kept quarantined and untrusted).")
    else:
        print(f"Review item / Deal ID {args.id} not found.")


def _queue_fix(db: DealsDatabase, args: argparse.Namespace) -> None:
    if args.should_test == "yes":
        raw_tname = (args.test_name or "").strip()
        if not raw_tname:
            print("Error: --test-name is required when --should-test yes is specified.")
            sys.exit(2)
        func_name = raw_tname.split("::")[-1].strip()
        from pathlib import Path
        tests_dir = Path(__file__).resolve().parent.parent / "tests"
        found_test = tests_dir.exists() and any(
            f"def {func_name}(" in tf.read_text(encoding="utf-8", errors="ignore")
            for tf in tests_dir.glob("test_*.py")
        )
        if not found_test:
            print(f"Error: Regression test 'def {func_name}(' not found in {tests_dir}. Add the test before closing this item.")
            sys.exit(2)
    test_tag = f"test={args.test_name}" if args.should_test == "yes" else "no-test"
    notes_with_meta = f"[should-test:{args.should_test} | {test_tag}] {args.notes}"
    success = db.fix_deal(
        identifier=args.id,
        advertised_price=args.price,
        unit_price=args.unit_price,
        unit_size=args.unit_size,
        unit_type=args.unit_type,
        notes=notes_with_meta,
    )
    if success:
        print(f"Successfully fixed deal {args.id} ({test_tag}) and released from quarantine.")
    else:
        print(f"Review item / Deal ID {args.id} not found.")


_QUEUE_ACTION_HANDLERS = {
    "list": _queue_list,
    "show": _queue_show,
    "approve": _queue_approve,
    "dismiss": _queue_dismiss,
    "fix": _queue_fix,
}


def cmd_queue(args: argparse.Namespace) -> None:
    """Manage the deal anomaly review and quarantine queue."""
    db = DealsDatabase(args.db)
    action = getattr(args, "queue_action", "list") or "list"
    handler = _QUEUE_ACTION_HANDLERS.get(action)
    if handler:
        handler(db, args)

    elif action == "scan":
        from .linter import DealLinter
        linter = DealLinter()
        flagged = linter.audit_and_queue_deals(db, flyer_id=args.flyer_id)
        print(f"--- [REVIEW QUEUE SCAN] | Flagged and queued {len(flagged)} suspicious deal(s) ---")
        for f in flagged:
            print(f"  • [{f.severity.upper()}] {f.issue_type} (Deal {f.deal_id}): {f.canonical_name} -> {f.message}")


def cmd_enrich(args: argparse.Namespace) -> None:
    """Enrich unpriced and BOGO deals by querying the mobile app for promos and shelf prices."""
    db = DealsDatabase(args.db)
    merchant = _resolve_merchant_filter(args)
    flyer_id = args.flyer_id or db.get_latest_flyer_id(merchant)
    if not flyer_id:
        print(f"No active circular found for merchant '{merchant}'. Run 'sync' first.")
        return
    enrich_deals_with_app(db, flyer_id, bridge=None)


def cmd_deals(args: argparse.Namespace) -> None:
    """Display analyzed deals for the latest circular with clean terminal digest formatting."""
    db = DealsDatabase(args.db)
    analyzer = DealAnalyzer(db)

    merchant = _resolve_merchant_filter(args)
    flyer_id = args.flyer_id or db.get_latest_flyer_id(merchant)
    if not flyer_id:
        target_str = f"merchant '{merchant}'" if merchant else "any circular"
        print(f"No circulars found in database for {target_str}. Run 'sync' first.")
        return

    verbose = getattr(args, "verbose", False)

    # If user explicitly requested front_page_only via flag, respect it
    evaluations = analyzer.evaluate_flyer(flyer_id, front_page_only=args.front_page_only)

    if args.query:
        tokens = args.query.lower().split()
        evaluations = [
            e for e in evaluations
            if all(
                tok in f"{e.canonical_name} {getattr(e, 'ad_title', '') or ''} {e.brand or ''} {e.category or ''} {e.promo_detail or ''} {e.summary_reason or ''}".lower()
                for tok in tokens
            )
        ]

    if getattr(args, "category", None):
        cat_filter = args.category.lower()
        evaluations = [
            e for e in evaluations
            if (e.category and cat_filter in e.category.lower()) or (cat_filter in e.canonical_name.lower())
        ]

    if args.atl_only:
        evaluations = [e for e in evaluations if e.badge in ATL_BADGE_KEYS]

    if getattr(args, "cat_best_only", False):
        evaluations = [e for e in evaluations if getattr(e, "is_category_best", False)]

    if getattr(args, "price_hikes_only", False):
        evaluations = [e for e in evaluations if e.badge == BadgeKey.PRICE_HIKE.value]

    if getattr(args, "sort_unit_price", False):
        evaluations.sort(key=lambda x: (x.unit_price is None, x.unit_price or 999999, x.current_price or 999999))

    # Filter out unpriced [SEE AD] items by default unless explicitly requested or query searched
    has_custom_filter = bool(args.query or args.atl_only or getattr(args, "cat_best_only", False) or getattr(args, "price_hikes_only", False) or args.all_pages or getattr(args, "sort_unit_price", False) or getattr(args, "category", None))
    see_ad_count = sum(1 for e in evaluations if e.badge == BadgeKey.SEE_AD.value)

    if not args.include_see_ad and not args.query:
        evaluations_priced = [e for e in evaluations if e.badge != BadgeKey.SEE_AD.value]
    else:
        evaluations_priced = evaluations

    # Filter out generic placeholder umbrella tiles (e.g. 'Assorted Products', 'Assorted Items') from standard digest
    if not args.query:
        evaluations_priced = [e for e in evaluations_priced if not is_generic_placeholder(e.canonical_name)]

    # Filter out alcohol by default unless explicitly requested via --include-alcohol
    # or explicitly queried (e.g. -q beer, -q wine, -c Wine, -c Beer)
    include_alcohol = getattr(args, "include_alcohol", False)
    q_lower = (args.query or "").lower()
    query_is_alcohol = bool(
        q_lower
        and (
            "alcohol" in q_lower
            or "spirits" in q_lower
            or "liquor" in q_lower
            or ALCOHOL_KEYWORDS.search(q_lower)
            or WINE_BRAND_PATTERN.search(q_lower)
            or BEER_SELTZER_BRAND_PATTERN.search(q_lower)
        )
    )
    cat_is_alcohol = bool(getattr(args, "category", None) and any(k in args.category.lower() for k in ("wine", "beer", "liquor", "spirits", "alcohol")))

    if not include_alcohol and not query_is_alcohol and not cat_is_alcohol:
        evaluations_priced = [e for e in evaluations_priced if not is_alcohol_deal(e)]

    show_skus = getattr(args, "skus", False)
    flat = getattr(args, "flat", False)

    # If --all or a specific search/filter is specified, print direct matching list
    if has_custom_filter or args.front_page_only:
        title = "ALL CIRCULAR DEALS" if args.all_pages else "WEEKLY DEALS REPORT"
        render_filtered_report(
            evaluations=evaluations_priced,
            flyer_id=flyer_id,
            title=title,
            verbose=verbose,
            see_ad_omitted_count=(see_ad_count if not args.include_see_ad and not args.query else 0),
            search_query=args.query,
            show_skus=show_skus,
            flat=flat,
        )
        return

    # DEFAULT SMART DIGEST VIEW: Front Page (Cover) + Circular-Wide Price Hikes & All-Time Lows
    render_smart_digest(
        evaluations=evaluations_priced,
        total_circular_items=len(evaluations),
        flyer_id=flyer_id,
        verbose=verbose,
        show_skus=show_skus,
        flat=flat,
    )


def _print_flat_history(db: DealsDatabase, args: argparse.Namespace, merchant: str | None) -> None:
    products = db.search_products(args.query, merchant=merchant)
    if not products:
        target_str = f" for store '{merchant}'" if merchant else ""
        print(f"No products found matching '{args.query}'{target_str}.")
        return
    limit = getattr(args, "limit", None) or len(products)
    shown = products[:limit]
    limit_note = f" (showing first {len(shown)} - use --limit to view more)" if len(shown) < len(products) else ""
    print(f"\nFound {len(products)} matching product(s){limit_note}:\n")
    for p in shown:
        brand_str = f"Brand: {p.get('brand')}" if p.get("brand") else "Brand: N/A"
        cat_str = f" | Commodity: {p.get('category')}" if p.get("category") else ""
        print(f"--- Product: {p['canonical_name']} ({brand_str}{cat_str}) ---")
        history = db.get_product_price_history(p["product_id"], trusted_only=args.trusted_only, merchant=merchant)
        if not history:
            print("   No recorded price observations.")
            continue
        for h in history:
            valid_from = (h.get("valid_from") or "")[:10]
            valid_to = (h.get("valid_to") or "")[:10]
            price = f"${h['advertised_price']:.2f}" if h.get("advertised_price") is not None else "See ad"
            u_fmt = format_unit_price(h.get("unit_price"), h.get("unit_type")) if (h.get("unit_price") is not None and h.get("unit_type")) else ""
            unit_str = f" ({u_fmt})" if u_fmt else ""
            page_info = f"Page {h['page_number']}" + (" (Front Page)" if h["is_front_page"] else "")
            merchant_info = f" [{h['merchant']}]" if h.get("merchant") else ""
            trust_info = "" if h.get("is_trusted", 1) else " \033[93m[Untrusted / Backfill]\033[0m"
            doorbuster_info = " \033[95m[Doorbuster / Outlier]\033[0m" if h.get("promo_type") in ("doorbuster", "outlier") else ""
            deal_id_str = f" [Deal ID: {h['deal_id']}]" if "deal_id" in h else ""
            print(f"   • [{valid_from} - {valid_to}] Price: {price}{unit_str} ({page_info}){merchant_info}{doorbuster_info}{trust_info}{deal_id_str}")
        print()


def _format_group_run_range(r: dict, group_title: str) -> tuple[str, str, str]:
    if r["min_price"] is None:
        price_str = "See ad"
    elif abs(r["min_price"] - r["max_price"]) < 0.01:
        price_str = f"${r['min_price']:.2f}"
    else:
        price_str = f"${r['min_price']:.2f} - ${r['max_price']:.2f}"

    unit_str = ""
    if r["min_unit_price"] is not None and r["unit_type"]:
        u_type = r["unit_type"]
        if abs(r["min_unit_price"] - r["max_unit_price"]) < 0.0001:
            unit_str = f" (${r['min_unit_price']:.2f}/{u_type})"
        else:
            unit_str = f" (${r['min_unit_price']:.2f}-${r['max_unit_price']:.2f}/{u_type})"

    vars_list = r["varieties"]
    if len(vars_list) > 1:
        sample = ", ".join(vars_list[:3])
        more = f", +{len(vars_list)-3} more" if len(vars_list) > 3 else ""
        var_str = f" [{len(vars_list)} varieties: {sample}{more}]"
    elif len(vars_list) == 1 and vars_list[0].lower() != group_title.lower():
        var_str = f" ({vars_list[0]})"
    else:
        var_str = ""
    return price_str, unit_str, var_str


def cmd_history(args: argparse.Namespace) -> None:
    """Display price history timeline for a product or ad group."""
    db = DealsDatabase(args.db)
    merchant = _resolve_merchant_filter(args)
    if getattr(args, "flat", False):
        _print_flat_history(db, args, merchant)
        return

    groups = db.get_grouped_price_history(args.query, merchant=merchant, trusted_only=args.trusted_only)
    if not groups:
        target_str = f" for store '{merchant}'" if merchant else ""
        print(f"No product ads or items found matching '{args.query}'{target_str}.")
        return

    limit = getattr(args, "limit", None) or len(groups)
    shown = groups[:limit]
    limit_note = f" (showing first {len(shown)} - use --limit to view more)" if len(shown) < len(groups) else ""
    print(f"\nFound {len(groups)} matching ad / product group(s){limit_note}:\n")
    show_skus = getattr(args, "skus", False)

    for g in shown:
        brands = g["brands"]
        brand_str = (f"Brand: {', '.join(brands[:3])}" + (f" (+{len(brands)-3} more)" if len(brands) > 3 else "")) if brands else "Brand: N/A"
        cat_str = f" | Commodity: {', '.join(g['categories'][:2])}" if g["categories"] else ""
        print(f"--- Group: {g['title']} ({brand_str}{cat_str}) ---")
        if not g["runs"]:
            print("   No recorded price observations.\n")
            continue
        for r in g["runs"]:
            price_str, unit_str, var_str = _format_group_run_range(r, g["title"])
            promo_info = f" • {r['promo_detail']}" if r["promo_detail"] else ""
            pages_str = ",".join(map(str, r["pages"])) if r["pages"] else "1"
            page_info = f"Page {pages_str}" + (" (Front Page)" if r["is_front_page"] else "")
            merchant_info = f" [{r['merchant']}]" if r.get("merchant") else ""
            trust_info = "" if r["is_trusted"] else " \033[93m[Untrusted / Backfill]\033[0m"
            doorbuster_info = " \033[95m[Doorbuster / Outlier]\033[0m" if r["is_doorbuster"] else ""

            print(f"   • [{r['valid_from']} - {r['valid_to']}] Price: {price_str}{unit_str}{promo_info} ({page_info}){merchant_info}{doorbuster_info}{trust_info}{var_str}")

            if show_skus and len(r["observations"]) > 1:
                for obs in r["observations"]:
                    p = f"${obs['advertised_price']:.2f}" if obs.get("advertised_price") is not None else "See ad"
                    u = f" ({obs['unit_price']:.2f}/{obs['unit_type']})" if obs.get("unit_price") and obs.get("unit_type") else ""
                    print(f"       - {obs['canonical_name']}: {p}{u} [Deal ID: {obs['deal_id']}]")
        print()


def cmd_mark_trust(args: argparse.Namespace) -> None:
    """Mark circulars or deals as trusted or untrusted."""
    db = DealsDatabase(args.db)
    is_trusted = (args.action == "trust")
    if args.flyer_id:
        db.mark_flyer_trust(args.flyer_id, is_trusted=is_trusted)
        print(f"Marked flyer {args.flyer_id} and all its deals as {'TRUSTED' if is_trusted else 'UNTRUSTED'}.")
    elif args.all_past:
        # Keep latest live circular trusted by default
        latest_id = db.get_latest_flyer_id()
        except_ids = [latest_id] if (latest_id and not args.include_current) else []
        count = db.mark_all_past_deals_trust(is_trusted=is_trusted, except_flyer_ids=except_ids)
        print(f"Marked {count} past deal observations as {'TRUSTED' if is_trusted else 'UNTRUSTED'}.")


def cmd_mark_doorbuster(args: argparse.Namespace) -> None:
    """Mark a flyer or deal observation as a doorbuster / outlier promo."""
    db = DealsDatabase(args.db)
    is_doorbuster = (args.action == "tag")

    if args.deal_id:
        success = db.mark_deal_doorbuster(args.deal_id, is_doorbuster=is_doorbuster)
        status = "DOORBUSTER / OUTLIER" if is_doorbuster else "STANDARD PROMO"
        if success:
            print(f"Successfully marked deal {args.deal_id} as {status}.")
        else:
            print(f"Deal ID {args.deal_id} not found.")
    elif args.flyer_id:
        count = db.mark_flyer_doorbuster(args.flyer_id, is_doorbuster=is_doorbuster)
        status = "DOORBUSTER / OUTLIER" if is_doorbuster else "STANDARD PROMO"
        print(f"Marked {count} deals in flyer {args.flyer_id} as {status}.")


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(
        description="Weekly Deals & Price History Tracker CLI",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--db", type=str, default=None, help="Path to custom SQLite DB file")

    subparsers = parser.add_subparsers(dest="command", help="Subcommand to execute")

    # sync
    p_sync = subparsers.add_parser("sync", help="Fetch & ingest active circular")
    p_sync.add_argument("--store", type=str, default=None, help="Preset store alias (e.g. 'giant', 'lewisburg', 'tomthumb'; default: 'tomthumb')")
    p_sync.add_argument("--zip", type=str, default=None, help="5-digit Postal / ZIP code (or set TRACKER_ZIP in .env)")
    p_sync.add_argument("-m", "--merchant", type=str, default=None, help="Merchant banner filter (e.g. 'Giant', 'Tom Thumb')")
    p_sync.add_argument("--all-stores", action="store_true", help="Sync all configured stores (from TRACKER_STORES in .env or presets)")
    p_sync.add_argument("--front-page-only", action="store_true", help="Ingest front page only")
    p_sync.add_argument("--front-page-number", type=int, default=None, help="Explicit front page number (overrides auto-detection for Savings Lock inserts)")
    p_sync.add_argument("--enrich-app", dest="enrich_app", action="store_true", default=False, help="Bridge with Tom Thumb mobile app to harvest in-app viewer promos and search base shelf prices (opt-in)")
    p_sync.add_argument("--no-enrich-app", dest="enrich_app", action="store_false", help="Skip mobile app bridge enrichment")
    p_sync.add_argument("--if-needed", action="store_true", help="Only run sync if current circular is expired, missing, or needs BxGy resolution")

    # deals
    p_deals = subparsers.add_parser("deals", help="List evaluated deals for latest circular")
    p_deals.add_argument("-q", "--query", type=str, default=None, help="Filter deals by keyword or generic item (e.g. 'bacon', 'milk')")
    p_deals.add_argument("-c", "--category", type=str, default=None, help="Filter deals by commodity category (e.g. 'Cheese', 'Bacon')")
    p_deals.add_argument("--store", type=str, default=None, help="Preset store alias (e.g. 'giant', 'tomthumb'; default: 'tomthumb')")
    p_deals.add_argument("-m", "--merchant", type=str, default=None, help="Merchant banner (e.g. 'Giant', 'Tom Thumb')")
    p_deals.add_argument("--flyer-id", type=int, default=None, help="Specific circular flyer ID")
    p_deals.add_argument("--front-page-only", action="store_true", help="Filter front page deals only")
    p_deals.add_argument("--atl-only", action="store_true", help="Filter All-Time Lows only")
    p_deals.add_argument("--cat-best", "--category-best", dest="cat_best_only", action="store_true", help="Filter deals that are the lowest unit price across their generic commodity category")
    p_deals.add_argument("--hikes-only", "--price-hikes-only", dest="price_hikes_only", action="store_true", help="Filter Price Hikes only")
    p_deals.add_argument("--all", "--all-pages", dest="all_pages", action="store_true", help="Show all items across all circular pages")
    p_deals.add_argument("--include-see-ad", action="store_true", help="Include unpriced promotional tiles and bundle headers")
    p_deals.add_argument("--include-alcohol", action="store_true", help="Include beer, wine, and spirits in deals output (omitted by default)")
    p_deals.add_argument("--sort-unit-price", "--sort-by-unit-price", dest="sort_unit_price", action="store_true", help="Sort deals by unit price ($/unit) ascending")
    p_deals.add_argument("--skus", "--all-skus", dest="skus", action="store_true", help="Display full breakdown of individual SKUs / varieties under each ad group")
    p_deals.add_argument("--flat", action="store_true", help="Display unmerged individual product records (legacy view)")
    p_deals.add_argument("-v", "--verbose", action="store_true", help="Show multi-line detailed cards for each item")

    # history
    p_hist = subparsers.add_parser("history", help="Show price history of a product or ad group")
    p_hist.add_argument("query", type=str, help="Product name, brand, or circular ad to search")
    p_hist.add_argument("--store", type=str, default=None, help="Filter history by preset store alias (default: 'tomthumb')")
    p_hist.add_argument("-m", "--merchant", type=str, default=None, help="Filter history by merchant banner (e.g. 'Giant', 'Tom Thumb')")
    p_hist.add_argument("--trusted-only", action="store_true", help="Show only verified/trusted deal observations")
    p_hist.add_argument("-n", "--limit", type=int, default=None, help="Maximum number of matching groups to display")
    p_hist.add_argument("--skus", "--all-skus", dest="skus", action="store_true", help="Display full breakdown of individual SKUs / flavors under each group")
    p_hist.add_argument("--flat", action="store_true", help="Display unmerged individual product records (legacy view)")

    # mark-trust
    p_trust = subparsers.add_parser("mark-trust", help="Set trust / verification flag on deals")
    p_trust.add_argument("action", choices=["trust", "untrust"], help="Action to set")
    p_trust.add_argument("--flyer-id", type=int, default=None, help="Specific flyer ID to flag")
    p_trust.add_argument("--all-past", action="store_true", help="Flag all historical past circulars")
    p_trust.add_argument("--include-current", action="store_true", help="Include current live sync flyer")

    # mark-doorbuster
    p_door = subparsers.add_parser("mark-doorbuster", help="Tag or untag outlier / doorbuster promos")
    p_door.add_argument("action", choices=["tag", "untag"], help="Action to set (tag as doorbuster or untag to standard)")
    p_door.add_argument("--deal-id", type=int, default=None, help="Specific deal observation ID")
    p_door.add_argument("--flyer-id", type=int, default=None, help="Entire flyer ID to tag")

    # export
    p_exp = subparsers.add_parser("export", help="Export evaluated deals to file")
    p_exp.add_argument("--format", choices=["json", "csv"], default="json", help="Export format")
    p_exp.add_argument("-o", "--output", type=str, default="deals_export.json", help="Output file path")
    p_exp.add_argument("--store", type=str, default=None, help="Preset store alias (default: 'giant' for web export)")
    p_exp.add_argument("--all-stores", action="store_true", help="Export stores.json + deals/<slug>.json for all enabled export stores")
    p_exp.add_argument("--out-dir", type=str, default=None, help="Output directory for --all-stores (defaults to parent of --output)")
    p_exp.add_argument("-m", "--merchant", type=str, default=None, help="Merchant banner")
    p_exp.add_argument("--flyer-id", type=int, default=None, help="Specific flyer ID")
    p_exp.add_argument("--front-page-only", action="store_true", help="Front page deals only")

    # stores
    p_stores = subparsers.add_parser("stores", help="Inspect configured stores and metro areas")
    stores_subs = p_stores.add_subparsers(dest="stores_action")
    stores_subs.add_parser("list", help="List all configured stores from stores.json")

    # renormalize
    subparsers.add_parser("renormalize", help="Reconcile and disaggregate all past compound deals")

    # lint
    p_lint = subparsers.add_parser("lint", help="Audit database products for chimera titles and categorization conflicts")
    p_lint.add_argument("--strict", action="store_true", help="Exit with code 1 if errors are found")

    # enrich
    p_enrich = subparsers.add_parser("enrich", help="Enrich unpriced deals with mobile app promos & shelf prices")
    p_enrich.add_argument("--store", type=str, default=None, help="Preset store alias (default: 'tomthumb')")
    p_enrich.add_argument("-m", "--merchant", type=str, default=None, help="Merchant banner")
    p_enrich.add_argument("--flyer-id", type=int, default=None, help="Specific flyer ID")

    # queue / review
    p_queue = subparsers.add_parser("queue", aliases=["review"], help="Manage deal anomaly review & quarantine queue")
    queue_subs = p_queue.add_subparsers(dest="queue_action", help="Queue action to execute")

    # queue list
    p_q_list = queue_subs.add_parser("list", help="List items in review queue")
    p_q_list.add_argument("--status", type=str, default="pending", choices=["pending", "approved", "dismissed", "fixed", "all"], help="Filter by review status")
    p_q_list.add_argument("--flyer-id", type=int, default=None, help="Filter by circular flyer ID")

    # queue show
    p_q_show = queue_subs.add_parser("show", help="Show full details of a flagged deal")
    p_q_show.add_argument("id", type=int, help="Review ID or Deal Observation ID")

    # queue approve
    p_q_app = queue_subs.add_parser("approve", help="Approve deal and release from quarantine")
    p_q_app.add_argument("id", type=int, help="Review ID or Deal Observation ID to approve")
    p_q_app.add_argument("--notes", type=str, default=None, help="Optional approval notes")

    # queue dismiss
    p_q_dis = queue_subs.add_parser("dismiss", help="Dismiss deal as invalid / keep quarantined")
    p_q_dis.add_argument("id", type=int, help="Review ID or Deal Observation ID to dismiss")
    p_q_dis.add_argument("--notes", type=str, default=None, help="Optional dismissal reason / notes")

    # queue fix
    p_q_fix = queue_subs.add_parser("fix", help="Correct deal price or unit calculation and release from quarantine")
    p_q_fix.add_argument("id", type=int, help="Review ID or Deal Observation ID to fix")
    p_q_fix.add_argument("--should-test", type=str, required=True, choices=["yes", "no"], help="Whether this fix requires an upstream regression test ('yes' requires --test-name)")
    p_q_fix.add_argument("--test-name", type=str, default=None, help="Regression test function/file name (required when --should-test yes)")
    p_q_fix.add_argument("--notes", type=str, required=True, help="Correction notes")
    p_q_fix.add_argument("--price", type=float, default=None, help="Corrected advertised price")
    p_q_fix.add_argument("--unit-price", type=float, default=None, help="Corrected unit price ($/unit)")
    p_q_fix.add_argument("--unit-size", type=float, default=None, help="Corrected unit size (e.g. 1.0, 16.0)")
    p_q_fix.add_argument("--unit-type", type=str, default=None, help="Corrected unit type (e.g. lb, oz, ct)")

    # queue scan
    p_q_scan = queue_subs.add_parser("scan", help="Scan existing deals and queue any anomalies")
    p_q_scan.add_argument("--flyer-id", type=int, default=None, help="Specific flyer ID to scan (defaults to all)")

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(1)

    if args.command == "sync":
        cmd_sync(args)
    elif args.command == "enrich":
        cmd_enrich(args)
    elif args.command == "deals":
        cmd_deals(args)
    elif args.command == "history":
        cmd_history(args)
    elif args.command == "mark-trust":
        cmd_mark_trust(args)
    elif args.command == "mark-doorbuster":
        cmd_mark_doorbuster(args)
    elif args.command == "export":
        cmd_export(args)
    elif args.command == "stores":
        for cfg in get_all_store_configs(enabled_only=False):
            status = "enabled" if cfg.enabled else "disabled"
            exp = "export" if cfg.export.enabled else "no-export"
            print(
                f"  - {cfg.slug:<28} | {cfg.merchant:<18} | zip={cfg.zip} | metro={cfg.metro_area:<10} "
                f"| fetcher={cfg.fetcher_type:<10} | {status}, {exp}"
            )
    elif args.command == "renormalize":
        cmd_renormalize(args)
    elif args.command == "lint":
        cmd_lint(args)
    elif args.command in ("queue", "review"):
        cmd_queue(args)


if __name__ == "__main__":
    main()
