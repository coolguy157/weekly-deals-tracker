"""
Terminal formatting, ANSI color rendering, and deal card/digest presentation.
"""

import re
import shutil
import unicodedata
from typing import List, Optional, Dict, Any

from .grouping import group_evaluations, GroupedDeal


def visual_len(text: str) -> int:
    """Calculate terminal visual display width accounting for wide emoji and variation selectors."""
    clean = re.sub(r"\033\[[0-9;]*m", "", text)
    cols = 0
    for ch in clean:
        if ch in ("\ufe0f", "\u200d", "\ufe0e"):
            continue
        eaw = unicodedata.east_asian_width(ch)
        if eaw in ("F", "W") or ord(ch) >= 0x1F000 or ch in ("⭐", "⚡", "✨"):
            cols += 2
        else:
            cols += 1
    return cols


def clean_repeated_promo(s: Optional[str]) -> Optional[str]:

    """Clean duplicated or repetitive promo strings (e.g. TalkBack duplicated accessibility text)."""
    if not s:
        return s
    cleaned = s.strip()
    words = cleaned.split()
    n = len(words)
    if n >= 4 and n % 2 == 0:
        half = n // 2
        if [w.lower() for w in words[:half]] == [w.lower() for w in words[half:]]:
            cleaned = " ".join(words[:half])

    # Pattern: "When You Buy 6 or More 10% OFF When You Buy 6 or More"
    m = re.match(r"^(.*?)\s+(10%\s*OFF|\$\d+(?:\.\d{2})?\s*OFF|\d+%\s*OFF)\s+\1$", cleaned, flags=re.I)
    if m:
        cleaned = f"{m.group(2)} {m.group(1)}"

    return cleaned


from .badges import BADGE_COLORS, BADGE_LABELS


def format_badge_fixed(badge: str, width: int = 18) -> str:
    """Format deal badge with ANSI terminal color and fixed visual column padding."""
    raw = BADGE_LABELS.get(badge, f"[{badge}]")
    if width > 0:
        vlen = visual_len(raw)
        pad = max(0, width - vlen)
        padded = raw + (" " * pad)
    else:
        padded = raw

    color = BADGE_COLORS.get(badge, "")
    reset = "\033[0m" if color else ""
    return f"{color}{padded}{reset}"


def format_badge(badge: str) -> str:
    """Format deal badge with ANSI terminal color and dynamic width."""
    return format_badge_fixed(badge, width=0)


def format_price_decimal_aligned(
    min_price: Optional[float],
    max_price: Optional[float] = None,
    is_free: bool = False,
    width: int = 7,
) -> str:
    """
    Format price string space-aligned on the decimal point.
    For standard prices (e.g. $0.97, $1.97, $12.00), the decimal point is placed at column width - 2.
    """
    if is_free:
        return f"{'FREE':>{width}}"
    if min_price is None:
        return f"{'See ad':>{width}}"

    # If price range
    if max_price is not None and abs(min_price - max_price) >= 0.01:
        first_str = f"${min_price:.2f}"
        second_str = f"${max_price:.2f}"
        padded_first = f"{first_str:>{width}}"
        return f"{padded_first}-{second_str}"

    p_str = f"${min_price:.2f}"
    return f"{p_str:>{width}}"


def format_unit_price(unit_price: Optional[float], unit_type: Optional[str]) -> str:
    """Format unit price cleanly (e.g. '$0.16/oz', '$7.99/lb', '$0.25/ct')."""
    if unit_price is None or not unit_type:
        return ""
    if unit_price < 0.10:
        return f"${unit_price:.3f}/{unit_type}"
    return f"${unit_price:.2f}/{unit_type}"


