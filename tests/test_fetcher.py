"""
Unit tests for FlippAdFetcher with mocked API responses.
"""

import unittest
from unittest.mock import patch
from src.fetcher import FlippAdFetcher


class TestFlippAdFetcher(unittest.TestCase):

    def setUp(self):
        self.fetcher = FlippAdFetcher()

    @patch.object(FlippAdFetcher, "_get_json")
    def test_get_flyers_for_zip(self, mock_get_json):
        mock_get_json.return_value = {
            "flyers": [
                {
                    "id": 8131286,
                    "merchant": "Tom Thumb",
                    "merchant_id": 2381,
                    "name": "Weekly Ad",
                    "postal_code": "00000",
                    "valid_from": "2026-09-16T00:00:00-04:00",
                    "valid_to": "2026-09-22T23:59:59-04:00",
                    "width": 10737.0,
                    "height": 2560.0,
                },
                {
                    "id": 7777777,
                    "merchant": "Kroger",
                    "merchant_id": 100,
                    "name": "Weekly Circular",
                    "postal_code": "00000",
                    "valid_from": "2026-09-16T00:00:00-04:00",
                    "valid_to": "2026-09-22T23:59:59-04:00",
                },
            ]
        }

        flyers = self.fetcher.get_flyers_for_zip("00000", merchant_filter="Tom Thumb")
        self.assertEqual(len(flyers), 1)
        self.assertEqual(flyers[0].id, 8131286)
        self.assertEqual(flyers[0].merchant, "Tom Thumb")

    @patch.object(FlippAdFetcher, "_get_json")
    def test_get_flyer_pages_and_items_coordinate_mapping(self, mock_get_json):
        mock_get_json.return_value = {
            "pages": [
                {"id": 1, "page": 1, "left": 0.0, "right": 1463.0, "top": 0.0, "bottom": -2560.0},
                {"id": 2, "page": 2, "left": 1463.0, "right": 3000.0, "top": 0.0, "bottom": -2560.0},
            ],
            "items": [
                {
                    "id": 101,
                    "name": "Lucerne Eggs",
                    "price": 0.97,
                    "left": 500.0,
                    "right": 800.0,
                    "top": -500.0,
                    "bottom": -700.0,
                    "brand": "Lucerne",
                },
                {
                    "id": 102,
                    "name": "Laundry Detergent",
                    "price": 9.99,
                    "left": 2000.0,
                    "right": 2500.0,
                    "top": -500.0,
                    "bottom": -700.0,
                    "brand": "Tide",
                },
            ],
        }

        pages, items = self.fetcher.get_flyer_pages_and_items(8131286, front_page_only=True)
        self.assertEqual(len(pages), 2)
        self.assertEqual(len(items), 1)  # only page 1 item
        self.assertEqual(items[0].name, "Lucerne Eggs")
        self.assertEqual(items[0].page_number, 1)
        self.assertTrue(items[0].is_front_page)

    @patch.object(FlippAdFetcher, "_get_json")
    def test_get_flyer_pages_and_items_savings_lock_detection(self, mock_get_json):
        """Verify that multi-month Savings Lock insert pages (p.1-2) are recognized and p.3 is selected as cover."""
        mock_get_json.return_value = {
            "pages": [
                {"id": 1, "page": 1, "left": 0.0, "right": 1000.0, "top": 0.0, "bottom": -2560.0},
                {"id": 2, "page": 2, "left": 1000.0, "right": 2000.0, "top": 0.0, "bottom": -2560.0},
                {"id": 3, "page": 3, "left": 2000.0, "right": 3000.0, "top": 0.0, "bottom": -2560.0},
            ],
            "items": [
                # Page 1: Savings Lock item (3 months validity)
                {
                    "id": 201,
                    "name": "Savings Lock Coffee",
                    "price": 6.99,
                    "left": 200.0,
                    "right": 500.0,
                    "valid_from": "2026-10-07T00:00:00-04:00",
                    "valid_to": "2027-01-05T23:59:59-05:00",
                },
                # Page 2: Savings Lock item (3 months validity)
                {
                    "id": 202,
                    "name": "Savings Lock Canned Soup",
                    "price": 1.49,
                    "left": 1200.0,
                    "right": 1500.0,
                    "valid_from": "2026-10-07T00:00:00-04:00",
                    "valid_to": "2027-01-05T23:59:59-05:00",
                },
                # Page 3: Weekly Ad Cover deal (7 days validity)
                {
                    "id": 203,
                    "name": "USDA Chuck Roast",
                    "price": 5.99,
                    "left": 2200.0,
                    "right": 2500.0,
                    "valid_from": "2026-10-07T00:00:00-04:00",
                    "valid_to": "2026-10-13T23:59:59-04:00",
                },
            ],
        }

        # 1. Full flyer parse: p.3 is detected as front page
        pages, items = self.fetcher.get_flyer_pages_and_items(8170488)
        self.assertEqual(len(items), 3)
        p1_item = next(it for it in items if it.name == "Savings Lock Coffee")
        p2_item = next(it for it in items if it.name == "Savings Lock Canned Soup")
        p3_item = next(it for it in items if it.name == "USDA Chuck Roast")

        self.assertFalse(p1_item.is_front_page)
        self.assertFalse(p2_item.is_front_page)
        self.assertTrue(p3_item.is_front_page)
        self.assertEqual(p3_item.page_number, 3)

        # 2. front_page_only=True: returns only the p.3 cover item
        pages_fp, items_fp = self.fetcher.get_flyer_pages_and_items(8170488, front_page_only=True)
        self.assertEqual(len(items_fp), 1)
        self.assertEqual(items_fp[0].name, "USDA Chuck Roast")
        self.assertTrue(items_fp[0].is_front_page)

    @patch.object(FlippAdFetcher, "_get_json")
    def test_get_flyer_pages_and_items_thematic_and_unpriced_insert_detection(self, mock_get_json):
        """Verify unpriced promo splash (p.1) and Halloween candy insert (p.2) are bypassed for weekly cover (p.3)."""
        mock_get_json.return_value = {
            "pages": [
                {"id": 1, "page": 1, "left": 0.0, "right": 1000.0, "top": 0.0, "bottom": -2560.0},
                {"id": 2, "page": 2, "left": 1000.0, "right": 2000.0, "top": 0.0, "bottom": -2560.0},
                {"id": 3, "page": 3, "left": 2000.0, "right": 3000.0, "top": 0.0, "bottom": -2560.0},
            ],
            "items": [
                # Page 1: Unpriced vendor promotional splash items
                {"id": 301, "name": "Quaker Cereal", "price": "", "left": 100.0, "right": 300.0},
                {"id": 302, "name": "Doritos Chips", "price": None, "left": 300.0, "right": 500.0},
                {"id": 303, "name": "Pepsi 12pk", "price": None, "left": 500.0, "right": 700.0},
                {"id": 304, "name": "Starry Soda", "price": 7.99, "left": 700.0, "right": 900.0},

                # Page 2: Thematic Halloween candy insert items (no fresh meat/produce)
                {"id": 305, "name": "Hershey's Assorted Halloween Bags", "price": 11.99, "left": 1100.0, "right": 1300.0},
                {"id": 306, "name": "Brach's Candy Bags", "price": 2.99, "left": 1300.0, "right": 1500.0},
                {"id": 307, "name": "Ghirardelli Halloween Chocolate Squares", "price": 4.99, "left": 1500.0, "right": 1700.0},
                {"id": 308, "name": "Totino's Pizza Rolls", "price": 10.99, "left": 1700.0, "right": 1900.0},

                # Page 3: Weekly Ad Cover with fresh anchors
                {"id": 309, "name": "Boneless Skinless Chicken Breasts", "price": 1.69, "left": 2100.0, "right": 2400.0},
                {"id": 310, "name": "Honeycrisp Apples", "price": 0.97, "left": 2400.0, "right": 2700.0},
                {"id": 311, "name": "Fresh 90% Lean Ground Beef", "price": 2.97, "left": 2700.0, "right": 2900.0},
            ],
        }

        pages, items = self.fetcher.get_flyer_pages_and_items(8189860)
        self.assertEqual(len(pages), 3)
        self.assertEqual(len(items), 11)

        # Check front page assignment
        p1_item = next(it for it in items if it.name == "Quaker Cereal")
        p2_item = next(it for it in items if it.name == "Hershey's Assorted Halloween Bags")
        p3_item = next(it for it in items if it.name == "Boneless Skinless Chicken Breasts")

        self.assertFalse(p1_item.is_front_page)
        self.assertFalse(p2_item.is_front_page)
        self.assertTrue(p3_item.is_front_page)
        self.assertEqual(p3_item.page_number, 3)

        # Verify front_page_only filter
        pages_fp, items_fp = self.fetcher.get_flyer_pages_and_items(8189860, front_page_only=True)
        self.assertEqual(len(items_fp), 3)
        self.assertTrue(all(it.is_front_page for it in items_fp))
        self.assertTrue(all(it.page_number == 3 for it in items_fp))

    @patch.object(FlippAdFetcher, "_get_json")
    def test_get_flyer_pages_and_items_seasonal_catering_and_household_inserts(self, mock_get_json):
        """Verify 2-page seasonal inserts (p.1 P&G household + flash sale, p.2 Thanksgiving catering & baking) are ignored in favor of p.3 weekly circular cover."""
        mock_get_json.return_value = {
            "pages": [
                {"id": 1, "page": 1, "left": 0.0, "right": 1000.0, "top": 0.0, "bottom": -2560.0},
                {"id": 2, "page": 2, "left": 1000.0, "right": 2000.0, "top": 0.0, "bottom": -2560.0},
                {"id": 3, "page": 3, "left": 2000.0, "right": 3000.0, "top": 0.0, "bottom": -2560.0},
            ],
            "items": [
                # Page 1: Household paper/cleaning insert with 2-day flash sale and seasonal whole turkey
                {"id": 401, "name": "Tide Liquid Laundry Detergent", "price": 8.99, "left": 100.0, "right": 300.0, "valid_from": "2026-11-04T00:00:00", "valid_to": "2026-11-10T23:59:59"},
                {"id": 402, "name": "Dawn Platinum Powerwash Spray", "price": 2.99, "left": 300.0, "right": 500.0, "valid_from": "2026-11-04T00:00:00", "valid_to": "2026-11-10T23:59:59"},
                {"id": 403, "name": "Charmin Bath Tissue 12 Roll", "price": 14.99, "left": 500.0, "right": 700.0, "valid_from": "2026-11-04T00:00:00", "valid_to": "2026-11-10T23:59:59"},
                {"id": 404, "name": "Puffs Facial Tissue", "price": 6.99, "left": 700.0, "right": 900.0, "valid_from": "2026-11-04T00:00:00", "valid_to": "2026-11-10T23:59:59"},
                {"id": 405, "name": "Pampers Swaddlers Super Pack Diapers", "price": 28.99, "left": 100.0, "right": 300.0, "valid_from": "2026-11-04T00:00:00", "valid_to": "2026-11-10T23:59:59"},
                # 2-day flash sale items (validity 2 days)
                {"id": 406, "name": "Bananas", "price": 0.25, "left": 300.0, "right": 500.0, "valid_from": "2026-11-06T00:00:00", "valid_to": "2026-11-07T23:59:59"},
                {"id": 407, "name": "USDA Choice Beef Chuck Short Ribs", "price": 4.99, "left": 500.0, "right": 700.0, "valid_from": "2026-11-06T00:00:00", "valid_to": "2026-11-07T23:59:59"},
                {"id": 408, "name": "Signature SELECT Whole Turkeys", "price": 0.99, "left": 700.0, "right": 900.0, "valid_from": "2026-11-04T00:00:00", "valid_to": "2026-11-10T23:59:59"},

                # Page 2: Thanksgiving catering dinners ($80-$100) and holiday baking pantry
                {"id": 409, "name": "Prime Rib Dinner", "price": 99.99, "left": 1100.0, "right": 1300.0, "valid_from": "2026-11-04T00:00:00", "valid_to": "2026-11-10T23:59:59"},
                {"id": 410, "name": "Cajun Turkey Dinner", "price": 89.99, "left": 1300.0, "right": 1500.0, "valid_from": "2026-11-04T00:00:00", "valid_to": "2026-11-10T23:59:59"},
                {"id": 411, "name": "Spiral Ham Dinner", "price": 79.99, "left": 1500.0, "right": 1700.0, "valid_from": "2026-11-04T00:00:00", "valid_to": "2026-11-10T23:59:59"},
                {"id": 412, "name": "Nestle Baking Morsels", "price": 3.99, "left": 1700.0, "right": 1900.0, "valid_from": "2026-11-04T00:00:00", "valid_to": "2026-11-10T23:59:59"},
                {"id": 413, "name": "Gold Medal Flour", "price": 3.99, "left": 1100.0, "right": 1300.0, "valid_from": "2026-11-04T00:00:00", "valid_to": "2026-11-10T23:59:59"},
                {"id": 414, "name": "Betty Crocker Favorite Cake Mix", "price": 1.49, "left": 1300.0, "right": 1500.0, "valid_from": "2026-11-04T00:00:00", "valid_to": "2026-11-10T23:59:59"},
                {"id": 415, "name": "Ellis Pecans", "price": 5.99, "left": 1500.0, "right": 1700.0, "valid_from": "2026-11-04T00:00:00", "valid_to": "2026-11-10T23:59:59"},

                # Page 3: Weekly Ad Cover with staple fresh anchors
                {"id": 416, "name": "Boneless Skinless Chicken Breasts", "price": 1.99, "left": 2100.0, "right": 2300.0, "valid_from": "2026-11-04T00:00:00", "valid_to": "2026-11-10T23:59:59"},
                {"id": 417, "name": "Fresh 80% Lean Ground Beef", "price": 3.99, "left": 2300.0, "right": 2500.0, "valid_from": "2026-11-04T00:00:00", "valid_to": "2026-11-10T23:59:59"},
                {"id": 418, "name": "Red Seedless Grapes", "price": 0.97, "left": 2500.0, "right": 2700.0, "valid_from": "2026-11-04T00:00:00", "valid_to": "2026-11-10T23:59:59"},
                {"id": 419, "name": "Medium Avocados", "price": 1.00, "left": 2700.0, "right": 2900.0, "valid_from": "2026-11-04T00:00:00", "valid_to": "2026-11-10T23:59:59"},
            ],
        }

        pages, items = self.fetcher.get_flyer_pages_and_items(8211802)
        self.assertEqual(len(pages), 3)

        p1_tide = next(it for it in items if it.name == "Tide Liquid Laundry Detergent")
        p2_turkey_dinner = next(it for it in items if it.name == "Cajun Turkey Dinner")
        p3_chicken = next(it for it in items if it.name == "Boneless Skinless Chicken Breasts")

        self.assertFalse(p1_tide.is_front_page)
        self.assertEqual(p1_tide.page_number, 1)
        self.assertFalse(p2_turkey_dinner.is_front_page)
        self.assertEqual(p2_turkey_dinner.page_number, 2)
        self.assertTrue(p3_chicken.is_front_page)
        self.assertEqual(p3_chicken.page_number, 3)

        # Front page only filter should yield exclusively page 3 items
        pages_fp, items_fp = self.fetcher.get_flyer_pages_and_items(8211802, front_page_only=True)
        self.assertEqual(len(items_fp), 4)
        self.assertTrue(all(it.is_front_page for it in items_fp))
        self.assertTrue(all(it.page_number == 3 for it in items_fp))

    @patch.object(FlippAdFetcher, "_get_json")
    def test_get_flyer_pages_and_items_structural_insert_wrap_detection(self, mock_get_json):
        """Verify that 2-page insert wraps are detected structurally via N+1 & N+2 relationships even without thematic keywords."""
        mock_get_json.return_value = {
            "pages": [
                {"id": 1, "page": 1, "left": 0.0, "right": 1000.0, "top": 0.0, "bottom": -2560.0},
                {"id": 2, "page": 2, "left": 1000.0, "right": 2000.0, "top": 0.0, "bottom": -2560.0},
                {"id": 3, "page": 3, "left": 2000.0, "right": 3000.0, "top": 0.0, "bottom": -2560.0},
                {"id": 4, "page": 4, "left": 3000.0, "right": 4000.0, "top": 0.0, "bottom": -2560.0},
            ],
            "items": [
                # Page 1: 4 generic promo items (low count)
                {"id": 501, "name": "Kitchen Cookware Pan", "price": 19.99, "left": 100.0, "right": 300.0},
                {"id": 502, "name": "Kitchen Spatula Set", "price": 4.99, "left": 300.0, "right": 500.0},
                {"id": 503, "name": "Glass Mixing Bowl", "price": 9.99, "left": 500.0, "right": 700.0},
                {"id": 504, "name": "Chef Knife 8 inch", "price": 14.99, "left": 700.0, "right": 900.0},

                # Page 2: 4 generic promo items (low count, p2 <= p1, not interior spread)
                {"id": 505, "name": "Storage Container 4pk", "price": 7.99, "left": 1100.0, "right": 1300.0},
                {"id": 506, "name": "Measuring Cups", "price": 3.99, "left": 1300.0, "right": 1500.0},
                {"id": 507, "name": "Cutting Board", "price": 8.99, "left": 1500.0, "right": 1700.0},
                {"id": 508, "name": "Silicone Baking Mat", "price": 5.99, "left": 1700.0, "right": 1900.0},

                # Page 3: 7 items (p3 >= 1.35 * p1, p3 >= 1.35 * p2) with core fresh anchors
                {"id": 509, "name": "USDA Choice Ribeye Steak", "price": 8.99, "left": 2100.0, "right": 2200.0},
                {"id": 510, "name": "Fresh Boneless Chicken Breast", "price": 2.49, "left": 2200.0, "right": 2300.0},
                {"id": 511, "name": "Gala Apples 3lb Bag", "price": 2.99, "left": 2300.0, "right": 2400.0},
                {"id": 512, "name": "Hass Avocados", "price": 0.88, "left": 2400.0, "right": 2500.0},
                {"id": 513, "name": "Fresh Express Salad Kit", "price": 3.00, "left": 2500.0, "right": 2600.0},
                {"id": 514, "name": "Lucerne Whole Milk Gallon", "price": 3.29, "left": 2600.0, "right": 2700.0},
                {"id": 515, "name": "Large Grade A Eggs", "price": 1.49, "left": 2700.0, "right": 2800.0},

                # Page 4: 10 items (p4 > p3 - interior center spread)
                {"id": 516, "name": "General Mills Cheerios", "price": 2.99, "left": 3050.0, "right": 3100.0},
                {"id": 517, "name": "Campbell's Tomato Soup", "price": 1.25, "left": 3100.0, "right": 3200.0},
                {"id": 518, "name": "Kraft Mac & Cheese", "price": 0.99, "left": 3200.0, "right": 3300.0},
                {"id": 519, "name": "Barilla Pasta 16 oz", "price": 1.50, "left": 3300.0, "right": 3400.0},
                {"id": 520, "name": "Ragu Pasta Sauce", "price": 1.99, "left": 3400.0, "right": 3500.0},
                {"id": 521, "name": "Lay's Potato Chips", "price": 2.50, "left": 3500.0, "right": 3600.0},
                {"id": 522, "name": "Oreo Cookies", "price": 3.49, "left": 3600.0, "right": 3700.0},
                {"id": 523, "name": "Coca-Cola 12 Pack", "price": 6.99, "left": 3700.0, "right": 3800.0},
                {"id": 524, "name": "Tide Pods 35 ct", "price": 9.99, "left": 3800.0, "right": 3900.0},
                {"id": 525, "name": "Bounty Paper Towels", "price": 12.99, "left": 3900.0, "right": 4000.0},
            ],
        }

        pages, items = self.fetcher.get_flyer_pages_and_items(9999999)
        self.assertEqual(len(pages), 4)

        # Page 1 and Page 2 are bypassed structurally; Page 3 is detected as the cover
        p1_item = next(it for it in items if it.name == "Kitchen Cookware Pan")
        p2_item = next(it for it in items if it.name == "Storage Container 4pk")
        p3_item = next(it for it in items if it.name == "USDA Choice Ribeye Steak")

        self.assertFalse(p1_item.is_front_page)
        self.assertFalse(p2_item.is_front_page)
        self.assertTrue(p3_item.is_front_page)
        self.assertEqual(p3_item.page_number, 3)

        # front_page_only filter returns only page 3 items
        pages_fp, items_fp = self.fetcher.get_flyer_pages_and_items(9999999, front_page_only=True)
        self.assertEqual(len(items_fp), 7)
        self.assertTrue(all(it.page_number == 3 for it in items_fp))

    @patch.object(FlippAdFetcher, "_get_json")
    def test_hydrate_item_details(self, mock_get_json):
        from src.fetcher import FlyerItem

        it1 = FlyerItem(
            id=1049095604,
            flyer_id=8197163,
            name="CLIF BUILDERS Bars",
            price=10.99,
            original_price=None,
            pre_price_text=None,
            post_price_text=None,
            description=None,
            brand="Clif",
            page_number=7,
            is_front_page=False,
            cutout_image_url=None,
            clean_image_url=None,
        )
        it2 = FlyerItem(
            id=1049095603,
            flyer_id=8197163,
            name="5-Hour Energy Shots",
            price=26.99,
            original_price=None,
            pre_price_text=None,
            post_price_text=None,
            description=None,
            brand=None,
            page_number=7,
            is_front_page=False,
            cutout_image_url=None,
            clean_image_url=None,
        )

        def mock_side_effect(url, **kwargs):
            if "1049095604" in url:
                return {
                    "item": {
                        "id": 1049095604,
                        "description": "6 ct., Select Varieties",
                        "sale_story": "MEMBER PRICE",
                    }
                }
            elif "1049095603" in url:
                return {
                    "item": {
                        "id": 1049095603,
                        "description": "10 ct., Select Varieties",
                        "brand": "5-hour ENERGY",
                    }
                }
            return {}

        mock_get_json.side_effect = mock_side_effect

        self.fetcher.hydrate_item_details([it1, it2])

        self.assertEqual(it1.description, "6 ct., Select Varieties")
        self.assertEqual(it1.pre_price_text, "MEMBER PRICE")
        self.assertEqual(it2.description, "10 ct., Select Varieties")
        self.assertEqual(it2.brand, "5-hour ENERGY")

    @patch.object(FlippAdFetcher, "_get_json")
    def test_get_flyer_pages_and_items_grocery_insert_wrap_dual_cover(self, mock_get_json):
        """Verify that when a grocery insert wrap is present (p.1 grocery doorbusters, p.2 catering/baking, p.3 weekly cover, p.4 center spread), both p.1 and p.3 are marked as front pages."""
        mock_get_json.return_value = {
            "pages": [
                {"id": 1, "page": 1, "left": 0.0, "right": 1000.0, "top": 0.0, "bottom": -2560.0},
                {"id": 2, "page": 2, "left": 1000.0, "right": 2000.0, "top": 0.0, "bottom": -2560.0},
                {"id": 3, "page": 3, "left": 2000.0, "right": 3000.0, "top": 0.0, "bottom": -2560.0},
                {"id": 4, "page": 4, "left": 3000.0, "right": 4000.0, "top": 0.0, "bottom": -2560.0},
            ],
            "items": [
                # Page 1: High-impact grocery insert cover (steak, milk, shrimp, avocados, eggs)
                {"id": 601, "name": "USDA Choice Beef Petite Sirloin", "price": 3.99, "left": 100.0, "right": 300.0, "valid_from": "2026-11-13", "valid_to": "2026-11-15"},
                {"id": 602, "name": "Fairlife Ultra-Filtered Milk", "price": 3.99, "left": 300.0, "right": 500.0, "valid_from": "2026-11-11", "valid_to": "2026-11-17"},
                {"id": 603, "name": "Extra Large Raw Shrimp", "price": 4.99, "left": 500.0, "right": 700.0, "valid_from": "2026-11-13", "valid_to": "2026-11-15"},
                {"id": 604, "name": "Medium Avocados", "price": 0.50, "left": 700.0, "right": 900.0, "valid_from": "2026-11-13", "valid_to": "2026-11-15"},

                # Page 2: Catering & baking inside/back of insert
                {"id": 605, "name": "Homestyle Turkey Dinner", "price": 79.99, "left": 1100.0, "right": 1300.0, "valid_from": "2026-11-11", "valid_to": "2026-11-17"},
                {"id": 606, "name": "Spiral Ham Dinner", "price": 79.99, "left": 1300.0, "right": 1500.0, "valid_from": "2026-11-11", "valid_to": "2026-11-17"},
                {"id": 607, "name": "Gold Medal Flour", "price": 3.99, "left": 1500.0, "right": 1700.0, "valid_from": "2026-11-11", "valid_to": "2026-11-17"},

                # Page 3: Main weekly ad cover (turkey, chicken, butter, bacon)
                {"id": 608, "name": "Whole Turkeys", "price": 0.69, "left": 2100.0, "right": 2300.0, "valid_from": "2026-11-11", "valid_to": "2026-11-17"},
                {"id": 609, "name": "Boneless Skinless Chicken Breasts", "price": 2.97, "left": 2300.0, "right": 2500.0, "valid_from": "2026-11-11", "valid_to": "2026-11-17"},
                {"id": 610, "name": "Lucerne Sweet Cream Butter", "price": 1.97, "left": 2500.0, "right": 2700.0, "valid_from": "2026-11-11", "valid_to": "2026-11-17"},
                {"id": 611, "name": "Jimmy Dean Bacon", "price": 2.97, "left": 2700.0, "right": 2900.0, "valid_from": "2026-11-11", "valid_to": "2026-11-17"},

                # Page 4: Interior center spread (large count)
                *[{"id": 700 + i, "name": f"Pantry Item {i}", "price": 1.99, "left": 3100.0 + i * 20, "right": 3120.0 + i * 20, "valid_from": "2026-11-11", "valid_to": "2026-11-17"} for i in range(25)],
            ],
        }

        pages, items = self.fetcher.get_flyer_pages_and_items(8220154, front_page_only=False, hydrate_details=False)
        self.assertEqual(len(pages), 4)

        p1_steak = next(it for it in items if it.name == "USDA Choice Beef Petite Sirloin")
        p2_dinner = next(it for it in items if it.name == "Homestyle Turkey Dinner")
        p3_turkey = next(it for it in items if it.name == "Whole Turkeys")
        p4_item = next(it for it in items if it.name == "Pantry Item 0")

        # Page 1 (Insert Cover) and Page 3 (Weekly Cover) are both True
        self.assertTrue(p1_steak.is_front_page)
        self.assertEqual(p1_steak.page_number, 1)

        self.assertFalse(p2_dinner.is_front_page)
        self.assertEqual(p2_dinner.page_number, 2)

        self.assertTrue(p3_turkey.is_front_page)
        self.assertEqual(p3_turkey.page_number, 3)

        self.assertFalse(p4_item.is_front_page)
        self.assertEqual(p4_item.page_number, 4)

        # When front_page_only=True, items from both Page 1 and Page 3 are returned
        _, fp_items = self.fetcher.get_flyer_pages_and_items(8220154, front_page_only=True, hydrate_details=False)
        self.assertEqual(len(fp_items), 8)  # 4 on p1 + 4 on p3
        self.assertTrue(all(it.is_front_page for it in fp_items))
        self.assertTrue(all(it.page_number in (1, 3) for it in fp_items))


if __name__ == "__main__":
    unittest.main()
