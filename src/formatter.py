"""
Terminal formatting, ANSI color rendering, and deal card/digest presentation.
"""

import re
import shutil
import unicodedata
from typing import List, Optional, Any

from contracts.badges import BadgeKey
from contracts.promo_types import COUPON_PROMO_TYPES, PromoType
from .badges import ATL_BADGE_KEYS, BADGE_COLORS, BADGE_LABELS
from .grouping import group_evaluations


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


_SIMPLE_PROMO_TAG_ICONS = {
    PromoType.MUST_BUY.value: "📦",
    PromoType.DIGITAL_COUPON.value: "🎟️",
    PromoType.SPEND_SAVE.value: "🏷️",
    PromoType.PERCENT_OFF.value: "🏷️",
}


def _extract_flash_tag(promo_detail: Optional[str]):
    """Split a DAY SALE segment out of promo_detail into (flash_tag, remaining_detail)."""
    if not promo_detail or "DAY SALE" not in promo_detail:
        return None, promo_detail
    parts = [p.strip() for p in promo_detail.split("•")]
    flash_part = next((p for p in parts if "DAY SALE" in p), None)
    other_part = " • ".join(p for p in parts if "DAY SALE" not in p)
    flash_tag = f"⚡ {flash_part}" if flash_part else None
    return flash_tag, (other_part or None)


def _format_promo_tag(promo_type: str, promo_detail: Optional[str], base_price: Any, has_flash: bool) -> Optional[str]:
    """Return a formatted promo badge tag for the given promo type and detail."""
    if not promo_detail:
        return None
    if promo_type == PromoType.BOGO.value:
        base_str = f" (Base ${base_price:.2f})" if base_price else ""
        return f"🎁 {promo_detail}{base_str}"
    if promo_type in (PromoType.POINTS_REDEMPTION.value, PromoType.POINTS_BONUS.value):
        m_mult = re.search(
            r"EARN\s+(\d+)X\s+(.*?)\s+\(~?(\d+(?:\.\d+)?)%\s*back(?:\s+in\s+.*?)?\)",
            promo_detail,
            re.IGNORECASE,
        )
        if m_mult:
            return f"🪙 {m_mult.group(1)}X {m_mult.group(2).strip().title()} (~{m_mult.group(3)}% back)"
        return f"🪙 {promo_detail}"
    if promo_type == PromoType.FLASH_SALE.value:
        return None if has_flash else f"⚡ {promo_detail}"
    icon = _SIMPLE_PROMO_TAG_ICONS.get(promo_type)
    return f"{icon} {promo_detail}" if icon else None


def _format_category_tag(ev: Any) -> Optional[str]:
    """Return a category-best or category-average comparison tag."""
    if getattr(ev, "is_category_best", False):
        return "🏆 Cat Best"
    cat_avg = getattr(ev, "category_avg_unit_price", None)
    unit_price = getattr(ev, "unit_price", None)
    if not cat_avg or not unit_price:
        return None
    if unit_price <= cat_avg * 0.85:
        return f"🔥 -{round(((cat_avg - unit_price) / cat_avg) * 100)}% cat avg"
    if unit_price > cat_avg * 1.15:
        return f"⚠️ +{round(((unit_price - cat_avg) / cat_avg) * 100)}% cat avg"
    return None


def _format_history_tag(ev: Any) -> Optional[str]:
    """Return a historical price comparison tag derived from badge and past observations."""
    badge = getattr(ev, "badge", "")
    historical_min = getattr(ev, "historical_min", None)
    current_price = getattr(ev, "current_price", None)
    if current_price is None:
        current_price = getattr(ev, "price", None)
    summary_reason = getattr(ev, "summary_reason", "")

    if badge in ATL_BADGE_KEYS:
        past_obs = getattr(ev, "past_observations_count", 0) or 0
        if past_obs <= 0:
            return None
        pct = round(((historical_min - current_price) / historical_min) * 100) if (historical_min and current_price) else 0
        if historical_min and current_price and current_price < (historical_min - 0.005) and pct >= 1:
            return f"🌟 -{pct}% ATL"
        if (
            "Matches" in summary_reason
            or badge == BadgeKey.MATCHES_ATL.value
            or (historical_min and abs((current_price or 0) - historical_min) <= 0.005)
            or pct == 0
        ):
            return "🌟 Matches ATL"
        return "🌟 ATL"
    if badge == BadgeKey.PRICE_HIKE.value:
        diff_pct = getattr(ev, "diff_pct_vs_avg", None)
        return f"⚠️ +{round(diff_pct)}% vs avg" if diff_pct else "⚠️ Price Hike"
    if badge == BadgeKey.BEAT_AVERAGE.value:
        diff_pct = getattr(ev, "diff_pct_vs_avg", None)
        return f"🔥 {round(diff_pct)}% vs avg" if diff_pct else None
    if badge == BadgeKey.CYCLE_REFRESH.value and "multi-week" in summary_reason.lower():
        return "🔄 Multi-week"
    return None