def get_compact_tags(ev: Any) -> List[str]:
    """Return ordered list of compact signal tags for single-line display."""
    tags = []

    # Promo Tag (BOGO, Must Buy, Digital Coupon, Points, Spend & Save, Percent Off)
    promo_type = getattr(ev, "promo_type", "standard")
    promo_detail = clean_repeated_promo(getattr(ev, "promo_detail", None))
    # Suppress zero-value freebie artifacts like 'BUY 1 GET 0 FREE'
    if promo_detail and "get 0 free" in promo_detail.lower():
        promo_detail = None
    base_price = getattr(ev, "base_price", None)

    # Short-duration flash / 3-day sale note extraction
    flash_tag = None
    if promo_detail and "DAY SALE" in promo_detail:
        parts = [p.strip() for p in promo_detail.split("•")]
        flash_part = next((p for p in parts if "DAY SALE" in p), None)
        other_part = " • ".join(p for p in parts if "DAY SALE" not in p)
        if flash_part:
            flash_tag = f"⚡ {flash_part}"
        promo_detail = other_part if other_part else None

    if flash_tag:
        tags.append(flash_tag)

    if promo_type == "bogo" and promo_detail:
        base_str = f" (Base ${base_price:.2f})" if base_price else ""
        tags.append(f"🎁 {promo_detail}{base_str}")
    elif promo_type == "must_buy" and promo_detail:
        tags.append(f"📦 {promo_detail}")
    elif promo_type == "digital_coupon" and promo_detail:
        tags.append(f"🎟️ {promo_detail}")
    elif promo_type in ("points_redemption", "points_bonus") and promo_detail:
        m_mult = re.search(r"EARN\s+(\d+)X\s+(.*?)\s+\(~?(\d+(?:\.\d+)?)%\s*back(?:\s+in\s+.*?)?\)", promo_detail, re.IGNORECASE)
        if m_mult:
            mult_val = m_mult.group(1)
            pts_name = m_mult.group(2).strip().title()
            pct_val = m_mult.group(3)
            tags.append(f"🪙 {mult_val}X {pts_name} (~{pct_val}% back)")
        else:
            tags.append(f"🪙 {promo_detail}")
    elif promo_type == "spend_save" and promo_detail:
        tags.append(f"🏷️ {promo_detail}")
    elif promo_type == "percent_off" and promo_detail:
        tags.append(f"🏷️ {promo_detail}")
    elif promo_type == "flash_sale" and promo_detail:
        if not flash_tag:
            tags.append(f"⚡ {promo_detail}")

    # Category Best / Category context
    if getattr(ev, "is_category_best", False):
        tags.append("🏆 Cat Best")
    elif getattr(ev, "category_avg_unit_price", None) and getattr(ev, "unit_price", None):
        cat_avg = ev.category_avg_unit_price
        if ev.unit_price <= cat_avg * 0.85:
            pct = round(((cat_avg - ev.unit_price) / cat_avg) * 100)
            tags.append(f"🔥 -{pct}% cat avg")
        elif ev.unit_price > cat_avg * 1.15:
            pct = round(((ev.unit_price - cat_avg) / cat_avg) * 100)
            tags.append(f"⚠️ +{pct}% cat avg")

    # Historical price note
    badge = getattr(ev, "badge", "")
    historical_min = getattr(ev, "historical_min", None)
    current_price = getattr(ev, "current_price", None)
    if current_price is None:
        current_price = getattr(ev, "price", None)
    summary_reason = getattr(ev, "summary_reason", "")

    if badge in ("ALL_TIME_LOW", "NEW_ALL_TIME_LOW", "MATCHES_ATL"):
        past_obs = getattr(ev, "past_observations_count", 0) or 0
        pct = round(((historical_min - current_price) / historical_min) * 100) if (historical_min and current_price) else 0
        if past_obs > 0 and historical_min and current_price and current_price < (historical_min - 0.005) and pct >= 1:
            tags.append(f"🌟 -{pct}% ATL")
        elif past_obs > 0 and (
            "Matches" in summary_reason
            or badge == "MATCHES_ATL"
            or (historical_min and abs((current_price or 0) - historical_min) <= 0.005)
            or pct == 0
        ):
            tags.append("🌟 Matches ATL")
        elif past_obs > 0:
            tags.append("🌟 ATL")
    elif badge == "PRICE_HIKE":
        diff_pct = getattr(ev, "diff_pct_vs_avg", None)
        if diff_pct:
            tags.append(f"⚠️ +{round(diff_pct)}% vs avg")
        else:
            tags.append("⚠️ Price Hike")
    elif badge == "BEAT_AVERAGE":
        diff_pct = getattr(ev, "diff_pct_vs_avg", None)
        if diff_pct:
            tags.append(f"🔥 {round(diff_pct)}% vs avg")
    elif badge == "CYCLE_REFRESH":
        if "multi-week" in summary_reason.lower():
            tags.append("🔄 Multi-week")

    return tags


