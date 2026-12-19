"""
Unit tests for DealAnalyzer.
"""

import unittest
from src.database import DealsDatabase
from src.analyzer import DealAnalyzer
from src.fetcher import FlyerMetadata
from src.normalizer import NormalizedDeal


class TestDealAnalyzer(unittest.TestCase):

    def setUp(self):
        self.db = DealsDatabase(":memory:")
        self.analyzer = DealAnalyzer(self.db)

        # Create two past weekly flyer runs
        flyer_1 = FlyerMetadata(
            id=101,
            merchant="Tom Thumb",
            merchant_id=2381,
            name="Weekly Ad",
            postal_code="00000",
            valid_from="2026-08-01T00:00:00",
            valid_to="2026-08-07T23:59:59",
        )
        flyer_2 = FlyerMetadata(
            id=102,
            merchant="Tom Thumb",
            merchant_id=2381,
            name="Weekly Ad",
            postal_code="00000",
            valid_from="2026-08-15T00:00:00",
            valid_to="2026-08-21T23:59:59",
        )
        self.db.upsert_flyer_run(flyer_1)
        self.db.upsert_flyer_run(flyer_2)

        # Seed past pricing observations for "Bacon" ($3.49 and $3.99, avg $3.74)
        self.db.record_deals(
            [
                NormalizedDeal(
                    raw_deal_id=1,
                    flyer_id=101,
                    page_number=1,
                    is_front_page=True,
                    canonical_name="Sugardale Bacon 12 oz.",
                    brand="Sugardale",
                    advertised_price=3.99,
                    unit_size=12.0,
                    unit_type="oz",
                    unit_price=0.33,
                    raw_title="Sugardale Bacon",
                    image_url=None,
                ),
                NormalizedDeal(
                    raw_deal_id=2,
                    flyer_id=102,
                    page_number=1,
                    is_front_page=True,
                    canonical_name="Sugardale Bacon 12 oz.",
                    brand="Sugardale",
                    advertised_price=3.49,
                    unit_size=12.0,
                    unit_type="oz",
                    unit_price=0.29,
                    raw_title="Sugardale Bacon",
                    image_url=None,
                ),
            ]
        )

    def test_all_time_low_evaluation(self):
        # In current flyer 103, Bacon is $2.99 (lower than past $3.49 min)
        flyer_3 = FlyerMetadata(
            id=103,
            merchant="Tom Thumb",
            merchant_id=2381,
            name="Weekly Ad",
            postal_code="00000",
            valid_from="2026-09-01T00:00:00",
            valid_to="2026-09-07T23:59:59",
        )
        self.db.upsert_flyer_run(flyer_3)
        self.db.record_deals(
            [
                NormalizedDeal(
                    raw_deal_id=3,
                    flyer_id=103,
                    page_number=1,
                    is_front_page=True,
                    canonical_name="Sugardale Bacon 12 oz.",
                    brand="Sugardale",
                    advertised_price=2.99,
                    unit_size=12.0,
                    unit_type="oz",
                    unit_price=0.25,
                    raw_title="Sugardale Bacon",
                    image_url=None,
                )
            ]
        )

        evaluations = self.analyzer.evaluate_flyer(103)
        self.assertEqual(len(evaluations), 1)
        ev = evaluations[0]
        self.assertEqual(ev.badge, "NEW_ALL_TIME_LOW")
        self.assertEqual(ev.current_price, 2.99)
        self.assertEqual(ev.historical_min, 3.49)
        self.assertIn("New All-Time Low", ev.summary_reason)

    def test_first_seen_evaluation(self):
        flyer_3 = FlyerMetadata(
            id=103,
            merchant="Tom Thumb",
            merchant_id=2381,
            name="Weekly Ad",
            postal_code="00000",
            valid_from="2026-09-01T00:00:00",
            valid_to="2026-09-07T23:59:59",
        )
        self.db.upsert_flyer_run(flyer_3)
        self.db.record_deals(
            [
                NormalizedDeal(
                    raw_deal_id=4,
                    flyer_id=103,
                    page_number=1,
                    is_front_page=True,
                    canonical_name="New Organic Dragonfruit",
                    brand=None,
                    advertised_price=4.99,
                    unit_size=None,
                    unit_type=None,
                    unit_price=None,
                    raw_title="New Organic Dragonfruit",
                    image_url=None,
                )
            ]
        )

        evaluations = self.analyzer.evaluate_flyer(103)
        dragonfruit = next(e for e in evaluations if "Dragonfruit" in e.canonical_name)
        self.assertEqual(dragonfruit.badge, "FIRST_SEEN")
        self.assertEqual(dragonfruit.past_observations_count, 0)

    def test_price_hike_and_doorbuster_baseline(self):
        # In past, Bacon was $3.49 and $3.99 (avg $3.74).
        # If in current flyer 104, Bacon is $4.99 (> 3.74 * 1.15), it should be a PRICE_HIKE.
        flyer_4 = FlyerMetadata(
            id=104,
            merchant="Tom Thumb",
            merchant_id=2381,
            name="Weekly Ad",
            postal_code="00000",
            valid_from="2026-09-08T00:00:00",
            valid_to="2026-09-14T23:59:59",
        )
        self.db.upsert_flyer_run(flyer_4)
        self.db.record_deals(
            [
                NormalizedDeal(
                    raw_deal_id=5,
                    flyer_id=104,
                    page_number=1,
                    is_front_page=True,
                    canonical_name="Sugardale Bacon 12 oz.",
                    brand="Sugardale",
                    advertised_price=4.99,
                    unit_size=12.0,
                    unit_type="oz",
                    unit_price=0.41,
                    raw_title="Sugardale Bacon",
                    image_url=None,
                )
            ]
        )

        evaluations = self.analyzer.evaluate_flyer(104)
        bacon = next(e for e in evaluations if "Bacon" in e.canonical_name)
        self.assertEqual(bacon.badge, "PRICE_HIKE")
        self.assertIn("Higher than typical promo average", bacon.summary_reason)

    def test_concurrent_same_week_deal_ignored_in_history(self):
        # Suppose a concurrent flyer exists for the same week (e.g. scanned flyer 105 and live flyer 106)
        flyer_scanned = FlyerMetadata(
            id=105,
            merchant="Tom Thumb",
            merchant_id=2381,
            name="Scanned Weekly Ad",
            postal_code="00000",
            valid_from="2026-09-16T00:00:00",
            valid_to="2026-09-22T23:59:59",
        )
        flyer_live = FlyerMetadata(
            id=106,
            merchant="Tom Thumb",
            merchant_id=2381,
            name="Live Weekly Ad",
            postal_code="00000",
            valid_from="2026-09-16T00:00:00-04:00",
            valid_to="2026-09-22T23:59:59-04:00",
        )
        self.db.upsert_flyer_run(flyer_scanned, is_trusted=False)
        self.db.upsert_flyer_run(flyer_live, is_trusted=True)

        # Record Roma Tomatoes in scanned flyer
        self.db.record_deals(
            [
                NormalizedDeal(
                    raw_deal_id=1,
                    flyer_id=105,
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
                ),
                # Record Roma Tomatoes in live flyer
                NormalizedDeal(
                    raw_deal_id=2,
                    flyer_id=106,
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
                ),
            ]
        )

        evaluations = self.analyzer.evaluate_flyer(106)
        roma = next(e for e in evaluations if e.canonical_name == "Roma Tomatoes")
        # Should be FIRST_SEEN because the concurrent flyer 105 is from the same week, not past history
        self.assertEqual(roma.badge, "FIRST_SEEN")
        self.assertEqual(roma.past_observations_count, 0)

    def test_flat_price_history_classifies_as_cycle_refresh(self):
        # When an item was seen only at $3.99 previously, a recurring $3.99 deal should be CYCLE_REFRESH
        flyer_past1 = FlyerMetadata(
            id=201,
            merchant="Tom Thumb",
            merchant_id=2381,
            name="Weekly Ad 1",
            postal_code="00000",
            valid_from="2026-07-01T00:00:00",
            valid_to="2026-07-07T23:59:59",
        )
        flyer_past2 = FlyerMetadata(
            id=202,
            merchant="Tom Thumb",
            merchant_id=2381,
            name="Weekly Ad 2",
            postal_code="00000",
            valid_from="2026-08-01T00:00:00",
            valid_to="2026-08-07T23:59:59",
        )
        flyer_curr = FlyerMetadata(
            id=203,
            merchant="Tom Thumb",
            merchant_id=2381,
            name="Weekly Ad 3",
            postal_code="00000",
            valid_from="2026-09-01T00:00:00",
            valid_to="2026-09-07T23:59:59",
        )
        self.db.upsert_flyer_run(flyer_past1)
        self.db.upsert_flyer_run(flyer_past2)
        self.db.upsert_flyer_run(flyer_curr)

        self.db.record_deals(
            [
                NormalizedDeal(
                    raw_deal_id=10,
                    flyer_id=201,
                    page_number=5,
                    is_front_page=False,
                    canonical_name="Fresh Chicken Wings",
                    brand="Signature SELECT",
                    advertised_price=3.99,
                    unit_size=None,
                    unit_type=None,
                    unit_price=None,
                    raw_title="Fresh Chicken Wings",
                    image_url=None,
                ),
                NormalizedDeal(
                    raw_deal_id=11,
                    flyer_id=202,
                    page_number=5,
                    is_front_page=False,
                    canonical_name="Fresh Chicken Wings",
                    brand="Signature SELECT",
                    advertised_price=3.99,
                    unit_size=None,
                    unit_type=None,
                    unit_price=None,
                    raw_title="Fresh Chicken Wings",
                    image_url=None,
                ),
                NormalizedDeal(
                    raw_deal_id=12,
                    flyer_id=203,
                    page_number=5,
                    is_front_page=False,
                    canonical_name="Fresh Chicken Wings",
                    brand="Signature SELECT",
                    advertised_price=3.99,
                    unit_size=None,
                    unit_type=None,
                    unit_price=None,
                    raw_title="Fresh Chicken Wings",
                    image_url=None,
                ),
            ]
        )

        evals = self.analyzer.evaluate_flyer(203)
        wings = next(e for e in evals if e.canonical_name == "Fresh Chicken Wings")
        self.assertEqual(wings.badge, "CYCLE_REFRESH")
        self.assertIn("Standard promo cycle", wings.summary_reason)

    def test_multi_week_episode_clustering_and_return_to_regular_price(self):
        # Seed 3 consecutive weeks of yogurt at $0.37, then 1 month later at $0.69 (baseline $0.69)
        # Week 1: 2026-06-03 to 2026-06-09 ($0.37)
        # Week 2: 2026-06-10 to 2026-06-16 ($0.37)
        # Week 3: 2026-06-17 to 2026-06-23 ($0.37)
        # Week 8: 2026-07-29 to 2026-08-04 ($0.69)
        f1 = FlyerMetadata(id=301, merchant="Tom Thumb", merchant_id=2381, name="Ad 1", postal_code="00000", valid_from="2026-06-03T00:00:00", valid_to="2026-06-09T23:59:59")
        f2 = FlyerMetadata(id=302, merchant="Tom Thumb", merchant_id=2381, name="Ad 2", postal_code="00000", valid_from="2026-06-10T00:00:00", valid_to="2026-06-16T23:59:59")
        f3 = FlyerMetadata(id=303, merchant="Tom Thumb", merchant_id=2381, name="Ad 3", postal_code="00000", valid_from="2026-06-17T00:00:00", valid_to="2026-06-23T23:59:59")
        f4 = FlyerMetadata(id=304, merchant="Tom Thumb", merchant_id=2381, name="Ad 4", postal_code="00000", valid_from="2026-07-29T00:00:00", valid_to="2026-08-04T23:59:59")
        for f in (f1, f2, f3, f4):
            self.db.upsert_flyer_run(f)

        self.db.record_deals([
            NormalizedDeal(raw_deal_id=31, flyer_id=301, page_number=1, is_front_page=True, canonical_name="Yoplait Yogurt 6 oz", brand="Yoplait", advertised_price=0.37, unit_size=6.0, unit_type="oz", unit_price=0.0617, raw_title="Yoplait Yogurt", image_url=None),
            NormalizedDeal(raw_deal_id=32, flyer_id=302, page_number=1, is_front_page=True, canonical_name="Yoplait Yogurt 6 oz", brand="Yoplait", advertised_price=0.37, unit_size=6.0, unit_type="oz", unit_price=0.0617, raw_title="Yoplait Yogurt", image_url=None),
            NormalizedDeal(raw_deal_id=33, flyer_id=303, page_number=1, is_front_page=True, canonical_name="Yoplait Yogurt 6 oz", brand="Yoplait", advertised_price=0.37, unit_size=6.0, unit_type="oz", unit_price=0.0617, raw_title="Yoplait Yogurt", image_url=None),
        ])

        # Evaluate Week 3 (continuation of multi-week promo)
        evals_w3 = self.analyzer.evaluate_flyer(303)
        yogurt_w3 = next(e for e in evals_w3 if "Yoplait" in e.canonical_name)
        self.assertEqual(yogurt_w3.badge, "CYCLE_REFRESH")
        self.assertIn("Ongoing multi-week promotion", yogurt_w3.summary_reason)

        # Now evaluate Week 8 when regular promo is $0.69
        self.db.record_deals([
            NormalizedDeal(raw_deal_id=34, flyer_id=304, page_number=1, is_front_page=True, canonical_name="Yoplait Yogurt 6 oz", brand="Yoplait", advertised_price=0.69, unit_size=6.0, unit_type="oz", unit_price=0.115, raw_title="Yoplait Yogurt", image_url=None),
        ])

        # Verify cluster_episodes properly grouped weeks 1-3 into 1 single episode
        history = self.db.get_product_price_history(yogurt_w3.product_id)
        past_obs_for_f4 = [h for h in history if h["flyer_id"] in (301, 302, 303)]
        episodes = self.analyzer.cluster_episodes(past_obs_for_f4)
        self.assertEqual(len(episodes), 1)
        self.assertEqual(episodes[0].price, 0.37)
        self.assertEqual(episodes[0].observations_count, 3)

        # Now in flyer 305 (months later), yogurt returns to $0.37 floor after being at $0.69
        f5 = FlyerMetadata(id=305, merchant="Tom Thumb", merchant_id=2381, name="Ad 5", postal_code="00000", valid_from="2026-10-01T00:00:00", valid_to="2026-10-07T23:59:59")
        self.db.upsert_flyer_run(f5)
        self.db.record_deals([
            NormalizedDeal(raw_deal_id=35, flyer_id=305, page_number=1, is_front_page=True, canonical_name="Yoplait Yogurt 6 oz", brand="Yoplait", advertised_price=0.37, unit_size=6.0, unit_type="oz", unit_price=0.0617, raw_title="Yoplait Yogurt", image_url=None),
        ])

        evals_w5 = self.analyzer.evaluate_flyer(305)
        yogurt_w5 = next(e for e in evals_w5 if "Yoplait" in e.canonical_name)
        # Because history has variation ($0.37 and $0.69), returning to $0.37 is a genuine Matches All-Time Low!
        self.assertEqual(yogurt_w5.badge, "MATCHES_ATL")
        self.assertIn("Matches All-Time Low", yogurt_w5.summary_reason)

    def test_tier3_cross_brand_commodity_benchmark(self):
        f_past = FlyerMetadata(
            id=401,
            merchant="Tom Thumb",
            merchant_id=2381,
            name="Weekly Ad 401",
            postal_code="00000",
            valid_from="2026-08-01T00:00:00",
            valid_to="2026-08-07T23:59:59",
        )
        f_curr = FlyerMetadata(
            id=402,
            merchant="Tom Thumb",
            merchant_id=2381,
            name="Weekly Ad 402",
            postal_code="00000",
            valid_from="2026-08-15T00:00:00",
            valid_to="2026-08-21T23:59:59",
        )
        self.db.upsert_flyer_run(f_past)
        self.db.upsert_flyer_run(f_curr)

        # Record past deals for Kraft ($0.31/oz) and Lucerne ($0.25/oz)
        self.db.record_deals(
            [
                NormalizedDeal(
                    raw_deal_id=4011,
                    flyer_id=401,
                    page_number=1,
                    is_front_page=True,
                    canonical_name="Lucerne Shredded Cheese 8 oz",
                    brand="Lucerne",
                    advertised_price=1.99,
                    unit_size=8.0,
                    unit_type="oz",
                    unit_price=0.2488,
                    raw_title="Lucerne Shredded Cheese 8 oz",
                    image_url=None,
                    category="Shredded Cheese",
                ),
                NormalizedDeal(
                    raw_deal_id=4012,
                    flyer_id=401,
                    page_number=1,
                    is_front_page=True,
                    canonical_name="Kraft Shredded Cheese 8 oz",
                    brand="Kraft",
                    advertised_price=2.49,
                    unit_size=8.0,
                    unit_type="oz",
                    unit_price=0.3113,
                    raw_title="Kraft Shredded Cheese 8 oz",
                    image_url=None,
                    category="Shredded Cheese",
                ),
            ]
        )

        # In flyer 402, new bulk brand appears @ $4.99 for 32 oz ($0.1559/oz)
        self.db.record_deals(
            [
                NormalizedDeal(
                    raw_deal_id=4021,
                    flyer_id=402,
                    page_number=1,
                    is_front_page=True,
                    canonical_name="Tillamook Shredded Cheese 32 oz",
                    brand="Tillamook",
                    advertised_price=4.99,
                    unit_size=32.0,
                    unit_type="oz",
                    unit_price=0.1559,
                    raw_title="Tillamook Shredded Cheese 32 oz",
                    image_url=None,
                    category="Shredded Cheese",
                )
            ]
        )

        evals = self.analyzer.evaluate_flyer(402)
        tillamook = next(e for e in evals if "Tillamook" in e.canonical_name)
        self.assertEqual(tillamook.category, "Shredded Cheese")
        self.assertAlmostEqual(tillamook.unit_price, 0.1559, places=3)
        self.assertIn("Best Shredded Cheese price", tillamook.summary_reason)
        self.assertIn("lowest across all brands", tillamook.summary_reason)

    def test_ad_id_derivation(self):
        # 11-digit raw_deal_id (e.g. 10449797220) should derive 10-digit ad_id (1044979722)
        deal_record_1 = {
            "id": 1,
            "product_id": 10,
            "raw_deal_id": 10449797220,
            "canonical_name": "Pepsi 12 pk",
            "advertised_price": 5.50,
            "page_number": 1,
            "is_front_page": 1,
        }
        deal_record_2 = {
            "id": 2,
            "product_id": 11,
            "raw_deal_id": 104497972214,
            "canonical_name": "Canada Dry 12 pk",
            "advertised_price": 5.00,
            "page_number": 1,
            "is_front_page": 1,
        }
        eval_1 = self.analyzer.evaluate_deal(deal_record_1)
        eval_2 = self.analyzer.evaluate_deal(deal_record_2)
        self.assertEqual(eval_1.ad_id, "1044979722")
        self.assertEqual(eval_2.ad_id, "1044979722")

    def test_points_freebie_ranked_first(self):
        flyer = FlyerMetadata(
            id=501,
            merchant="Giant",
            merchant_id=2381,
            name="Weekly Ad",
            postal_code="17837",
            valid_from="2026-10-01T00:00:00",
            valid_to="2026-10-07T23:59:59",
        )
        self.db.upsert_flyer_run(flyer)
        self.db.record_deals(
            [
                NormalizedDeal(
                    raw_deal_id=501,
                    flyer_id=501,
                    page_number=3,
                    is_front_page=False,
                    canonical_name="Barilla Pasta 16 oz",
                    brand="Barilla",
                    advertised_price=None,
                    unit_size=16.0,
                    unit_type="oz",
                    unit_price=None,
                    raw_title="Barilla Pasta 5-POINT FREEBIE SAVE UP TO $2.49",
                    image_url=None,
                    promo_detail="5-POINT FREEBIE",
                ),
                NormalizedDeal(
                    raw_deal_id=502,
                    flyer_id=501,
                    page_number=1,
                    is_front_page=True,
                    canonical_name="Sugardale Bacon 12 oz",
                    brand="Sugardale",
                    advertised_price=1.99,
                    unit_size=12.0,
                    unit_type="oz",
                    unit_price=0.166,
                    raw_title="Sugardale Bacon",
                    image_url=None,
                ),
            ]
        )
        evals = self.analyzer.evaluate_flyer(501)
        self.assertEqual(len(evals), 2)
        # POINTS_FREEBIE should be ranked first ahead of other deals
        self.assertEqual(evals[0].badge, "POINTS_FREEBIE")
        self.assertEqual(evals[0].canonical_name, "Barilla Pasta 16 oz")

    def test_points_valuation_tiering(self):
        flyer = FlyerMetadata(
            id=502,
            merchant="Giant",
            merchant_id=2381,
            name="Weekly Ad",
            postal_code="17837",
            valid_from="2026-10-01T00:00:00",
            valid_to="2026-10-07T23:59:59",
        )
        self.db.upsert_flyer_run(flyer)
        self.db.record_deals(
            [
                # 1. 5-Point Freebie
                NormalizedDeal(
                    raw_deal_id=601,
                    flyer_id=502,
                    page_number=2,
                    is_front_page=False,
                    canonical_name="Yogurt 5.3 oz",
                    brand="Chobani",
                    advertised_price=None,
                    unit_size=5.3,
                    unit_type="oz",
                    unit_price=None,
                    raw_title="Chobani Yogurt 5-POINT FREEBIE SAVE UP TO $1.50",
                    image_url=None,
                    promo_detail="5-POINT FREEBIE",
                ),
                # 2. High-Yield Points Deal: 100 pts for $4.50 item (4.5¢/pt)
                NormalizedDeal(
                    raw_deal_id=602,
                    flyer_id=502,
                    page_number=4,
                    is_front_page=False,
                    canonical_name="Premium Roast Beef 8 oz",
                    brand="Dietz & Watson",
                    advertised_price=None,
                    unit_size=8.0,
                    unit_type="oz",
                    unit_price=None,
                    raw_title="Roast Beef FREE when you redeem 100 CHOICE points SAVE UP TO $4.50",
                    image_url=None,
                    promo_detail="FREE with 100 CHOICE points (Save $4.50)",
                ),
                # 3. Standard Points Redemption: 100 pts for $1.50 item (1.5¢/pt)
                NormalizedDeal(
                    raw_deal_id=603,
                    flyer_id=502,
                    page_number=5,
                    is_front_page=False,
                    canonical_name="Tomato Sauce 15 oz",
                    brand="Our Brand",
                    advertised_price=None,
                    unit_size=15.0,
                    unit_type="oz",
                    unit_price=None,
                    raw_title="Tomato Sauce FREE when you redeem 100 CHOICE points SAVE UP TO $1.50",
                    image_url=None,
                    promo_detail="FREE with 100 CHOICE points (Save $1.50)",
                ),
                # 4. Regular Cash Deal
                NormalizedDeal(
                    raw_deal_id=604,
                    flyer_id=502,
                    page_number=1,
                    is_front_page=True,
                    canonical_name="Bacon 16 oz",
                    brand="Oscar Mayer",
                    advertised_price=3.99,
                    unit_size=16.0,
                    unit_type="oz",
                    unit_price=0.249,
                    raw_title="Oscar Mayer Bacon",
                    image_url=None,
                ),
            ]
        )
        evals = self.analyzer.evaluate_flyer(502)
        self.assertEqual(len(evals), 4)

        eval_map = {e.canonical_name: e for e in evals}
        # Check badges and prices
        self.assertEqual(eval_map["Yogurt 5.3 oz"].badge, "POINTS_FREEBIE")
        self.assertEqual(eval_map["Yogurt 5.3 oz"].current_price, 0.0)

        self.assertEqual(eval_map["Premium Roast Beef 8 oz"].badge, "POINTS_DEAL")
        self.assertEqual(eval_map["Premium Roast Beef 8 oz"].current_price, 1.00)

        self.assertEqual(eval_map["Tomato Sauce 15 oz"].badge, "POINTS_REDEMPTION")
        self.assertEqual(eval_map["Tomato Sauce 15 oz"].current_price, 1.00)

        # Ordering check: POINTS_FREEBIE first, POINTS_DEAL ahead of POINTS_REDEMPTION
        badges_order = [e.badge for e in evals]
        self.assertEqual(badges_order[0], "POINTS_FREEBIE")
        self.assertIn("POINTS_DEAL", badges_order)
        self.assertIn("POINTS_REDEMPTION", badges_order)
        self.assertLess(badges_order.index("POINTS_DEAL"), badges_order.index("POINTS_REDEMPTION"))

    def test_cross_merchant_banner_scoping(self):
        """Verify un-sized commodities from one merchant (e.g. Tom Thumb $20.99 cupcakes) do not distort another (Giant $4.99 cupcakes)."""
        flyer_tt = FlyerMetadata(
            id=701,
            merchant="Tom Thumb",
            merchant_id=1,
            name="Weekly Ad",
            postal_code="75001",
            valid_from="2026-10-01T00:00:00",
            valid_to="2026-10-07T23:59:59",
        )
        self.db.upsert_flyer_run(flyer_tt)
        self.db.record_deals(
            [
                NormalizedDeal(
                    raw_deal_id=70101,
                    flyer_id=701,
                    page_number=1,
                    is_front_page=False,
                    canonical_name="Cupcakes",
                    brand=None,
                    advertised_price=20.99,
                    unit_size=None,
                    unit_type=None,
                    unit_price=None,
                    raw_title="Bakery Cupcake Platter",
                    image_url=None,
                )
            ]
        )

        flyer_giant = FlyerMetadata(
            id=702,
            merchant="Giant Food Stores",
            merchant_id=2,
            name="Weekly Ad",
            postal_code="17837",
            valid_from="2026-10-08T00:00:00",
            valid_to="2026-10-15T23:59:59",
        )
        self.db.upsert_flyer_run(flyer_giant)
        self.db.record_deals(
            [
                NormalizedDeal(
                    raw_deal_id=70201,
                    flyer_id=702,
                    page_number=1,
                    is_front_page=False,
                    canonical_name="Cupcakes",
                    brand=None,
                    advertised_price=4.99,
                    unit_size=None,
                    unit_type=None,
                    unit_price=None,
                    raw_title="Cupcakes",
                    image_url=None,
                )
            ]
        )

        evals_giant = self.analyzer.evaluate_flyer(702)
        self.assertEqual(len(evals_giant), 1)
        # Giant's cupcakes should NOT compare against Tom Thumb's $20.99 platter
        self.assertEqual(evals_giant[0].badge, "FIRST_SEEN")
        self.assertNotEqual(evals_giant[0].badge, "ALL_TIME_LOW")

    def test_spend_save_proportional_price_not_net_spend(self):
        flyer = FlyerMetadata(
            id=801,
            merchant="Giant Food Stores",
            merchant_id=2,
            name="Weekly Ad",
            postal_code="17837",
            valid_from="2026-10-08T00:00:00",
            valid_to="2026-10-15T23:59:59",
        )
        self.db.upsert_flyer_run(flyer)
        self.db.record_deals(
            [
                NormalizedDeal(
                    raw_deal_id=80101,
                    flyer_id=801,
                    page_number=8,
                    is_front_page=False,
                    canonical_name="Gerber Natural Toddler Fruit & Veggie Favorites Variety Pack",
                    brand="Gerber",
                    advertised_price=7.99,
                    unit_size=9.0,
                    unit_type="ct",
                    unit_price=0.8878,
                    raw_title="Gerber Natural Toddler Fruit & Veggie Favorites Variety Pack - 9 ct - SAVE $25 When you spend $75 on participating products*",
                    image_url=None,
                    promo_type="spend_save",
                    promo_detail="SAVE $25.00 When you spend $75.00 (Net Spend: $50.00)",
                )
            ]
        )
        evals = self.analyzer.evaluate_flyer(801)
        self.assertEqual(len(evals), 1)
        # Should be 33.3% off $7.99 -> $5.33, NEVER the $50 basket net spend!
        self.assertEqual(evals[0].current_price, 5.33)
        self.assertEqual(evals[0].badge, "SPEND_SAVE")

    def test_parent_ad_history_and_category_benchmark_elevation(self):
        # 1. Past flyer has parent ad "Turkey Hill Ice Cream" at $6.00
        flyer_past = FlyerMetadata(
            id=901,
            merchant="Giant Food Stores",
            merchant_id=1,
            name="Past Ad",
            postal_code="17837",
            valid_from="2026-10-09T00:00:00",
            valid_to="2026-10-16T23:59:59",
        )
        self.db.upsert_flyer_run(flyer_past)
        self.db.record_deals(
            [
                NormalizedDeal(
                    raw_deal_id=90101,
                    flyer_id=901,
                    page_number=1,
                    is_front_page=True,
                    canonical_name="Turkey Hill Ice Cream",
                    brand="Turkey Hill",
                    advertised_price=6.00,
                    unit_size=48.0,
                    unit_type="oz",
                    unit_price=0.125,
                    raw_title="Turkey Hill Ice Cream - 2 FOR $6.00",
                    image_url=None,
                    ad_title="Turkey Hill Ice Cream",
                    category="Ice Cream",
                )
            ]
        )

        # 2. Current flyer has a disambiguated flavor variety at $3.49
        flyer_curr = FlyerMetadata(
            id=902,
            merchant="Giant Food Stores",
            merchant_id=1,
            name="Current Ad",
            postal_code="17837",
            valid_from="2026-10-23T00:00:00",
            valid_to="2026-10-30T23:59:59",
        )
        self.db.upsert_flyer_run(flyer_curr)
        self.db.record_deals(
            [
                NormalizedDeal(
                    raw_deal_id=90201,
                    flyer_id=902,
                    page_number=1,
                    is_front_page=True,
                    canonical_name="Turkey Hill Butter Pecan Frozen Dairy Dessert",
                    brand="Turkey Hill",
                    advertised_price=3.49,
                    unit_size=46.0,
                    unit_type="oz",
                    unit_price=0.0759,
                    raw_title="Turkey Hill Butter Pecan Frozen Dairy Dessert - $3.49",
                    image_url=None,
                    ad_title="Turkey Hill Ice Cream",
                    category="Ice Cream",
                )
            ]
        )

        evals = self.analyzer.evaluate_flyer(902)
        self.assertEqual(len(evals), 1)
        deal = evals[0]

        # Must NOT be FIRST_SEEN: should inherit parent ad history and recognize 41.8% drop
        self.assertNotEqual(deal.badge, "FIRST_SEEN")
        self.assertEqual(deal.badge, "NEW_ALL_TIME_LOW")
        self.assertAlmostEqual(deal.historical_min, 6.00)
        self.assertTrue(deal.is_category_best)
        self.assertIn("New All-Time Low", deal.summary_reason)
        self.assertIn("Best Ice Cream price", deal.summary_reason)

    def test_points_multiplier_priced_deal_preserves_atl(self):
        """Priced items with points multipliers (e.g. $1.97 Nabisco Crackers with 4X points)
        must be evaluated on cash price history (e.g. NEW_ALL_TIME_LOW) and not blindly
        usurped by a generic POINTS_REWARD badge."""
        # 1. Historical flyer with $2.99 and $3.49 prices
        flyer1 = FlyerMetadata(
            id=1001,
            merchant="Tom Thumb",
            merchant_id=1,
            name="Weekly Ad 1",
            postal_code="75080",
            valid_from="2026-09-01T00:00:00",
            valid_to="2026-09-07T23:59:59",
        )
        self.db.upsert_flyer_run(flyer1)
        self.db.record_deals(
            [
                NormalizedDeal(
                    raw_deal_id=10001,
                    flyer_id=1001,
                    page_number=3,
                    is_front_page=True,
                    canonical_name="Ritz Toasted Chips 7.1-8.1 oz",
                    brand="Ritz",
                    advertised_price=2.99,
                    unit_size=8.1,
                    unit_type="oz",
                    unit_price=0.369,
                    raw_title="Ritz Toasted Chips",
                    image_url=None,
                    promo_type="standard",
                )
            ]
        )

        # 2. Current flyer offering $1.97 with Earn 4X for U points
        flyer2 = FlyerMetadata(
            id=1002,
            merchant="Tom Thumb",
            merchant_id=1,
            name="Weekly Ad 2",
            postal_code="75080",
            valid_from="2026-10-28T00:00:00",
            valid_to="2026-11-03T23:59:59",
        )
        self.db.upsert_flyer_run(flyer2)
        self.db.record_deals(
            [
                NormalizedDeal(
                    raw_deal_id=10002,
                    flyer_id=1002,
                    page_number=3,
                    is_front_page=True,
                    canonical_name="Ritz Toasted Chips 7.1-8.1 oz",
                    brand="Ritz",
                    advertised_price=1.97,
                    unit_size=8.1,
                    unit_type="oz",
                    unit_price=0.243,
                    raw_title="Ritz Toasted Chips Earn 4X POINTS with forU",
                    image_url=None,
                    promo_type="points_bonus",
                    promo_detail="EARN 4X FOR U POINTS (~6.0% back in for U rewards)",
                )
            ]
        )

        evals = self.analyzer.evaluate_flyer(1002)
        self.assertEqual(len(evals), 1)
        deal = evals[0]

        # Must evaluate as an All-Time Low, NOT POINTS_REWARD
        self.assertEqual(deal.badge, "NEW_ALL_TIME_LOW")
        self.assertAlmostEqual(deal.historical_min, 2.99)
        self.assertAlmostEqual(deal.current_price, 1.97)
        self.assertIn("New All-Time Low", deal.summary_reason)
        # Multiplier perk should be preserved in the note
        self.assertIn("4X for U points", deal.summary_reason)
        self.assertIn("6.0% back", deal.summary_reason)

    def test_gum_category_benchmarking(self):
        """First-seen gum SKU should benchmark against historical Gum category entries."""
        # Flyer 201: Wrigley's Extra Gum 15 ct at $2.29 ($0.1527/ct)
        flyer_201 = FlyerMetadata(
            id=201,
            merchant="Tom Thumb",
            merchant_id=2381,
            name="Weekly Ad",
            postal_code="00000",
            valid_from="2026-04-01T00:00:00",
            valid_to="2026-04-07T23:59:59",
        )
        # Flyer 202: Current flyer with Trident Chewing Gum 14 ct at $2.29 ($0.1636/ct)
        flyer_202 = FlyerMetadata(
            id=202,
            merchant="Tom Thumb",
            merchant_id=2381,
            name="Weekly Ad",
            postal_code="00000",
            valid_from="2026-10-28T00:00:00",
            valid_to="2026-11-03T23:59:59",
        )
        self.db.upsert_flyer_run(flyer_201)
        self.db.upsert_flyer_run(flyer_202)

        self.db.record_deals(
            [
                NormalizedDeal(
                    raw_deal_id=2001,
                    flyer_id=201,
                    page_number=6,
                    is_front_page=False,
                    canonical_name="Wrigley's Extra Gum 15 ct",
                    brand="Extra",
                    advertised_price=2.29,
                    unit_size=15.0,
                    unit_type="ct",
                    unit_price=0.1527,
                    raw_title="Wrigley's Extra Gum",
                    image_url=None,
                    category="Gum",
                ),
                # Vitafusion Gummies in Health & Beauty must NOT contaminate Gum category history
                NormalizedDeal(
                    raw_deal_id=2002,
                    flyer_id=201,
                    page_number=20,
                    is_front_page=False,
                    canonical_name="vitafusion Multivitamin Gummies 150 ct",
                    brand="vitafusion",
                    advertised_price=5.50,
                    unit_size=150.0,
                    unit_type="ct",
                    unit_price=0.0367,
                    raw_title="vitafusion Multivitamin Gummies",
                    image_url=None,
                    category="Health & Beauty",
                ),
            ]
        )

        self.db.record_deals(
            [
                NormalizedDeal(
                    raw_deal_id=2003,
                    flyer_id=202,
                    page_number=6,
                    is_front_page=False,
                    canonical_name="Trident Chewing Gum 14 ct",
                    brand="Trident",
                    advertised_price=2.29,
                    unit_size=14.0,
                    unit_type="ct",
                    unit_price=0.1636,
                    raw_title="Trident Chewing Gum",
                    image_url=None,
                    category="Gum",
                )
            ]
        )

        evals = self.analyzer.evaluate_flyer(202)
        self.assertEqual(len(evals), 1)
        deal = evals[0]

        # Trident should be evaluated as STANDARD_DEAL against Gum category average (~$0.16/ct)
        self.assertEqual(deal.badge, "STANDARD_DEAL")
        self.assertEqual(deal.category, "Gum")
        self.assertIn("Standard deal within normal range for Gum", deal.summary_reason)
        self.assertAlmostEqual(deal.category_min_unit_price, 0.1527, places=3)
        self.assertAlmostEqual(deal.category_avg_unit_price, 0.1582, places=3)

    def test_one_cent_difference_matches_atl(self):
        # Flyer 1: past low was $3.00
        flyer_1 = FlyerMetadata(
            id=301,
            merchant="Tom Thumb",
            merchant_id=2381,
            name="Past Ad",
            postal_code="00000",
            valid_from="2026-08-01T00:00:00",
            valid_to="2026-08-07T23:59:59",
        )
        self.db.upsert_flyer_run(flyer_1)
        self.db.record_deals(
            [
                NormalizedDeal(
                    raw_deal_id=1,
                    flyer_id=301,
                    page_number=1,
                    is_front_page=True,
                    canonical_name="Quaker Instant Oatmeal 8-10 ct",
                    brand="Quaker",
                    advertised_price=3.00,
                    unit_size=9.0,
                    unit_type="ct",
                    unit_price=0.3333,
                    raw_title="Quaker Instant Oatmeal",
                    image_url=None,
                )
            ]
        )

        # Flyer 2: current price is $2.99 (1-cent psychological difference)
        flyer_2 = FlyerMetadata(
            id=302,
            merchant="Tom Thumb",
            merchant_id=2381,
            name="Current Ad",
            postal_code="00000",
            valid_from="2026-09-01T00:00:00",
            valid_to="2026-09-07T23:59:59",
        )
        self.db.upsert_flyer_run(flyer_2)
        self.db.record_deals(
            [
                NormalizedDeal(
                    raw_deal_id=2,
                    flyer_id=302,
                    page_number=1,
                    is_front_page=True,
                    canonical_name="Quaker Instant Oatmeal 8-10 ct",
                    brand="Quaker",
                    advertised_price=2.99,
                    unit_size=9.0,
                    unit_type="ct",
                    unit_price=0.3322,
                    raw_title="Quaker Instant Oatmeal",
                    image_url=None,
                )
            ]
        )

        evals = self.analyzer.evaluate_flyer(302)
        self.assertEqual(len(evals), 1)
        deal = evals[0]
        # Must be MATCHES_ATL rather than NEW_ALL_TIME_LOW
        self.assertEqual(deal.badge, "MATCHES_ATL")
        self.assertIn("Matches All-Time Low", deal.summary_reason)

    def test_same_merchant_history_excludes_incompatible_unit_sizes(self):
        """Same-merchant observations with different unit_size/unit_type (e.g. 2 ltr vs 12 pk) must not pollute ATL."""
        f1 = FlyerMetadata(id=951, merchant="Giant Food Stores", merchant_id=1, name="Ad 1", postal_code="17011", valid_from="2026-11-01T00:00:00", valid_to="2026-11-07T23:59:59")
        f2 = FlyerMetadata(id=952, merchant="Giant Food Stores", merchant_id=1, name="Ad 2", postal_code="17011", valid_from="2026-12-11T00:00:00", valid_to="2026-12-17T23:59:59")
        self.db.upsert_flyer_run(f1)
        self.db.upsert_flyer_run(f2)

        # Past observation: 2 ltr for $2.00 under shared canonical name
        self.db.record_deals([
            NormalizedDeal(raw_deal_id=9511, flyer_id=951, page_number=1, is_front_page=True, canonical_name="Pepsi Cola Soda", brand="Pepsi", advertised_price=2.00, unit_size=2.0, unit_type="ltr", unit_price=1.00, raw_title="Pepsi Cola Soda 2 ltr", image_url=None, category="Soda"),
        ])
        # Current observation: 12 pk for $5.00 under same canonical name
        self.db.record_deals([
            NormalizedDeal(raw_deal_id=9521, flyer_id=952, page_number=1, is_front_page=True, canonical_name="Pepsi Cola Soda", brand="Pepsi", advertised_price=5.00, unit_size=12.0, unit_type="pk", unit_price=0.4167, raw_title="Pepsi Cola Soda 12 pk", image_url=None, category="Soda"),
        ])

        evals = self.analyzer.evaluate_flyer(952)
        self.assertEqual(len(evals), 1)
        # Must NOT claim +150% above $2.00 average
        self.assertNotIn("2.00", evals[0].summary_reason)


if __name__ == "__main__":
    unittest.main()


