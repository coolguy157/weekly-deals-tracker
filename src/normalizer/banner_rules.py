"""
banner_rules.py
Declarative rules for non-SKU circular banners (department headers, basket coupons,
and special cafe pairings) extracted from normalizer.py.
"""

from dataclasses import dataclass
import re
from typing import Callable, List, Optional, Pattern, Tuple

from contracts.promo_types import PromoType
from ..fetcher import FlyerItem
from ..promo_patterns import SPEND_SAVE_PATTERN
from .models import NormalizedDeal
from .vocabulary import BASKET_COUPON_EXCLUDED_FOOD_TERMS, CTA_BANNER_PREFIXES, DEPARTMENT_BANNERS


@dataclass(frozen=True)
class DropBannerRule:
    """Declarative rule that suppresses non-SKU banners (headers, unpriced CTAs)."""

    name: str
    matches: Callable[[FlyerItem, str], bool]


@dataclass(frozen=True)
class CouponBannerRule:
    """Declarative rule for store/digital basket-coupon banners."""

    trigger_terms: Tuple[str, ...]
    qualifier_terms: Tuple[str, ...]
    excluded_terms: Tuple[str, ...]
    fallback_pattern: Pattern[str]
    amount_pattern: Pattern[str]
    title_template: str
    detail_template: str


@dataclass(frozen=True)
class SpecialBundleRule:
    """Declarative rule for special non-SKU promotional pairings (e.g., cafe drink + food)."""

    pattern: Pattern[str]
    canonical_name: str
    brand: str
    promo_type: str
    promo_detail: str
    qualifying_qty: int
    category: str


_DROP_BANNER_RULES: Tuple[DropBannerRule, ...] = (
    DropBannerRule(
        name="department_header",
        matches=lambda _item, lower_raw: lower_raw in DEPARTMENT_BANNERS
        or any(lower_raw.startswith(b) for b in DEPARTMENT_BANNERS if len(b) > 8),
    ),
    DropBannerRule(
        name="unpriced_cta",
        matches=lambda item, lower_raw: item.price is None
        and any(lower_raw.startswith(p) for p in CTA_BANNER_PREFIXES),
    ),
)

_COUPON_BANNER_RULES: Tuple[CouponBannerRule, ...] = (
    CouponBannerRule(
        trigger_terms=("digital coupon", "store coupon", "coupon for u"),
        qualifier_terms=("exclusive", "coupon", "spend", "off"),
        excluded_terms=tuple(BASKET_COUPON_EXCLUDED_FOOD_TERMS),
        fallback_pattern=re.compile(r"^\$?\d+\s*off\s+(?:or|on|\$?\d+)\b"),
        amount_pattern=SPEND_SAVE_PATTERN,
        title_template="Exclusive Digital Coupon - ${save_int} off ${spend_int}",
        detail_template="SAVE ${save_amt:.2f} ON ${spend_amt:.2f}+ WITH DIGITAL COUPON",
    ),
)

_SPECIAL_BUNDLE_RULES: Tuple[SpecialBundleRule, ...] = (
    SpecialBundleRule(
        pattern=re.compile(r"\b(?:grande\s+handcrafted\s+drink|handcrafted\s+drink)\b", re.IGNORECASE),
        canonical_name="Starbucks Grande Drink & Breakfast or Lunch Food Pairing",
        brand="Starbucks",
        promo_type=PromoType.BUNDLE.value,
        promo_detail="PAIR DRINK WITH FOOD ITEM",
        qualifying_qty=2,
        category="Prepared Food",
    ),
)


def _build_banner_deal(
    item: FlyerItem,
    raw_name: str,
    *,
    canonical_name: str,
    brand: Optional[str],
    advertised_price: Optional[float],
    promo_type: str,
    promo_detail: str,
    qualifying_qty: int,
    base_price: Optional[float] = None,
    coupon_discount: Optional[float] = None,
    category: Optional[str] = None,
) -> NormalizedDeal:
    return NormalizedDeal(
        raw_deal_id=item.id,
        flyer_id=item.flyer_id,
        page_number=item.page_number,
        is_front_page=item.is_front_page,
        canonical_name=canonical_name,
        brand=brand,
        advertised_price=advertised_price,
        unit_size=None,
        unit_type=None,
        unit_price=None,
        raw_title=raw_name,
        image_url=item.cutout_image_url or item.clean_image_url,
        promo_type=promo_type,
        promo_detail=promo_detail,
        qualifying_qty=qualifying_qty,
        base_price=base_price,
        coupon_discount=coupon_discount,
        ad_title=item.name,
        category=category,
    )


def _match_coupon_banner_rule(
    rule: CouponBannerRule,
    item: FlyerItem,
    raw_name: str,
    lower_raw: str,
    trigger_override: Optional[Tuple[str, ...]] = None,
) -> Optional[List[NormalizedDeal]]:
    triggers = trigger_override if trigger_override else rule.trigger_terms
    has_trigger = any(t in lower_raw for t in triggers)
    has_qualifier = any(q in lower_raw for q in rule.qualifier_terms)
    has_exclusion = any(w in lower_raw for w in rule.excluded_terms)
    short_desc = (item.pre_price_text or "") + " " + (item.description or "")
    is_coupon = (has_trigger and has_qualifier and not has_exclusion) or bool(
        rule.fallback_pattern.search(short_desc)
    )
    if not is_coupon:
        return None

    combined_desc = f"{raw_name} {short_desc}"
    m_ss = rule.amount_pattern.search(combined_desc)
    if not m_ss:
        return []
    save_amt = float(m_ss.group(1) or m_ss.group(3))
    spend_amt = float(m_ss.group(2) or m_ss.group(4))
    return [
        _build_banner_deal(
            item,
            raw_name,
            canonical_name=rule.title_template.format(save_int=int(save_amt), spend_int=int(spend_amt)),
            brand=None,
            advertised_price=None,
            promo_type=PromoType.BASKET_COUPON.value,
            promo_detail=rule.detail_template.format(save_amt=save_amt, spend_amt=spend_amt),
            qualifying_qty=1,
            base_price=spend_amt,
            coupon_discount=save_amt,
            category=None,
        )
    ]


def try_special_banner_deal(
    item: FlyerItem,
    raw_name: str,
    lower_raw: str,
    profile: Optional[object] = None,
) -> Optional[List[NormalizedDeal]]:
    """Evaluate ordered declarative banner rules (drop, basket coupon, special bundle)."""
    for drop_rule in _DROP_BANNER_RULES:
        if drop_rule.matches(item, lower_raw):
            return []

    raw_triggers = getattr(profile, "basket_coupon_triggers", None) if profile is not None else None
    trigger_override = tuple(str(t).lower() for t in raw_triggers) if raw_triggers else None
    for coupon_rule in _COUPON_BANNER_RULES:
        matched = _match_coupon_banner_rule(
            coupon_rule,
            item,
            raw_name,
            lower_raw,
            trigger_override=trigger_override,
        )
        if matched is not None:
            return matched

    for bundle_rule in _SPECIAL_BUNDLE_RULES:
        if bundle_rule.pattern.search(lower_raw):
            return [
                _build_banner_deal(
                    item,
                    raw_name,
                    canonical_name=bundle_rule.canonical_name,
                    brand=bundle_rule.brand,
                    advertised_price=item.price,
                    promo_type=bundle_rule.promo_type,
                    promo_detail=bundle_rule.promo_detail,
                    qualifying_qty=bundle_rule.qualifying_qty,
                    category=bundle_rule.category,
                )
            ]
    return None