def format_compact_note(ev: Any) -> str:
    """Format a concise, high-signal annotation tag for clean single-line display."""
    tags = get_compact_tags(ev)
    if not tags:
        return ""

    color = "\033[91m" if getattr(ev, "badge", "") == "PRICE_HIKE" else "\033[92m"
    reset = "\033[0m"
    return f"  {color}↳ " + " • ".join(tags) + reset


def print_deal_card(ev: Any, verbose: bool = False) -> None:
    """Print a single deal observation with formatted badge and inline metadata."""
    badge_str = format_badge_fixed(ev.badge, width=18)
    is_free = (ev.badge == "POINTS_FREEBIE" or getattr(ev, "promo_type", "") == "points_redemption")
    price_str = format_price_decimal_aligned(ev.current_price, is_free=is_free, width=7)
    page_str = f"p.{ev.page_number}" + (" (Cover)" if ev.is_front_page else "")

    # Deduplicate brand tag if brand is already part of canonical product name
    brand_str = ""
    if ev.brand and ev.brand.lower() not in ev.canonical_name.lower():
        brand_str = f" [{ev.brand}]"

    u_str = format_unit_price(getattr(ev, "unit_price", None), getattr(ev, "unit_type", None))
    unit_str = f" ({u_str})" if u_str else ""

    if verbose:
        print(f" {badge_str}  {price_str}  {ev.canonical_name}{brand_str}{unit_str} ({page_str})")
        print(f"   ↳ {ev.summary_reason}\n")
    else:
        try:
            term_width = max(80, shutil.get_terminal_size(fallback=(100, 24)).columns)
        except Exception:
            term_width = 100
        target_width = max(76, term_width - 3)

        tags = get_compact_tags(ev)
        base_overhead = 1 + 18 + 2 + len(price_str) + 2 + len(brand_str) + len(unit_str) + len(f" ({page_str})")
        avail = target_width - base_overhead

        name = ev.canonical_name
        avail_for_tags = avail - min(len(name), 35)
        cur_tag_str = ""
        for t in tags:
            candidate = (cur_tag_str + " • " + t) if cur_tag_str else t
            if len(candidate) + 4 <= avail_for_tags:
                cur_tag_str = candidate
            elif not cur_tag_str and len(t) + 4 <= avail - 20:
                cur_tag_str = t
                break
            else:
                break

        tag_str = ""
        tag_len = 0
        if cur_tag_str:
            color = "\033[91m" if ev.badge == "PRICE_HIKE" else "\033[92m"
            tag_str = f"  {color}↳ {cur_tag_str}\033[0m"
            tag_len = len(cur_tag_str) + 4

        avail_name = target_width - base_overhead - tag_len
        if len(name) > avail_name and avail_name > 10:
            name = name[:avail_name - 1].rstrip() + "…"

        print(f" {badge_str}  {price_str}  {name}{brand_str}{unit_str} ({page_str}){tag_str}")