def get_compact_tags(ev: Any) -> List[str]:
    """Return ordered list of compact signal tags for single-line display."""
    tags: List[str] = []
    promo_type = getattr(ev, "promo_type", "standard")
    promo_detail = clean_repeated_promo(getattr(ev, "promo_detail", None))
    # Suppress zero-value freebie artifacts like 'BUY 1 GET 0 FREE'
    if promo_detail and "get 0 free" in promo_detail.lower():
        promo_detail = None

    flash_tag, promo_detail = _extract_flash_tag(promo_detail)
    if flash_tag:
        tags.append(flash_tag)

    promo_tag = _format_promo_tag(promo_type, promo_detail, getattr(ev, "base_price", None), bool(flash_tag))
    if promo_tag:
        tags.append(promo_tag)

    cat_tag = _format_category_tag(ev)
    if cat_tag:
        tags.append(cat_tag)

    hist_tag = _format_history_tag(ev)
    if hist_tag:
        tags.append(hist_tag)

    return tags


def format_compact_note(ev: Any) -> str:
    """Format a concise, high-signal annotation tag for clean single-line display."""
    tags = get_compact_tags(ev)
    if not tags:
        return ""

    color = "\033[91m" if getattr(ev, "badge", "") == BadgeKey.PRICE_HIKE.value else "\033[92m"
    reset = "\033[0m"
    return f"  {color}↳ " + " • ".join(tags) + reset


def print_deal_card(ev: Any, verbose: bool = False) -> None:
    """Print a single deal observation with formatted badge and inline metadata."""
    badge_str = format_badge_fixed(ev.badge, width=18)
    is_free = (ev.badge == BadgeKey.POINTS_FREEBIE.value or getattr(ev, "promo_type", "") == PromoType.POINTS_REDEMPTION.value)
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
            color = "\033[91m" if ev.badge == BadgeKey.PRICE_HIKE.value else "\033[92m"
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
    is_free = (g.badge == BadgeKey.POINTS_FREEBIE.value or getattr(rep, "promo_type", "") == PromoType.POINTS_REDEMPTION.value)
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
            color = "\033[91m" if g.badge == BadgeKey.PRICE_HIKE.value else "\033[92m"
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


def _is_basket_coupon(it: Any) -> bool:
    """Return True if an evaluation or group representative represents a store/basket coupon."""
    from .normalizer.cleaner import is_generic_placeholder

    promo_type = getattr(it, "promo_type", "") or ""
    badge = getattr(it, "badge", "") or ""
    raw_t = (getattr(it, "raw_title", "") or "").lower()
    cname = (getattr(it, "canonical_name", "") or getattr(it, "title", "") or "").strip().lower()
    promo_d = (getattr(it, "promo_detail", "") or "").lower()
    return (
        promo_type in COUPON_PROMO_TYPES
        or badge in (BadgeKey.STORE_COUPON.value, BadgeKey.BASKET_COUPON.value)
        or ("20 off" in raw_t and "100" in raw_t)
        or "exclusive digital coupon" in raw_t
        or "exclusive digital coupon" in cname
        or (is_generic_placeholder(cname) and bool(getattr(it, "coupon_discount", None)))
        or "off $100" in promo_d
        or "on $100" in promo_d
    )


def _format_coupon_header_lines(coupon_entries: List[Any], is_flat: bool) -> List[str]:
    """Format store/basket coupon banner lines for the digest header."""
    lines = []
    for entry in coupon_entries:
        rep = entry if is_flat else entry.representative
        detail = getattr(rep, "promo_detail", "") or getattr(rep, "summary_reason", "")
        page_info = f"p.{entry.page_number}*" if entry.is_front_page else f"p.{entry.page_number}"
        m_s = re.search(
            r"(?:SAVE\s+\$(\d+)|(\d+)\s*OFF).*?(?:ON|WHEN\s+YOU\s+SPEND|OF|\$)\s*\$?(\d+)",
            detail,
            re.IGNORECASE,
        )
        if m_s:
            save_val = m_s.group(1) or m_s.group(2)
            spend_val = m_s.group(3)
            spacer = " " if is_flat else ""
            coupon_desc = f"${save_val} OFF ${spacer}{spend_val}+ with for U Digital Coupon"
        else:
            coupon_desc = detail or "$20 OFF $100+ with for U Digital Coupon"
        lines.append(f" 🎟️  STORE COUPON: {coupon_desc} ({page_info})")
    return lines


def _print_digest_section(header: str, entries: List[Any], render_card, empty_msg: Optional[str] = None) -> None:
    """Print a labeled digest section containing flat items or grouped promotions."""
    print(header)
    print(f"{'-'*76}")
    if entries:
        for entry in entries:
            render_card(entry)
    elif empty_msg:
        print(f"  {empty_msg}")
    print()


