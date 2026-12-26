"""Regression tests for multi-store catalog, metro scoping, dual-scope ATL, and fetcher registry."""

from deals_tracker.src.analyzer_history import compute_dual_scope_metrics
from deals_tracker.src.database import DealsDatabase
from deals_tracker.src.fetcher import FlyerItem
from deals_tracker.src.fetchers import FETCHER_REGISTRY, get_fetcher
from deals_tracker.src.normalizer.banner_rules import try_special_banner_deal
from deals_tracker.src.stores import (
    NormalizerProfile,
    get_all_store_configs,
    get_loyalty_config,
    get_store_config,
    resolve_metro_area,
)


def test_store_catalog_loads_typed_configs_including_kroger():
    giant = get_store_config("giant")
    tomthumb = get_store_config("tomthumb")
    kroger = get_store_config("kroger")

    assert giant is not None and giant.metro_area == "central_pa" and giant.fetcher_type == "giant_grid"
    assert tomthumb is not None and tomthumb.metro_area == "dfw_tx" and tomthumb.fetcher_type == "flipp"
    assert kroger is not None and kroger.metro_area == "dfw_tx" and kroger.zip == "75080"
    assert len(get_all_store_configs(enabled_only=True)) >= 3


def test_kroger_loyalty_config_resolves_fuel_points():
    cfg = get_loyalty_config(merchant="Kroger", text="earn 4x points on digital coupon")
    assert "Fuel" in cfg["program"]


def test_resolve_metro_area_separates_dfw_and_central_pa():
    assert resolve_metro_area(postal_code="17837") == "central_pa"
    assert resolve_metro_area(postal_code="75080") == "dfw_tx"
    assert resolve_metro_area(postal_code="75201") == "dfw_tx"


def test_dual_scope_metrics_distinguishes_store_atl_vs_area_atl():
    history = [
        # Same metro (dfw_tx), same store (Tom Thumb)
        {
            "flyer_id": 1,
            "advertised_price": 3.99,
            "valid_from": "2026-11-01",
            "merchant": "Tom Thumb",
            "postal_code": "75080",
            "metro_area": "dfw_tx",
            "unit_size": 16.0,
            "unit_type": "oz",
        },
        # Same metro (dfw_tx), cheaper competitor (Kroger)
        {
            "flyer_id": 2,
            "advertised_price": 2.49,
            "valid_from": "2026-11-10",
            "merchant": "Kroger",
            "postal_code": "75080",
            "metro_area": "dfw_tx",
            "unit_size": 16.0,
            "unit_type": "oz",
        },
        # Different metro (central_pa) — must be ignored!
        {
            "flyer_id": 3,
            "advertised_price": 0.99,
            "valid_from": "2026-11-05",
            "merchant": "Giant Food Stores",
            "postal_code": "17837",
            "metro_area": "central_pa",
            "unit_size": 16.0,
            "unit_type": "oz",
        },
    ]
    deal_record = {
        "merchant": "Tom Thumb",
        "postal_code": "75080",
        "metro_area": "dfw_tx",
        "unit_size": 16.0,
        "unit_type": "oz",
    }

    res = compute_dual_scope_metrics(
        current_price=2.99,
        deal_record=deal_record,
        history=history,
        target_flyer_id=99,
        current_valid_from="2026-12-20",
        merchant="tom thumb",
    )
    assert res["is_store_atl"] is True
    assert res["is_area_atl"] is False
    assert res["atl_scope"] == "store_only"
    assert res["area_historical_min"] == 2.49
    assert res["area_best_merchant"] == "Kroger"


def test_fetcher_registry_exposes_flipp_and_giant_grid():
    assert "flipp" in FETCHER_REGISTRY
    assert "giant_grid" in FETCHER_REGISTRY
    assert get_fetcher("flipp").source_type == "flipp_api"
    assert get_fetcher("giant_grid").source_type == "giant_grid_api"


def test_coupons_filter_by_merchant_isolation():
    db = DealsDatabase(":memory:")
    db.upsert_digital_coupon(
        {
            "coupon_key": "tt_1",
            "title": "$1 off Milk",
            "coupon_type": "STORE_COUPON",
            "discount_amount": 1.0,
            "merchant": "Tom Thumb",
            "store_slug": "tomthumb_richardson_75080",
        }
    )
    db.upsert_digital_coupon(
        {
            "coupon_key": "kr_1",
            "title": "$2 off Milk",
            "coupon_type": "STORE_COUPON",
            "discount_amount": 2.0,
            "merchant": "Kroger",
            "store_slug": "kroger_richardson_75080",
        }
    )
    tt_keys = [r["coupon_key"] for r in db.get_digital_coupons(merchant="Tom Thumb")]
    kr_keys = [r["coupon_key"] for r in db.get_digital_coupons(merchant="Kroger")]
    assert tt_keys == ["tt_1"]
    assert kr_keys == ["kr_1"]


def test_banner_rules_respect_custom_normalizer_profile():
    item = FlyerItem(
        id=101,
        flyer_id=1,
        name="Kroger Cash Bonus Coupon",
        price=None,
        original_price=None,
        pre_price_text="Save $5 on $25",
        post_price_text=None,
        description="Save $5 on $25",
        brand=None,
        page_number=1,
        is_front_page=True,
        cutout_image_url=None,
        clean_image_url=None,
    )
    custom_profile = NormalizerProfile(basket_coupon_triggers=("kroger cash bonus coupon",))
    res = try_special_banner_deal(item, item.name, item.name.lower(), profile=custom_profile)
    assert res is not None and len(res) == 1
    assert res[0].coupon_discount == 5.0