def print_grouped_deal_card(g: Any, verbose: bool = False, show_skus: bool = False) -> None:
    """Print a grouped circular ad card with price range, unit price, and variety breakdown."""
    rep = getattr(g, "representative", g)
    badge_str = format_badge_fixed(g.badge, width=18)

    # Price string space-aligned on decimal point
    is_free = (g.badge == "POINTS_FREEBIE" or getattr(rep, "promo_type", "") == "points_redemption")
    price_str = format_price_decimal_aligned(g.min_price, g.max_price, is_free=is_free, width=7)

    # Page string
    pages_list = getattr(g, "pages", [getattr(g, "page_number", 1)])
    if pages_list:
        p_num = str(pages_list[0])
    else:
        p_num = str(getattr(g, "page_number", 1))
    page_str = f"p.{p_num}*" if g.is_front_page else f"p.{p_num}"

    # Unit price string
    if g.min_unit_price is not None and g.unit_type:
        unit_str = f" ({format_unit_price(g.min_unit_price, g.unit_type)})"
    else:
        unit_str = ""

    varieties = getattr(g, "varieties", [])

    if verbose:
        if g.min_unit_price is not None and g.max_unit_price is not None and abs(g.min_unit_price - g.max_unit_price) >= 0.005 and g.unit_type:
            u_min = format_unit_price(g.min_unit_price, g.unit_type)
            u_max = format_unit_price(g.max_unit_price, g.unit_type)
            unit_str_verbose = f" ({u_min}-{u_max})"
        else:
            unit_str_verbose = unit_str

        pages_verbose = f"p.{','.join(map(str, pages_list))}" if pages_list else f"p.{getattr(g, 'page_number', 1)}"
        if g.is_front_page:
            pages_verbose += " (Cover)"
        if len(varieties) > 1:
            sample = ", ".join(varieties[:3])
            more = f", +{len(varieties)-3} more" if len(varieties) > 3 else ""
            var_note = f" [{len(varieties)} varieties: {sample}{more}]"
        else:
            var_note = ""
        print(f" {badge_str}  {price_str}  {g.title}{unit_str_verbose} ({pages_verbose}){var_note}")
        reason = getattr(rep, "summary_reason", "")
        if reason:
            print(f"   ↳ {reason}\n")
    else:
        # Strictly single-line layout budgeted to terminal width
        try:
            term_width = max(80, shutil.get_terminal_size(fallback=(100, 24)).columns)
        except Exception:
            term_width = 100
        target_width = max(76, term_width - 3)

        var_str = f" [{len(varieties)} varieties]" if len(varieties) > 1 else ""
        tags = get_compact_tags(rep)

        # Base overhead: 1 space + badge(18) + 2 spaces + price + 2 spaces + var_str + unit_str + ' (' + page_str + ')'
        base_overhead = 1 + 18 + 2 + len(price_str) + 2 + len(var_str) + len(unit_str) + len(f" ({page_str})")
        avail = target_width - base_overhead

        # Prioritize high-signal promo / ATL tags
        cur_tag_str = ""
        avail_for_tags = max(0, avail - min(len(g.title), 32))
        for t in tags:
            candidate = (cur_tag_str + " • " + t) if cur_tag_str else t
            if len(candidate) + 4 <= avail_for_tags:
                cur_tag_str = candidate
            elif not cur_tag_str and len(t) + 4 <= avail - 18:
                cur_tag_str = t
                break
            else:
                break

        tag_str = ""
        tag_len = 0
        if cur_tag_str:
            color = "\033[91m" if g.badge == "PRICE_HIKE" else "\033[92m"
            tag_str = f"  {color}↳ {cur_tag_str}\033[0m"
            tag_len = len(cur_tag_str) + 4

        avail_title = target_width - base_overhead - tag_len
        if avail_title < 18 and unit_str:
            # Drop unit string if space is tight to preserve title visibility
            base_overhead -= len(unit_str)
            unit_str = ""
            avail_title = target_width - base_overhead - tag_len

        title = g.title
        if len(title) > avail_title and avail_title > 10:
            title = title[:avail_title - 1].rstrip() + "…"

        print(f" {badge_str}  {price_str}  {title}{var_str}{unit_str} ({page_str}){tag_str}")

    if show_skus and len(getattr(g, "items", [])) > 1:
        for it in g.items:
            it_name = getattr(it, "canonical_name", None) or getattr(it, "name", "Item")
            p = getattr(it, "current_price", None)
            if p is None:
                p = getattr(it, "price", None)
            p_str = f"${p:.2f}" if p is not None else "See ad"
            u_val = getattr(it, "unit_price", None)
            u_typ = getattr(it, "unit_type", None)
            u_str = f" ({format_unit_price(u_val, u_typ)})" if u_val and u_typ else ""
            deal_id = getattr(it, "deal_id", None)
            did_str = f" [Deal ID: {deal_id}]" if deal_id else ""
            print(f"       - {it_name}: {p_str}{u_str}{did_str}")


