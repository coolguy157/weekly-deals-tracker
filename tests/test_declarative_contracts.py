"""Regression tests for declarative contracts, alcohol brand sets, pack-size rules, and grouping guards."""

from contracts.promo_types import NON_SPLITTABLE_PROMO_PHRASES, NON_STANDALONE_PROMO_TYPES, PromoType
from deals_tracker.src.fetcher import FlyerItem
from deals_tracker.src.grouping import should_split_ad_group
from deals_tracker.src.normalizer import ProductNormalizer
from deals_tracker.src.normalizer.categories import infer_category, is_alcohol_deal
from deals_tracker.src.normalizer.rules import _apply_default_pack_sizes


def test_alcohol_brand_sets_and_exclusions():
    assert infer_category("Cupcake Wine Chardonnay 750 ml") == "Wine"
    assert infer_category("Cupcake Vineyards Pinot Noir") == "Wine"
    assert infer_category("Ménage à Trois Red Blend") == "Wine"
    assert infer_category("Menage A Trois Moscato") == "Wine"
    assert infer_category("Lamarca Prosecco 750 ml") == "Wine"
    assert infer_category("Bud Light 12 pk") == "Beer"
    assert infer_category("Topo Chico Hard Seltzer") == "Beer"

    assert infer_category("Bud Black Box Wines 3 ltr") == "Wine"
    assert infer_category("Coors Black Box Wines 3 ltr") == "Wine"

    assert is_alcohol_deal({"canonical_name": "Cupcake Vineyards Merlot", "brand": "Cupcake Vineyards"}) is True
    assert is_alcohol_deal({"canonical_name": "Cupcake Wine Chardonnay 750 ml", "brand": "Cupcake Wine"}) is True
    assert is_alcohol_deal({"canonical_name": "Lamarca Prosecco 750 ml", "brand": "Lamarca"}) is True
    assert is_alcohol_deal({"canonical_name": "Vanilla Cupcake 6 ct", "brand": "Bakery"}) is False
    assert is_alcohol_deal({"canonical_name": "Canada Dry Ginger Ale 12 pk", "brand": "Canada Dry"}) is False


def test_grouping_uses_canonical_non_standalone_and_phrases():
    assert PromoType.BOGO.value in NON_STANDALONE_PROMO_TYPES
    assert PromoType.MUST_BUY.value in NON_STANDALONE_PROMO_TYPES
    assert PromoType.MEAL_DEAL.value in NON_STANDALONE_PROMO_TYPES
    assert "mix & match" in NON_SPLITTABLE_PROMO_PHRASES

    bogo_pair = [
        {"canonical_name": "Brand A Soup", "brand": "Brand A", "category": "Soup", "promo_type": PromoType.BOGO.value},
        {"canonical_name": "Brand B Pasta", "brand": "Brand B", "category": "Pasta", "promo_type": PromoType.BOGO.value},
    ]
    assert should_split_ad_group(bogo_pair) is False

    phrase_pair = [
        {"canonical_name": "Brand A Soup", "brand": "Brand A", "category": "Soup", "promo_type": PromoType.STANDARD.value, "promo_detail": "Mix & Match 4 for $5"},
        {"canonical_name": "Brand B Pasta", "brand": "Brand B", "category": "Pasta", "promo_type": PromoType.STANDARD.value, "promo_detail": "Mix & Match 4 for $5"},
    ]
    assert should_split_ad_group(phrase_pair) is False


def test_default_pack_size_rules_data_driven():
    # Lucerne cheese normalizes 7 oz / 8 oz -> 6-8 oz with size=7.0
    name, brand, size, unit, unit_price = _apply_default_pack_sizes(
        "Shredded Cheese 8 oz", "Lucerne", 8.0, "oz", 0.25, 2.00
    )
    assert name == "Lucerne Shredded Cheese 6-8 oz"
    assert brand == "Lucerne"
    assert size == 7.0
    assert unit == "oz"
    assert unit_price == round(2.00 / 7.0, 4)

    # Single-serve Yoplait yogurt normalizes -> 4-6 oz with size=5.0
    name, brand, size, unit, unit_price = _apply_default_pack_sizes(
        "Yoplait Yogurt 6 oz", "Yoplait", 6.0, "oz", 0.16, 0.99
    )
    assert name == "Yoplait Yogurt 4-6 oz"
    assert brand == "Yoplait"
    assert size == 5.0
    assert unit == "oz"
    assert unit_price == round(0.99 / 5.0, 4)

    # Multi-pack / tub yogurt excluded
    name, brand, size, unit, unit_price = _apply_default_pack_sizes(
        "Yoplait Yogurt 32 oz", "Yoplait", 32.0, "oz", 0.10, 3.20
    )
    assert name == "Yoplait Yogurt 32 oz"
    assert size == 32.0


def test_normalizer_special_bundle_rule_starbucks():
    norm = ProductNormalizer()
    item = FlyerItem(
        id=1,
        flyer_id=100,
        name="Grande Handcrafted Drink",
        description="Pair with select breakfast or lunch item",
        price=6.00,
        original_price=None,
        brand=None,
        page_number=1,
        is_front_page=True,
        pre_price_text="",
        post_price_text="",
        cutout_image_url="",
        clean_image_url="",
    )
    deals = norm.disaggregate_and_normalize(item)
    assert len(deals) == 1
    assert deals[0].canonical_name == "Starbucks Grande Drink & Breakfast or Lunch Food Pairing"
    assert deals[0].brand == "Starbucks"
    assert deals[0].qualifying_qty == 2