def _partition_digest_entries(entries: List[Any], is_flat: bool):
    """Split entries into (coupons, front_page, inside_hikes, inside_atls)."""
    rep_of = (lambda x: x) if is_flat else (lambda x: x.representative)
    coupons = [x for x in entries if _is_basket_coupon(rep_of(x))]
    front = [x for x in entries if x.is_front_page and not _is_basket_coupon(rep_of(x))]
    hikes = [x for x in entries if not x.is_front_page and x.badge == BadgeKey.PRICE_HIKE.value and not _is_basket_coupon(rep_of(x))]
    atls = [
        x for x in entries
        if not x.is_front_page
        and not _is_basket_coupon(rep_of(x))
        and (x.badge in ATL_BADGE_KEYS or getattr(rep_of(x), "is_category_best", False))
    ]
    return coupons, front, hikes, atls


def render_smart_digest(
    evaluations: List[Any],
    total_circular_items: int,
    flyer_id: int,
    verbose: bool = False,
    show_skus: bool = False,
    flat: bool = False,
) -> None:
    """Render default 3-tier digest: Front Page + Inside Price Hikes & All-Time Lows / Category Bests."""
    entries = evaluations if flat else group_evaluations(evaluations)
    coupons, front_entries, inside_hikes, inside_atls = _partition_digest_entries(entries, is_flat=flat)
    coupon_lines = _format_coupon_header_lines(coupons, is_flat=flat)

    has_insert_and_cover = any(x.page_number == 1 for x in front_entries) and any(x.page_number > 1 for x in front_entries)
    insert_entries = [x for x in front_entries if x.page_number == 1] if has_insert_and_cover else []
    cover_entries = [x for x in front_entries if x.page_number > 1] if has_insert_and_cover else front_entries
    cover_pnum = cover_entries[0].page_number if cover_entries else 3

    noun = "items" if flat else "ads"
    fp_label = "Deals" if flat else "Promotions"
    render_card = (
        (lambda ev: print_deal_card(ev, verbose=verbose))
        if flat
        else (lambda g: print_grouped_deal_card(g, verbose=verbose, show_skus=show_skus))
    )

    print(f"\n{'='*76}")
    print(f" 🛒 WEEKLY DEALS DIGEST (Flyer ID: {flyer_id})")
    if has_insert_and_cover:
        print(f" Showing: Insert Specials ({len(insert_entries)}) + Weekly Cover ({len(cover_entries)}) + Inside Hikes ({len(inside_hikes)}) & ATLs ({len(inside_atls)})")
    else:
        print(f" Showing: Front Page {fp_label} ({len(front_entries)}) + Inside Price Hikes ({len(inside_hikes)}) & ATLs/Category Bests ({len(inside_atls)})")
    for cl in coupon_lines:
        print(cl)
    print(f"{'='*76}\n")

    if has_insert_and_cover:
        insert_suffix = f"{len(insert_entries)} items" if flat else f"{len(insert_entries)} ads, {sum(len(g.items) for g in insert_entries)} items"
        cover_suffix = f"{len(cover_entries)} items" if flat else f"{len(cover_entries)} ads, {sum(len(g.items) for g in cover_entries)} items"
        _print_digest_section(f"⚡ SPECIAL INSERT & 3-DAY {'DEALS' if flat else 'PROMOTIONS'} (Page 1 - {insert_suffix})", insert_entries, render_card)
        _print_digest_section(f"⭐ WEEKLY AD COVER {'DEALS' if flat else 'PROMOTIONS'} (Page {cover_pnum} - {cover_suffix})", cover_entries, render_card)
    else:
        fp_suffix = f"{len(front_entries)} items" if flat else f"{len(front_entries)} ads, {sum(len(g.items) for g in front_entries)} items"
        empty_msg = "No priced front page deals found." if flat else "No priced front page promotions found."
        _print_digest_section(f"⭐ FRONT PAGE {'DEALS' if flat else 'PROMOTIONS'} (Cover - {fp_suffix})", front_entries, render_card, empty_msg=empty_msg)

    if inside_hikes:
        _print_digest_section(f"⚠️  PRICE HIKE ALERTS (Inside Pages - {len(inside_hikes)} {noun})", inside_hikes, render_card)
    if inside_atls:
        _print_digest_section(f"🌟 ALL-TIME LOWS & CATEGORY BESTS ON INSIDE PAGES ({len(inside_atls)} {noun})", inside_atls, render_card)

    print(f"{'-'*76}")
    print(f"💡 Total circular items: {total_circular_items} (omitted unpriced tiles & standard inside deals)")
    print("   • Search price history: cli history \"<item>\" (e.g. cli history \"beef\")")
    print("   • Search current ad:    cli deals -q <item>")
    print("   • View all pages:       cli deals --all")
    print("   • Expand varieties:     cli deals --skus")
    print("   • Flat unmerged items:  cli deals --flat")
    print("   • Multi-line details:   cli deals --verbose")
    print("   • Show unpriced tiles:  cli deals --include-see-ad")
    print("   • Include beer & wine:  cli deals --include-alcohol\n")