def render_filtered_report(
    evaluations: List[Any],
    flyer_id: int,
    title: str = "WEEKLY DEALS REPORT",
    verbose: bool = False,
    see_ad_omitted_count: int = 0,
    search_query: Optional[str] = None,
    show_skus: bool = False,
    flat: bool = False,
) -> None:
    """Render filtered report of deal cards, grouped by circular ad by default."""
    if flat:
        print(f"\n{'='*76}")
        print(f" {title} (Flyer ID: {flyer_id}) - {len(evaluations)} items")
        print(f"{'='*76}\n")

        for ev in evaluations:
            print_deal_card(ev, verbose=verbose)
    else:
        groups = group_evaluations(evaluations)
        total_items = sum(len(g.items) for g in groups)
        print(f"\n{'='*76}")
        print(f" {title} (Flyer ID: {flyer_id}) - {len(groups)} circular ads ({total_items} items)")
        print(f"{'='*76}\n")

        for g in groups:
            print_grouped_deal_card(g, verbose=verbose, show_skus=show_skus)

    if see_ad_omitted_count > 0:
        print(f"\nℹ️  Omitted {see_ad_omitted_count} unpriced promotional tiles (use --include-see-ad to display).")

    if search_query:
        print(f"\n💡 Search full price history across all circulars: cli history \"{search_query}\"")
    print()