def test_alcohol_brands_single_source_in_vocabulary():
    from pathlib import Path

    from deals_tracker.src.normalizer import categories as cat_mod
    from deals_tracker.src.normalizer import vocabulary as vocab_mod

    assert cat_mod.WINE_BRANDS is vocab_mod.WINE_BRANDS
    assert cat_mod.BEER_SELTZER_BRANDS is vocab_mod.BEER_SELTZER_BRANDS
    cat_src = Path(cat_mod.__file__).read_text(encoding="utf-8")
    assert "WINE_BRANDS = {" not in cat_src
    assert "BEER_SELTZER_BRANDS = {" not in cat_src


def test_generated_web_contracts_up_to_date():
    from deals_tracker.scripts.generate_web_contracts import OUTPUT_PATH, render_web_contracts_ts

    assert OUTPUT_PATH.exists(), (
        "Run `python -m deals_tracker.scripts.generate_web_contracts` to generate web/src/generated/contracts.ts"
    )
    expected = render_web_contracts_ts().replace("\r\n", "\n")
    actual = OUTPUT_PATH.read_text(encoding="utf-8").replace("\r\n", "\n")
    assert actual == expected, (
        "deals_tracker/web/src/generated/contracts.ts is out of sync with Python registries; "
        "re-run `python -m deals_tracker.scripts.generate_web_contracts`"
    )
    assert "GENERATED_HISTORY_SUMMARY_POLICY" in actual
    assert "GENERATED_RATING_SPECS" in actual


def test_export_service_json_schema_contract(tmp_path):
    import argparse
    import json

    from deals_tracker.src.badges import SCORING_CONFIG, build_badge_registry_payload
    from deals_tracker.src.database import DealsDatabase
    from deals_tracker.src.export_service import cmd_export
    from deals_tracker.src.fetcher import FlyerMetadata
    from deals_tracker.src.normalizer import NormalizedDeal

    db_path = tmp_path / "deals.db"
    out_path = tmp_path / "deals.json"
    db = DealsDatabase(str(db_path))
    flyer_meta = FlyerMetadata(
        id=123456,
        merchant="Giant Food Stores",
        merchant_id=2,
        name="Weekly Ad",
        postal_code="17837",
        valid_from="2026-12-20",
        valid_to="2026-12-27",
    )
    db.upsert_flyer_run(flyer_meta)
    db.record_deals([
        NormalizedDeal(
            raw_deal_id=999001,
            flyer_id=123456,
            page_number=1,
            is_front_page=True,
            canonical_name="Test Bacon 16 oz",
            brand="TestBrand",
            advertised_price=4.99,
            unit_size=16.0,
            unit_type="oz",
            unit_price=round(4.99 / 16.0, 4),
            raw_title="Test Bacon 16 oz",
            image_url="",
            promo_type=PromoType.STANDARD.value,
            category="Bacon",
        )
    ])

    args = argparse.Namespace(
        db=str(db_path),
        store="giant",
        merchant=None,
        flyer_id=123456,
        front_page_only=False,
        format="json",
        output=str(out_path),
    )
    cmd_export(args)
    payload = json.loads(out_path.read_text(encoding="utf-8"))
    assert payload["export_schema_version"] == 2
    assert payload["scoring_config"] == SCORING_CONFIG
    assert payload["badge_registry"] == build_badge_registry_payload()
    assert payload["total_deals"] == 1
    deal = payload["deals"][0]
    required_deal_keys = {
        "deal_id",
        "group_key",
        "group_title",
        "is_meal_deal",
        "is_meal_deal_anchor",
        "name",
        "department",
        "badge",
        "is_promo_offer",
        "is_points_offer",
        "is_price_above_avg",
    }
    assert required_deal_keys.issubset(deal.keys())


def test_cta_banner_rule_drops_unpriced_only():
    norm = ProductNormalizer()

    # True positive from data/deals.db audit: unpriced CTA banner dropped
    cta_item = FlyerItem(
        id=470372,
        flyer_id=100,
        name="ORDER YOUR Holiday MEALS",
        description="",
        price=None,
        original_price=None,
        brand=None,
        page_number=1,
        is_front_page=True,
        pre_price_text="",
        post_price_text="",
        cutout_image_url="",
        clean_image_url="",
    )
    assert norm.disaggregate_and_normalize(cta_item) == []

    # False positive guard from data/deals.db audit: priced floral SKU must stay
    floral_item = FlyerItem(
        id=121464,
        flyer_id=100,
        name="Celebrate with Blooms",
        description="",
        price=19.99,
        original_price=None,
        brand=None,
        page_number=1,
        is_front_page=False,
        pre_price_text="",
        post_price_text="",
        cutout_image_url="",
        clean_image_url="",
    )
    floral_deals = norm.disaggregate_and_normalize(floral_item)
    assert len(floral_deals) == 1
    assert floral_deals[0].advertised_price == 19.99

    # Guard: even a CTA-prefixed item with an explicit price must not be dropped
    priced_cta = FlyerItem(
        id=999002,
        flyer_id=100,
        name="Order Your Signature Turkey",
        description="",
        price=14.99,
        original_price=None,
        brand=None,
        page_number=1,
        is_front_page=False,
        pre_price_text="",
        post_price_text="",
        cutout_image_url="",
        clean_image_url="",
    )
    assert len(norm.disaggregate_and_normalize(priced_cta)) == 1
