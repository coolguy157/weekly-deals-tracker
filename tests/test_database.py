"""
Unit tests for DealsDatabase.
"""

import unittest
from src.database import DealsDatabase
from src.fetcher import FlyerMetadata
from src.normalizer import NormalizedDeal


class TestDealsDatabase(unittest.TestCase):

    def setUp(self):
        # Use in-memory SQLite database for test isolation
        self.db = DealsDatabase(":memory:")

    def test_upsert_and_retrieve_flyer(self):
        flyer = FlyerMetadata(
            id=9001,
            merchant="Tom Thumb",
            merchant_id=2381,
            name="Weekly Ad",
            postal_code="00000",
            valid_from="2026-09-16T00:00:00",
            valid_to="2026-09-22T23:59:59",
        )
        self.db.upsert_flyer_run(flyer)

        latest_id = self.db.get_latest_flyer_id("Tom Thumb")
        self.assertEqual(latest_id, 9001)

    def test_record_deals_and_history(self):
        # Record flyer
        flyer = FlyerMetadata(
            id=9001,
            merchant="Tom Thumb",
            merchant_id=2381,
            name="Weekly Ad",
            postal_code="00000",
            valid_from="2026-09-16T00:00:00",
            valid_to="2026-09-22T23:59:59",
        )
        self.db.upsert_flyer_run(flyer)

        deal = NormalizedDeal(
            raw_deal_id=501,
            flyer_id=9001,
            page_number=1,
            is_front_page=True,
            canonical_name="Lucerne Large Eggs 12 ct",
            brand="Lucerne",
            advertised_price=0.97,
            unit_size=12.0,
            unit_type="ct",
            unit_price=0.0808,
            raw_title="Lucerne Large Eggs 12 ct",
            image_url="http://img.com/eggs.jpg",
        )

        inserted = self.db.record_deals([deal])
        self.assertEqual(inserted, 1)

        deals = self.db.get_deals_for_flyer(9001, front_page_only=True)
        self.assertEqual(len(deals), 1)
        self.assertEqual(deals[0]["canonical_name"], "Lucerne Large Eggs 12 ct")
        self.assertEqual(deals[0]["advertised_price"], 0.97)

        # Query history
        history = self.db.get_product_price_history(deals[0]["product_id"])
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["advertised_price"], 0.97)

    def test_search_products(self):
        flyer = FlyerMetadata(
            id=9001,
            merchant="Tom Thumb",
            merchant_id=2381,
            name="Weekly Ad",
            postal_code="00000",
            valid_from="2026-09-16T00:00:00",
            valid_to="2026-09-22T23:59:59",
        )
        self.db.upsert_flyer_run(flyer)

        self.db.record_deals(
            [
                NormalizedDeal(
                    raw_deal_id=1,
                    flyer_id=9001,
                    page_number=1,
                    is_front_page=True,
                    canonical_name="Sugardale Bacon 12 oz.",
                    brand="Sugardale",
                    advertised_price=2.99,
                    unit_size=12.0,
                    unit_type="oz",
                    unit_price=0.249,
                    raw_title="Sugardale Bacon",
                    image_url=None,
                )
            ]
        )

        results = self.db.search_products("Bacon")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["canonical_name"], "Sugardale Bacon 12 oz.")

        # Test merchant filtering
        results_tt = self.db.search_products("Bacon", merchant="Tom Thumb")
        self.assertEqual(len(results_tt), 1)

        results_giant = self.db.search_products("Bacon", merchant="Giant Food Stores")
        self.assertEqual(len(results_giant), 0)

    def test_renormalize_all_deals(self):
        flyer = FlyerMetadata(
            id=9002,
            merchant="Tom Thumb",
            merchant_id=2381,
            name="Weekly Ad",
            postal_code="00000",
            valid_from="2026-09-16T00:00:00",
            valid_to="2026-09-22T23:59:59",
        )
        self.db.upsert_flyer_run(flyer)

        # Seed a compound deal that wasn't disaggregated
        compound_deal = NormalizedDeal(
            raw_deal_id=888,
            flyer_id=9002,
            page_number=1,
            is_front_page=True,
            canonical_name="Hormel Fully Cooked Bacon 2.52 oz or Eckrich Sausage 13-14 oz",
            brand="Hormel",
            advertised_price=3.99,
            unit_size=None,
            unit_type=None,
            unit_price=None,
            raw_title="Hormel Fully Cooked Bacon 2.52 oz or Eckrich Sausage 13-14 oz",
            image_url=None,
        )
        self.db.record_deals([compound_deal])

        # Verify initial state has 1 compound product
        prods_before = self.db.search_products("Hormel")
        self.assertEqual(len(prods_before), 1)

        # Run renormalize
        disaggregated_obs, new_obs, deleted_orphans = self.db.renormalize_all_deals()
        self.assertEqual(disaggregated_obs, 1)
        self.assertEqual(new_obs, 2)
        self.assertEqual(deleted_orphans, 1)

        # Verify separate clean products exist now
        bacon_res = self.db.search_products("Bacon")
        sausage_res = self.db.search_products("Sausage")
        self.assertEqual(len(bacon_res), 1)
        self.assertEqual(len(sausage_res), 1)
        self.assertEqual(bacon_res[0]["canonical_name"], "Hormel Fully Cooked Bacon 2.52 oz")
        self.assertEqual(sausage_res[0]["canonical_name"], "Eckrich Sausage 13-14 oz")

    def test_delete_flyer(self):
        flyer = FlyerMetadata(
            id=9003,
            merchant="Tom Thumb",
            merchant_id=2381,
            name="Weekly Ad",
            postal_code="00000",
            valid_from="2026-09-16T00:00:00",
            valid_to="2026-09-22T23:59:59",
        )
        self.db.upsert_flyer_run(flyer)
        self.db.record_deals(
            [
                NormalizedDeal(
                    raw_deal_id=999,
                    flyer_id=9003,
                    page_number=1,
                    is_front_page=True,
                    canonical_name="Temporary Product",
                    brand=None,
                    advertised_price=1.99,
                    unit_size=None,
                    unit_type=None,
                    unit_price=None,
                    raw_title="Temporary Product",
                    image_url=None,
                )
            ]
        )
        self.assertEqual(len(self.db.get_deals_for_flyer(9003)), 1)
        deleted_flyers, deleted_obs = self.db.delete_flyer(9003)
        self.assertEqual(deleted_flyers, 1)
        self.assertEqual(deleted_obs, 1)
        self.assertEqual(len(self.db.get_deals_for_flyer(9003)), 0)
        # Orphaned product should also be cleaned up
        self.assertEqual(len(self.db.search_products("Temporary Product")), 0)

    def test_purge_overlapping_untrusted_flyers(self):
        # Insert untrusted/scanned flyer
        untrusted_flyer = FlyerMetadata(
            id=20260916,
            merchant="Tom Thumb",
            merchant_id=2381,
            name="Scanned PDF Ad",
            postal_code="00000",
            valid_from="2026-09-16T00:00:00",
            valid_to="2026-09-22T23:59:59",
        )
        self.db.upsert_flyer_run(untrusted_flyer, is_trusted=False, source_type="manual_backfill_untrusted")
        self.db.record_deals(
            [
                NormalizedDeal(
                    raw_deal_id=10,
                    flyer_id=20260916,
                    page_number=1,
                    is_front_page=True,
                    canonical_name="Roma Tomatoes",
                    brand=None,
                    advertised_price=0.69,
                    unit_size=None,
                    unit_type=None,
                    unit_price=None,
                    raw_title="Roma Tomatoes",
                    image_url=None,
                )
            ]
        )

        # Ingest new live flyer for same dates
        live_flyer = FlyerMetadata(
            id=8131286,
            merchant="Tom Thumb",
            merchant_id=2381,
            name="Weekly Ad",
            postal_code="00000",
            valid_from="2026-09-16T00:00:00-04:00",
            valid_to="2026-09-22T23:59:59-04:00",
        )
        self.db.upsert_flyer_run(live_flyer, is_trusted=True, source_type="flipp_api")

        purged = self.db.purge_overlapping_untrusted_flyers(
            merchant=live_flyer.merchant,
            valid_from=live_flyer.valid_from,
            valid_to=live_flyer.valid_to,
            keep_flyer_id=live_flyer.id,
        )
        self.assertEqual(purged, [20260916])
        self.assertEqual(len(self.db.get_deals_for_flyer(20260916)), 0)

    def test_purge_empty_flyers(self):
        # Insert empty flyer with 0 deals
        empty_flyer = FlyerMetadata(
            id=9999901,
            merchant="Giant Food Stores",
            merchant_id=1,
            name="Empty Ad",
            postal_code="17837",
            valid_from="2026-11-06T00:00:00-05:00",
            valid_to="2026-11-12T23:59:59-05:00",
        )
        self.db.upsert_flyer_run(empty_flyer, is_trusted=True, source_type="flipp_api")

        # Insert populated flyer
        pop_flyer = FlyerMetadata(
            id=9999902,
            merchant="Giant Food Stores",
            merchant_id=1,
            name="Populated Ad",
            postal_code="17837",
            valid_from="2026-11-06T00:00:00-04:00",
            valid_to="2026-11-13T23:59:59-04:00",
        )
        self.db.upsert_flyer_run(pop_flyer, is_trusted=True, source_type="giant_grid_api")
        self.db.record_deals(
            [
                NormalizedDeal(
                    raw_deal_id=101,
                    flyer_id=9999902,
                    page_number=1,
                    is_front_page=True,
                    canonical_name="Milk",
                    brand="Giant",
                    advertised_price=2.99,
                    unit_size=1.0,
                    unit_type="gal",
                    unit_price=2.99,
                    raw_title="Giant Milk Gal",
                    image_url=None,
                )
            ]
        )

        purged = self.db.purge_empty_flyers(merchant="Giant Food Stores")
        self.assertIn(9999901, purged)
        self.assertNotIn(9999902, purged)

    def test_multi_merchant_tracking(self):
        # Insert flyer for Tom Thumb
        tom_thumb_flyer = FlyerMetadata(
            id=1001,
            merchant="Tom Thumb",
            merchant_id=2381,
            name="Weekly Ad",
            postal_code="75080",
            valid_from="2026-10-01T00:00:00",
            valid_to="2026-10-07T23:59:59",
        )
        self.db.upsert_flyer_run(tom_thumb_flyer)

        # Insert flyer for Giant Food Stores (Lewisburg PA)
        giant_flyer = FlyerMetadata(
            id=1002,
            merchant="Giant Food Stores",
            merchant_id=2400,
            name="Weekly Ad",
            postal_code="17837",
            valid_from="2026-10-02T00:00:00",
            valid_to="2026-10-08T23:59:59",
        )
        self.db.upsert_flyer_run(giant_flyer)

        # Ingest a product at both stores
        deal_tt = NormalizedDeal(
            raw_deal_id=1,
            flyer_id=1001,
            page_number=1,
            is_front_page=True,
            canonical_name="Lucerne Large Eggs 12 ct",
            brand="Lucerne",
            advertised_price=1.49,
            unit_size=12.0,
            unit_type="ct",
            unit_price=0.124,
            raw_title="Lucerne Large Eggs 12 ct",
            image_url=None,
        )
        deal_giant = NormalizedDeal(
            raw_deal_id=2,
            flyer_id=1002,
            page_number=1,
            is_front_page=True,
            canonical_name="Lucerne Large Eggs 12 ct",
            brand="Lucerne",
            advertised_price=1.29,
            unit_size=12.0,
            unit_type="ct",
            unit_price=0.107,
            raw_title="Lucerne Large Eggs 12 ct",
            image_url=None,
        )
        self.db.record_deals([deal_tt, deal_giant])

        # Test get_latest_flyer_id
        self.assertEqual(self.db.get_latest_flyer_id("Tom Thumb"), 1001)
        self.assertEqual(self.db.get_latest_flyer_id("Giant"), 1002)
        self.assertEqual(self.db.get_latest_flyer_id("Giant Food Stores"), 1002)
        self.assertEqual(self.db.get_latest_flyer_id(), 1002)  # latest overall

        # Test history with merchant filtering
        products = self.db.search_products("Lucerne Large Eggs")
        self.assertEqual(len(products), 1)
        pid = products[0]["product_id"]

        all_history = self.db.get_product_price_history(pid)
        self.assertEqual(len(all_history), 2)
        self.assertEqual(all_history[0]["merchant"], "Tom Thumb")
        self.assertEqual(all_history[1]["merchant"], "Giant Food Stores")

        tt_history = self.db.get_product_price_history(pid, merchant="Tom Thumb")
        self.assertEqual(len(tt_history), 1)
        self.assertEqual(tt_history[0]["advertised_price"], 1.49)

        giant_history = self.db.get_product_price_history(pid, merchant="Giant")
        self.assertEqual(len(giant_history), 1)
        self.assertEqual(giant_history[0]["advertised_price"], 1.29)

    def test_promo_persistence_and_shelf_price(self):
        flyer = FlyerMetadata(
            id=2001,
            merchant="Tom Thumb",
            merchant_id=2381,
            name="Weekly Ad 2001",
            postal_code="75080",
            valid_from="2026-10-01T00:00:00",
            valid_to="2026-10-07T23:59:59",
        )
        self.db.upsert_flyer_run(flyer)

        deal = NormalizedDeal(
            raw_deal_id=20011,
            flyer_id=2001,
            page_number=1,
            is_front_page=True,
            canonical_name="Doritos Tortilla Chips 9.25 oz",
            brand="Doritos",
            advertised_price=None,
            unit_size=9.25,
            unit_type="oz",
            unit_price=None,
            raw_title="Doritos Tortilla Chips BUY 2 GET 2 FREE",
            image_url=None,
            promo_type="bogo",
            promo_detail="BUY 2 GET 2 FREE",
            qualifying_qty=4,
            base_price=5.89,
        )
        self.db.record_deals([deal])

        deals = self.db.get_deals_for_flyer(2001)
        self.assertEqual(len(deals), 1)
        d = deals[0]
        self.assertEqual(d["promo_type"], "bogo")
        self.assertEqual(d["promo_detail"], "BUY 2 GET 2 FREE")
        self.assertEqual(d["qualifying_qty"], 4)
        self.assertEqual(d["base_price"], 5.89)
        self.assertIsNone(d["advertised_price"])

        pid = d["product_id"]
        # Update product shelf price
        self.db.update_product_shelf_price(pid, 5.89)
        self.assertEqual(self.db.get_product_shelf_price(pid), 5.89)

        # Update deal price with effective price
        self.db.update_deal_price(deal_id=d["id"], advertised_price=2.95, unit_price=0.3189, base_price=5.89)
        updated_deals = self.db.get_deals_for_flyer(2001)
        self.assertEqual(updated_deals[0]["advertised_price"], 2.95)
        self.assertEqual(updated_deals[0]["unit_price"], 0.3189)

    def test_digital_coupons_and_stacks(self):
        # 1. Test upsert digital coupon
        coupon_id = self.db.upsert_digital_coupon({
            "coupon_key": "cereal_1off_test",
            "title": "Save $1.00 on General Mills Cereal",
            "description": "When you buy 1 box",
            "coupon_type": "MFG_COUPON",
            "discount_amount": 1.00,
            "min_spend": 0.0,
            "category": "Cereal",
            "eligible_brand": "General Mills",
            "is_clipped": False,
        })
        self.assertIsNotNone(coupon_id)

        # Retrieve coupons
        coupons = self.db.get_digital_coupons(coupon_type="MFG_COUPON")
        self.assertEqual(len(coupons), 1)
        self.assertEqual(coupons[0]["title"], "Save $1.00 on General Mills Cereal")
        self.assertEqual(coupons[0]["is_clipped"], 0)

        # Mark clipped
        self.db.mark_coupon_clipped("cereal_1off_test")
        unclipped = self.db.get_digital_coupons(unclipped_only=True)
        self.assertEqual(len(unclipped), 0)

        # 2. Test matched stacks
        stack_id = self.db.upsert_matched_stack({
            "product_name": "Cheerios Cereal 8.9 oz",
            "category": "Cereal",
            "retail_price": 1.00,
            "source_type": "FLYER_SALE",
            "store_coupon_discount": 0.0,
            "mfg_coupon_discount": 1.00,
            "final_out_of_pocket": 0.00,
            "is_clipped": False,
            "coupon_references": '[{"key": "cereal_1off_test"}]',
        })
        self.assertIsNotNone(stack_id)

        free_deals = self.db.get_free_deals(max_price=0.00)
        self.assertEqual(len(free_deals), 1)
        self.assertEqual(free_deals[0]["product_name"], "Cheerios Cereal 8.9 oz")
        self.assertEqual(free_deals[0]["final_out_of_pocket"], 0.00)
        self.assertEqual(free_deals[0]["is_free"], 1)

        # Clear matched stacks
        self.db.clear_matched_stacks()
        self.assertEqual(len(self.db.get_all_matched_stacks()), 0)

    def test_get_grouped_price_history(self):
        # 1. Flyer run
        flyer = FlyerMetadata(
            id=9100,
            merchant="Giant Food Stores",
            merchant_id=1,
            name="Weekly Circular",
            postal_code="17837",
            valid_from="2026-10-23T00:00:00",
            valid_to="2026-10-30T23:59:59",
        )
        self.db.upsert_flyer_run(flyer)

        # 2. Record 2 varieties sharing the same ad_title "Turkey Hill Ice Cream"
        v1 = NormalizedDeal(
            raw_deal_id=91001,
            flyer_id=9100,
            page_number=1,
            is_front_page=True,
            canonical_name="Turkey Hill Original Vanilla Ice Cream",
            brand="Turkey Hill",
            advertised_price=3.49,
            unit_size=48.0,
            unit_type="oz",
            unit_price=0.0727,
            raw_title="Turkey Hill Original Vanilla Ice Cream",
            image_url="http://img.com/v1.jpg",
            ad_title="Turkey Hill Ice Cream",
            category="Ice Cream",
        )
        v2 = NormalizedDeal(
            raw_deal_id=91002,
            flyer_id=9100,
            page_number=1,
            is_front_page=True,
            canonical_name="Turkey Hill Dutch Chocolate Ice Cream",
            brand="Turkey Hill",
            advertised_price=3.49,
            unit_size=48.0,
            unit_type="oz",
            unit_price=0.0727,
            raw_title="Turkey Hill Dutch Chocolate Ice Cream",
            image_url="http://img.com/v2.jpg",
            ad_title="Turkey Hill Ice Cream",
            category="Ice Cream",
        )
        self.db.record_deals([v1, v2])

        # 3. Query grouped history
        groups = self.db.get_grouped_price_history("ice cream", merchant="Giant")
        self.assertEqual(len(groups), 1)
        g = groups[0]
        self.assertEqual(g["title"], "Turkey Hill Ice Cream")
        self.assertIn("Turkey Hill", g["brands"])
        self.assertEqual(len(g["runs"]), 1)

        run = g["runs"][0]
        self.assertEqual(run["min_price"], 3.49)
        self.assertEqual(run["max_price"], 3.49)
        self.assertEqual(len(run["varieties"]), 2)
        self.assertIn("Turkey Hill Original Vanilla Ice Cream", run["varieties"])
        self.assertIn("Turkey Hill Dutch Chocolate Ice Cream", run["varieties"])
        self.assertEqual(len(run["observations"]), 2)

        # 4. Verify smart-word search (keywords anywhere in any order with intervening words)
        groups_smart = self.db.get_grouped_price_history("turkey vanilla", merchant="Giant")
        self.assertEqual(len(groups_smart), 1)

        # 5. Verify search_products with smart-word keywords
        products_smart = self.db.search_products("turkey vanilla")
        self.assertEqual(len(products_smart), 1)
        self.assertEqual(products_smart[0]["canonical_name"], "Turkey Hill Original Vanilla Ice Cream")

    def test_compute_history_group_key(self):
        # 1. Multi-pack count unification: "6 ct" vs "6-2.4 oz" collapse to same key
        k1, t1 = self.db._compute_history_group_key({"canonical_name": "CLIF BUILDERS Bars 6 ct", "brand": "Clif"})
        k2, t2 = self.db._compute_history_group_key({"canonical_name": "CLIF BUILDERS Bars 6-2.4 oz", "brand": "CLIF"})
        self.assertEqual(k1, k2)
        self.assertEqual(t1, "CLIF BUILDERS Bars 6 ct")
        self.assertEqual(t2, "CLIF BUILDERS Bars 6 ct")

        # 2. Single-item ounce range collapsing: "1.69-2.40 oz", "2.4 oz", and bare name collapse together
        k3, t3 = self.db._compute_history_group_key({"canonical_name": "CLIF Builders Bars 1.69-2.40 oz", "brand": "CLIF"})
        k4, t4 = self.db._compute_history_group_key({"canonical_name": "CLIF BUILDERS Bars", "brand": "Clif"})
        self.assertEqual(k3, k4)
        self.assertEqual(t3, "CLIF Builders Bars")
        self.assertEqual(t4, "CLIF BUILDERS Bars")

        # 3. Single bars do not merge with multi-packs
        self.assertNotEqual(k1, k3)

        # 4. Weight-tier & packaging bag unification (potatoes, apples, produce)
        # Sized canonical, ad_title without size, and '5 lb Bag' must all collapse to same key and title
        kp1, tp1 = self.db._compute_history_group_key({
            "canonical_name": "Signature SELECT Russet Potatoes 5 lb",
            "brand": "Signature SELECT",
            "unit_size": 5.0,
            "unit_type": "lb",
        })
        kp2, tp2 = self.db._compute_history_group_key({
            "canonical_name": "Signature SELECT Russet Potatoes 5 lb",
            "ad_title": "Signature SELECT Russet Potatoes",
            "brand": "Signature SELECT",
            "unit_size": 5.0,
            "unit_type": "lb",
        })
        kp3, tp3 = self.db._compute_history_group_key({
            "canonical_name": "Signature SELECT Russet Potatoes 5 lb Bag",
            "ad_title": "Signature SELECT Russet Potatoes 5 lb Bag",
            "brand": "Signature SELECT",
            "unit_size": 5.0,
            "unit_type": "lb",
        })
        self.assertEqual(kp1, kp2)
        self.assertEqual(kp2, kp3)
        self.assertEqual(tp1, "Signature SELECT Russet Potatoes 5 lb")
        self.assertEqual(tp2, "Signature SELECT Russet Potatoes 5 lb")
        self.assertEqual(tp3, "Signature SELECT Russet Potatoes 5 lb")

        # 5. Distinct weight tiers (5 lb vs 10 lb) stay separate
        kp10, tp10 = self.db._compute_history_group_key({
            "canonical_name": "Signature SELECT Russet Potatoes 10 lb",
            "brand": "Signature SELECT",
            "unit_size": 10.0,
            "unit_type": "lb",
        })
        self.assertNotEqual(kp1, kp10)
        self.assertEqual(tp10, "Signature SELECT Russet Potatoes 10 lb")

        # 6. Store-brand / USDA Produce prefix unification for commodity produce
        ko1, _ = self.db._compute_history_group_key({
            "canonical_name": "Yellow Onions 3 lb",
            "brand": "Signature SELECT",
            "unit_size": 3.0,
            "unit_type": "lb",
        })
        ko2, _ = self.db._compute_history_group_key({
            "canonical_name": "Our Brand Yellow Onions 3 lb",
            "brand": "Our Brand",
            "unit_size": 3.0,
            "unit_type": "lb",
        })
        ko3, _ = self.db._compute_history_group_key({
            "canonical_name": "Yellow Onions Bag",
            "brand": "USDA Produce",
            "unit_size": 3.0,
            "unit_type": "lb",
        })
        self.assertEqual(ko1, ko2)
        self.assertEqual(ko2, ko3)

        ku1, _ = self.db._compute_history_group_key({
            "canonical_name": "USDA Produce Yellow Onions Bag",
            "brand": "USDA Produce",
        })
        ku2, _ = self.db._compute_history_group_key({
            "canonical_name": "Yellow Onions",
            "brand": "Signature SELECT",
        })
        self.assertEqual(ku1, ku2)

        # 7. Decimal ounce ranges (e.g. 8-16.3 oz) must NOT be misclassified as 8 ct multipacks,
        # and Pillsbury Crescent / Crescents must unify with Pillsbury Crescent Rolls
        kp_cr1, tp_cr1 = self.db._compute_history_group_key({
            "canonical_name": "Pillsbury Crescent 8-16.3 oz",
            "brand": "Pillsbury",
            "unit_size": 12.15,
            "unit_type": "oz",
        })
        kp_cr2, tp_cr2 = self.db._compute_history_group_key({
            "canonical_name": "Pillsbury Crescents 11.05 oz",
            "brand": "Pillsbury",
            "unit_size": 11.05,
            "unit_type": "oz",
        })
        kp_cr3, _ = self.db._compute_history_group_key({
            "canonical_name": "Pillsbury Crescent Rolls 8-13.9 oz",
            "brand": "Pillsbury",
        })
        self.assertEqual(kp_cr1, "pillsbury crescent rolls")
        self.assertEqual(tp_cr1, "Pillsbury Crescent Rolls")
        self.assertEqual(kp_cr1, kp_cr2)
        self.assertEqual(kp_cr2, kp_cr3)

    def test_get_or_create_product_inherits_parent_unsized(self):
        # 1. First circular tracks product without unit sizing
        pid1 = self.db.get_or_create_product(
            canonical_name="Maruchan Ramen Soup",
            brand="Maruchan",
            category="Soup",
            unit_size=None,
            unit_type=None,
        )

        # 2. Subsequent circular tracks the same item with unit size parsed
        pid2 = self.db.get_or_create_product(
            canonical_name="Maruchan Ramen Soup 3 oz",
            brand="Maruchan",
            category="Soup",
            unit_size=3.0,
            unit_type="oz",
        )

        # Must reuse the parent product entity and give the parent the oz
        self.assertEqual(pid1, pid2)
        with self.db._get_connection() as conn:
            row = conn.execute("SELECT * FROM products WHERE product_id = ?", (pid1,)).fetchone()
            self.assertEqual(row["canonical_name"], "Maruchan Ramen Soup 3 oz")
            self.assertEqual(row["unit_size"], 3.0)
            self.assertEqual(row["unit_type"], "oz")

    def test_merge_unsized_products(self):
        with self.db._get_connection() as conn:
            # Create flyer runs
            conn.execute(
                "INSERT INTO flyer_runs (flyer_id, merchant, postal_code, name, valid_from, valid_to) VALUES (?, ?, ?, ?, ?, ?)",
                (101, "Tom Thumb", "00000", "Ad 1", "2026-09-01", "2026-09-07"),
            )
            conn.execute(
                "INSERT INTO flyer_runs (flyer_id, merchant, postal_code, name, valid_from, valid_to) VALUES (?, ?, ?, ?, ?, ?)",
                (102, "Tom Thumb", "00000", "Ad 2", "2026-09-08", "2026-09-14"),
            )

            # Create unsized parent
            cur = conn.execute(
                "INSERT INTO products (canonical_name, brand, category) VALUES (?, ?, ?)",
                ("Fage Greek Yogurt", "Fage", "Yogurt"),
            )
            parent_id = cur.lastrowid

            # Create sized child
            cur = conn.execute(
                "INSERT INTO products (canonical_name, brand, category, unit_size, unit_type) VALUES (?, ?, ?, ?, ?)",
                ("Fage Greek Yogurt 32 oz", "Fage", "Yogurt", 32.0, "oz"),
            )
            child_id = cur.lastrowid

            # Attach observations
            conn.execute(
                "INSERT INTO deal_observations (flyer_id, product_id, raw_deal_id, page_number, is_front_page, advertised_price, raw_title) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (101, parent_id, 1, 1, 0, 5.99, "Fage Greek Yogurt"),
            )
            conn.execute(
                "INSERT INTO deal_observations (flyer_id, product_id, raw_deal_id, page_number, is_front_page, advertised_price, raw_title) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (102, child_id, 2, 1, 0, 4.99, "Fage Greek Yogurt 32 oz"),
            )

        merged = self.db.merge_unsized_products()
        self.assertEqual(merged, 1)

        with self.db._get_connection() as conn:
            # Child must be deleted
            child_row = conn.execute("SELECT * FROM products WHERE product_id = ?", (child_id,)).fetchone()
            self.assertIsNone(child_row)

            # Parent must have child sizing and updated name
            parent_row = conn.execute("SELECT * FROM products WHERE product_id = ?", (parent_id,)).fetchone()
            self.assertIsNotNone(parent_row)
            self.assertEqual(parent_row["canonical_name"], "Fage Greek Yogurt 32 oz")
            self.assertEqual(parent_row["unit_size"], 32.0)
            self.assertEqual(parent_row["unit_type"], "oz")

            # All observations must now point to parent
            obs = conn.execute("SELECT product_id, advertised_price FROM deal_observations WHERE product_id = ?", (parent_id,)).fetchall()
            self.assertEqual(len(obs), 2)
            prices = {o["advertised_price"] for o in obs}
            self.assertEqual(prices, {5.99, 4.99})

    def test_consolidate_packaging_variants(self):
        with self.db._get_connection() as conn:
            conn.execute(
                "INSERT INTO flyer_runs (flyer_id, merchant, postal_code, name, valid_from, valid_to) VALUES (?, ?, ?, ?, ?, ?)",
                (201, "Tom Thumb", "75001", "Ad 1", "2026-05-01", "2026-05-07"),
            )
            # Existing canonical product without container word
            cur = conn.execute(
                "INSERT INTO products (canonical_name, brand, unit_size, unit_type) VALUES (?, ?, ?, ?)",
                ("Signature SELECT Russet Potatoes 5 lb", "Signature SELECT", 5.0, "lb"),
            )
            canonical_id = cur.lastrowid

            # Duplicate product created with container word "5 lb Bag"
            cur = conn.execute(
                "INSERT INTO products (canonical_name, brand, unit_size, unit_type) VALUES (?, ?, ?, ?)",
                ("Signature SELECT Russet Potatoes 5 lb Bag", "Signature SELECT", 5.0, "lb"),
            )
            dup_id = cur.lastrowid

            # Attach deal observation to dup product
            conn.execute(
                "INSERT INTO deal_observations (flyer_id, product_id, raw_deal_id, page_number, is_front_page, advertised_price, raw_title) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (201, dup_id, 10, 1, 0, 1.99, "Signature SELECT Russet Potatoes 5 lb Bag"),
            )

        consolidated = self.db.consolidate_packaging_variants()
        self.assertGreaterEqual(consolidated, 1)

        with self.db._get_connection() as conn:
            dup_row = conn.execute("SELECT * FROM products WHERE product_id = ?", (dup_id,)).fetchone()
            self.assertIsNone(dup_row)

            obs = conn.execute("SELECT product_id, advertised_price FROM deal_observations WHERE product_id = ?", (canonical_id,)).fetchall()
            self.assertEqual(len(obs), 1)
            self.assertEqual(obs[0]["advertised_price"], 1.99)

    def test_observation_level_unit_size_preserved_across_flyers(self):
        """Each deal_observation keeps its own unit_size/unit_type even when sharing a canonical product."""
        f1 = FlyerMetadata(id=901, merchant="Giant Food Stores", merchant_id=1, name="Ad 1", postal_code="17011", valid_from="2026-12-01T00:00:00", valid_to="2026-12-07T23:59:59")
        f2 = FlyerMetadata(id=902, merchant="Giant Food Stores", merchant_id=1, name="Ad 2", postal_code="17011", valid_from="2026-12-11T00:00:00", valid_to="2026-12-17T23:59:59")
        self.db.upsert_flyer_run(f1)
        self.db.upsert_flyer_run(f2)

        self.db.record_deals([
            NormalizedDeal(raw_deal_id=9011, flyer_id=901, page_number=1, is_front_page=True, canonical_name="85% Lean Ground Beef", brand=None, advertised_price=4.59, unit_size=1.0, unit_type="lb", unit_price=4.59, raw_title="85% Lean Ground Beef", image_url=None),
        ])
        self.db.record_deals([
            NormalizedDeal(raw_deal_id=9021, flyer_id=902, page_number=1, is_front_page=True, canonical_name="85% Lean Ground Beef", brand=None, advertised_price=4.59, unit_size=16.0, unit_type="oz", unit_price=0.2869, raw_title="Our Brand 85% Lean Ground Beef", image_url=None),
        ])

        d1 = self.db.get_deals_for_flyer(901)[0]
        d2 = self.db.get_deals_for_flyer(902)[0]
        self.assertEqual(d1["unit_size"], 1.0)
        self.assertEqual(d1["unit_type"], "lb")
        self.assertEqual(d1["unit_price"], 4.59)
        self.assertEqual(d2["unit_size"], 16.0)
        self.assertEqual(d2["unit_type"], "oz")
        self.assertEqual(d2["unit_price"], 0.2869)

    def test_merchant_sku_defaults_crud_and_ttl(self):
        """Merchant-scoped SKU defaults isolate merchants, preserve UPC, and expire after TTL."""
        self.db.upsert_merchant_sku_default(
            merchant="Tom Thumb",
            product_key="Fresh Atlantic Salmon Portions",
            unit_size=5.0,
            unit_type="oz",
            upc="021130000001",
            source="app_enrichment",
        )
        hit = self.db.get_merchant_sku_default("Tom Thumb", "fresh atlantic salmon portions")
        self.assertIsNotNone(hit)
        self.assertEqual(hit["unit_size"], 5.0)
        self.assertEqual(hit["unit_type"], "oz")
        self.assertEqual(hit["upc"], "021130000001")

        # Isolated by merchant
        self.assertIsNone(self.db.get_merchant_sku_default("Giant Food Stores", "fresh atlantic salmon portions"))

        # Update size without wiping existing UPC
        self.db.upsert_merchant_sku_default(
            merchant="Tom Thumb",
            product_key="Fresh Atlantic Salmon Portions",
            unit_size=4.0,
            unit_type="oz",
        )
        updated = self.db.get_merchant_sku_default("Tom Thumb", "fresh atlantic salmon portions")
        self.assertEqual(updated["unit_size"], 4.0)
        self.assertEqual(updated["upc"], "021130000001")

        # Stale entry expires cleanly past TTL
        with self.db._get_connection() as conn:
            conn.execute(
                "UPDATE merchant_sku_defaults SET verified_at = datetime('now', '-60 days') WHERE merchant = ?",
                ("Tom Thumb",),
            )
        self.assertIsNone(self.db.get_merchant_sku_default("Tom Thumb", "fresh atlantic salmon portions", max_age_days=45))


if __name__ == "__main__":
    unittest.main()