def render_smart_digest(
    evaluations: List[Any],
    total_circular_items: int,
    flyer_id: int,
    verbose: bool = False,
    show_skus: bool = False,
    flat: bool = False,
) -> None:
    """Render default 3-tier digest: Front Page + Inside Price Hikes & All-Time Lows / Category Bests."""
    from .normalizer.cleaner import GENERIC_PLACEHOLDER_NAMES

    def _is_basket_coupon(it: Any) -> bool:
        promo_type = getattr(it, "promo_type", "") or ""
        badge = getattr(it, "badge", "") or ""
        raw_t = (getattr(it, "raw_title", "") or "").lower()
        cname = (getattr(it, "canonical_name", "") or getattr(it, "title", "") or "").strip().lower()
        promo_d = (getattr(it, "promo_detail", "") or "").lower()
        if promo_type in ("basket_coupon", "store_coupon") or badge in ("STORE_COUPON", "BASKET_COUPON"):
            return True
        if "20 off" in raw_t and "100" in raw_t:
            return True
        if "exclusive digital coupon" in raw_t or "exclusive digital coupon" in cname:
            return True
        if cname in GENERIC_PLACEHOLDER_NAMES and getattr(it, "coupon_discount", None):
            return True
        if "off $100" in promo_d or "on $100" in promo_d:
            return True
        return False

    if flat:
        basket_coupons = [e for e in evaluations if _is_basket_coupon(e)]
        front_page_deals = [e for e in evaluations if e.is_front_page and not _is_basket_coupon(e)]
        inside_hikes = [e for e in evaluations if not e.is_front_page and e.badge == "PRICE_HIKE" and not _is_basket_coupon(e)]
        inside_atls = [
            e for e in evaluations
            if not e.is_front_page
            and not _is_basket_coupon(e)
            and (e.badge in ("ALL_TIME_LOW", "NEW_ALL_TIME_LOW", "MATCHES_ATL") or getattr(e, "is_category_best", False))
        ]

        coupon_lines = []
        for bc in basket_coupons:
            detail = getattr(bc, "promo_detail", "") or getattr(bc, "summary_reason", "")
            page_info = f"p.{bc.page_number}*" if bc.is_front_page else f"p.{bc.page_number}"
            m_s = re.search(r"(?:SAVE\s+\$(\d+)|(\d+)\s*OFF).*?(?:ON|WHEN\s+YOU\s+SPEND|OF|\$)\s*\$?(\d+)", detail, re.IGNORECASE)
            if m_s:
                save_val = m_s.group(1) or m_s.group(2)
                spend_val = m_s.group(3)
                coupon_desc = f"${save_val} OFF $ {spend_val}+ with for U Digital Coupon"
            else:
                coupon_desc = detail or "$20 OFF $100+ with for U Digital Coupon"
            coupon_lines.append(f" 🎟️  STORE COUPON: {coupon_desc} ({page_info})")

        has_insert_and_cover = any(e.page_number == 1 for e in front_page_deals) and any(e.page_number > 1 for e in front_page_deals)
        insert_deals = [e for e in front_page_deals if e.page_number == 1] if has_insert_and_cover else []
        cover_deals = [e for e in front_page_deals if e.page_number > 1] if has_insert_and_cover else front_page_deals
        cover_pnum = cover_deals[0].page_number if cover_deals else 3

        print(f"\n{'='*76}")
        print(f" 🛒 WEEKLY DEALS DIGEST (Flyer ID: {flyer_id})")
        if has_insert_and_cover:
            print(f" Showing: Insert Specials ({len(insert_deals)}) + Weekly Cover ({len(cover_deals)}) + Inside Hikes ({len(inside_hikes)}) & ATLs ({len(inside_atls)})")
        else:
            print(f" Showing: Front Page Deals ({len(front_page_deals)}) + Inside Price Hikes ({len(inside_hikes)}) & ATLs/Category Bests ({len(inside_atls)})")
        for cl in coupon_lines:
            print(cl)
        print(f"{'='*76}\n")

        if has_insert_and_cover:
            print(f"⚡ SPECIAL INSERT & 3-DAY DEALS (Page 1 - {len(insert_deals)} items)")
            print(f"{'-'*76}")
            for ev in insert_deals:
                print_deal_card(ev, verbose=verbose)
            print()

            print(f"⭐ WEEKLY AD COVER DEALS (Page {cover_pnum} - {len(cover_deals)} items)")
            print(f"{'-'*76}")
            for ev in cover_deals:
                print_deal_card(ev, verbose=verbose)
            print()
        else:
            print(f"⭐ FRONT PAGE DEALS (Cover - {len(front_page_deals)} items)")
            print(f"{'-'*76}")
            if front_page_deals:
                for ev in front_page_deals:
                    print_deal_card(ev, verbose=verbose)
            else:
                print("  No priced front page deals found.")
            print()

        if inside_hikes:
            print(f"⚠️  PRICE HIKE ALERTS (Inside Pages - {len(inside_hikes)} items)")
            print(f"{'-'*76}")
            for ev in inside_hikes:
                print_deal_card(ev, verbose=verbose)
            print()

        if inside_atls:
            print(f"🌟 ALL-TIME LOWS & CATEGORY BESTS ON INSIDE PAGES ({len(inside_atls)} items)")
            print(f"{'-'*76}")
            for ev in inside_atls:
                print_deal_card(ev, verbose=verbose)
            print()
    else:
        groups = group_evaluations(evaluations)
        basket_coupons = [g for g in groups if _is_basket_coupon(g.representative)]
        front_page_groups = [g for g in groups if g.is_front_page and not _is_basket_coupon(g.representative)]
        inside_hikes = [g for g in groups if not g.is_front_page and g.badge == "PRICE_HIKE" and not _is_basket_coupon(g.representative)]
        inside_atls = [
            g for g in groups
            if not g.is_front_page
            and not _is_basket_coupon(g.representative)
            and (g.badge in ("ALL_TIME_LOW", "NEW_ALL_TIME_LOW", "MATCHES_ATL") or getattr(g.representative, "is_category_best", False))
        ]
        fp_item_count = sum(len(g.items) for g in front_page_groups)

        coupon_lines = []
        for bg in basket_coupons:
            rep = bg.representative
            detail = getattr(rep, "promo_detail", "") or getattr(rep, "summary_reason", "")
            page_info = f"p.{bg.page_number}*" if bg.is_front_page else f"p.{bg.page_number}"
            m_s = re.search(r"(?:SAVE\s+\$(\d+)|(\d+)\s*OFF).*?(?:ON|WHEN\s+YOU\s+SPEND|OF|\$)\s*\$?(\d+)", detail, re.IGNORECASE)
            if m_s:
                save_val = m_s.group(1) or m_s.group(2)
                spend_val = m_s.group(3)
                coupon_desc = f"${save_val} OFF ${spend_val}+ with for U Digital Coupon"
            else:
                coupon_desc = detail or "$20 OFF $100+ with for U Digital Coupon"
            coupon_lines.append(f" 🎟️  STORE COUPON: {coupon_desc} ({page_info})")

        has_insert_and_cover = any(g.page_number == 1 for g in front_page_groups) and any(g.page_number > 1 for g in front_page_groups)
        insert_groups = [g for g in front_page_groups if g.page_number == 1] if has_insert_and_cover else []
        cover_groups = [g for g in front_page_groups if g.page_number > 1] if has_insert_and_cover else front_page_groups
        cover_pnum = cover_groups[0].page_number if cover_groups else 3

        print(f"\n{'='*76}")
        print(f" 🛒 WEEKLY DEALS DIGEST (Flyer ID: {flyer_id})")
        if has_insert_and_cover:
            insert_item_count = sum(len(g.items) for g in insert_groups)
            cover_item_count = sum(len(g.items) for g in cover_groups)
            print(f" Showing: Insert Specials ({len(insert_groups)}) + Weekly Cover ({len(cover_groups)}) + Inside Hikes ({len(inside_hikes)}) & ATLs ({len(inside_atls)})")
        else:
            print(f" Showing: Front Page Promotions ({len(front_page_groups)}) + Inside Price Hikes ({len(inside_hikes)}) & ATLs/Category Bests ({len(inside_atls)})")
        for cl in coupon_lines:
            print(cl)
        print(f"{'='*76}\n")

        if has_insert_and_cover:
            print(f"⚡ SPECIAL INSERT & 3-DAY PROMOTIONS (Page 1 - {len(insert_groups)} ads, {insert_item_count} items)")
            print(f"{'-'*76}")
            for g in insert_groups:
                print_grouped_deal_card(g, verbose=verbose, show_skus=show_skus)
            print()

            print(f"⭐ WEEKLY AD COVER PROMOTIONS (Page {cover_pnum} - {len(cover_groups)} ads, {cover_item_count} items)")
            print(f"{'-'*76}")
            for g in cover_groups:
                print_grouped_deal_card(g, verbose=verbose, show_skus=show_skus)
            print()
        else:
            print(f"⭐ FRONT PAGE PROMOTIONS (Cover - {len(front_page_groups)} ads, {fp_item_count} items)")
            print(f"{'-'*76}")
            if front_page_groups:
                for g in front_page_groups:
                    print_grouped_deal_card(g, verbose=verbose, show_skus=show_skus)
            else:
                print("  No priced front page promotions found.")
            print()

        if inside_hikes:
            print(f"⚠️  PRICE HIKE ALERTS (Inside Pages - {len(inside_hikes)} ads)")
            print(f"{'-'*76}")
            for g in inside_hikes:
                print_grouped_deal_card(g, verbose=verbose, show_skus=show_skus)
            print()

        if inside_atls:
            print(f"🌟 ALL-TIME LOWS & CATEGORY BESTS ON INSIDE PAGES ({len(inside_atls)} ads)")
            print(f"{'-'*76}")
            for g in inside_atls:
                print_grouped_deal_card(g, verbose=verbose, show_skus=show_skus)
            print()

    print(f"{'-'*76}")
    print(f"💡 Total circular items: {total_circular_items} (omitted unpriced tiles & standard inside deals)")
    print(f"   • Search price history: cli history \"<item>\" (e.g. cli history \"beef\")")
    print(f"   • Search current ad:    cli deals -q <item>")
    print(f"   • View all pages:       cli deals --all")
    print(f"   • Expand varieties:     cli deals --skus")
    print(f"   • Flat unmerged items:  cli deals --flat")
    print(f"   • Multi-line details:   cli deals --verbose")
    print(f"   • Show unpriced tiles:  cli deals --include-see-ad")
    print(f"   • Include beer & wine:  cli deals --include-alcohol\n")

