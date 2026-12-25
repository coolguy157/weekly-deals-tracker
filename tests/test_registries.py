"""Regression tests for canonical registries and public DealsDatabase query methods."""

from deals_tracker.src.badges import (
    BADGE_COLORS,
    BADGE_LABELS,
    BADGE_PRIORITY_MAP,
    BADGE_SPECS,
    EXTENDED_BADGE_KEYS,
    POINTS_BADGE_KEYS,
    get_badge_priority,
)
from deals_tracker.src.database import DealsDatabase
from deals_tracker.src.formatter import format_badge_fixed
from deals_tracker.src.grouping import _deal_priority
from deals_tracker.src.normalizer.categories import infer_category
from deals_tracker.src.normalizer.units import PER_LB_PRICE_RE, recalc_unit_price
from deals_tracker.src.promo_extractor import PromoExtractor
from deals_tracker.src.stores import (
    DEFAULT_STORE,
    STORE_PRESETS,
    get_loyalty_config,
    is_albertsons_banner,
    is_giant_banner,
    resolve_store,
)


def test_badge_registry_consistency():
    assert set(BADGE_PRIORITY_MAP) == set(BADGE_SPECS)
    assert set(BADGE_LABELS) == set(BADGE_SPECS)
    assert set(BADGE_COLORS) == set(BADGE_SPECS)
    assert POINTS_BADGE_KEYS == {k for k, spec in BADGE_SPECS.items() if spec.is_points}
    assert EXTENDED_BADGE_KEYS == {k for k, spec in BADGE_SPECS.items() if spec.is_extended}
    assert get_badge_priority("points_freebie") < get_badge_priority("NEW_ALL_TIME_LOW")
    assert get_badge_priority("UNKNOWN_BADGE", default=99.0) == 99.0
    assert "[🔥 NEW ATL]" in format_badge_fixed("NEW_ALL_TIME_LOW")


def test_category_precedence_conflict_matrix():
    cases = [
        ("Egg Noodles 16 oz", "Pasta"),
        ("Egg Rolls", "Deli"),
        ("Pork Tenderloin", "Pork Chops"),
        ("Beef Tenderloin Steak", "Beef"),
        ("Turkey Hill Ice Cream", "Ice Cream"),
        ("Fresh Bananas", "Bananas"),
        ("Banana Bread", "Bread"),
        ("Peanut Butter", None),
        ("Salted Butter", "Butter"),
        ("Dr Pepper Soda", "Soda"),
    ]
    for title, expected in cases:
        assert infer_category(title) == expected, f"infer_category({title!r}) != {expected!r}"


def test_grouping_uses_canonical_badge_priority():
    class _Item:
        def __init__(self, badge, is_category_best=False):
            self.badge = badge
            self.is_category_best = is_category_best

    assert _deal_priority(_Item("POINTS_FREEBIE")) == get_badge_priority("POINTS_FREEBIE")
    assert _deal_priority(_Item("NEW_ALL_TIME_LOW")) < _deal_priority(_Item("STANDARD_DEAL", is_category_best=True))
    assert _deal_priority(_Item("STANDARD_DEAL", is_category_best=True)) < _deal_priority(_Item("POINTS_DEAL"))


def test_store_registry_and_loyalty_resolution():
    assert resolve_store(DEFAULT_STORE)["merchant"] == "Tom Thumb"
    assert resolve_store("giant-lewisburg")["store_id"] == "50000262"
    assert "giant" in STORE_PRESETS
    for banner in ("Tom Thumb", "Safeway", "Albertsons", "Vons", "Jewel-Osco", "Acme", "Shaws"):
        assert is_albertsons_banner(banner) is True
        assert is_giant_banner(banner) is False
    assert is_giant_banner("Giant Food Stores") is True
    assert get_loyalty_config(merchant="Vons")["program"] == "for U"
    assert PromoExtractor.get_loyalty_config(merchant="Giant Food Stores")["program"] == "Giant Choice"


def test_units_helpers():
    assert recalc_unit_price(4.99, 16.0) == round(4.99 / 16.0, 4)
    assert recalc_unit_price(4.99, 0.0) is None
    assert recalc_unit_price(None, 16.0) is None
    assert PER_LB_PRICE_RE.search("$3.99/lb")
    assert PER_LB_PRICE_RE.search("sold by the pound")


def test_public_db_methods_smoke():
    db = DealsDatabase(":memory:")
    assert db.get_flyer_info(999) is None
    assert db.get_latest_flyer_summary("Giant Food Stores") is None
    assert db.get_historical_shelf_price(1, "Milk") is None
    assert db.get_products_with_deals_for_lint() == []
    assert db.get_deals_for_audit() == []
    assert db.update_deal_promo_by_title(1, "Missing Item", 2, "must_buy", "When You Buy 2") == 0
