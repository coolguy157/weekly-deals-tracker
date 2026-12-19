"""
test_linter.py
Unit tests for data quality linter, chimera detection, and category mismatch guards.
"""

import unittest
from deals_tracker.src.linter import DealLinter, LintIssue


class TestDealLinter(unittest.TestCase):
    def setUp(self):
        self.linter = DealLinter()

    def test_multi_brand_chimera_detection(self):
        # Distinct brands conflated
        issues = self.linter.lint_product(
            canonical_name="Red Baron Pizza 14.87-23.45 oz. Kellogg's Eggo Waffles",
            brand="Kellogg's",
            category="Pizza",
        )
        self.assertTrue(any(i.issue_type == "multi_brand_chimera" for i in issues))

        # Heinz + Ocean Spray
        issues2 = self.linter.lint_product(
            canonical_name="Heinz Homestyle Gravy 12 oz. Ocean Spray Cranberry Sauce 14 oz",
            brand="Heinz",
            category="Pantry",
        )
        self.assertTrue(any(i.issue_type == "multi_brand_chimera" for i in issues2))

        # Compatible brand pair should NOT trigger chimera error
        clean_issues = self.linter.lint_product(
            canonical_name="Kellogg's Eggo Waffles 12.3 oz",
            brand="Kellogg's",
            category="Breakfast",
        )
        self.assertFalse(any(i.issue_type == "multi_brand_chimera" for i in clean_issues))

    def test_unit_bleed_detection(self):
        # Un-split unit abbreviation period followed by capital letter
        issues = self.linter.lint_product(
            canonical_name="Red Baron Pizza 14.87-23.45 oz. Kellogg's Eggo Waffles",
            brand="Red Baron",
            category="Pizza",
        )
        self.assertTrue(any(i.issue_type == "unit_bleed" for i in issues))

        # Clean unit representation should NOT trigger bleed
        clean_issues = self.linter.lint_product(
            canonical_name="Red Baron Pizza 14.87-23.45 oz",
            brand="Red Baron",
            category="Pizza",
        )
        self.assertFalse(any(i.issue_type == "unit_bleed" for i in clean_issues))

    def test_commodity_conflict_detection(self):
        issues = self.linter.lint_product(
            canonical_name="Red Baron Pizza Waffles",
            brand="Red Baron",
            category="Pizza",
        )
        self.assertTrue(any(i.issue_type == "multi_commodity_conflict" for i in issues))

    def test_category_mismatch_detection(self):
        # Brand Kellogg's with category Pizza
        issues = self.linter.lint_product(
            canonical_name="Kellogg's Eggo Waffles",
            brand="Kellogg's",
            category="Pizza",
        )
        self.assertTrue(any(i.issue_type == "category_mismatch" for i in issues))

        # Normal category matches
        clean_issues = self.linter.lint_product(
            canonical_name="Kellogg's Eggo Waffles",
            brand="Kellogg's",
            category="Breakfast",
        )
        self.assertFalse(any(i.issue_type == "category_mismatch" for i in clean_issues))

    def test_unrealistic_unit_price_detection(self):
        # 16 lb Whole Turkey at $0.0431/lb (advertised $0.69)
        issue = self.linter.check_unrealistic_unit_price(
            canonical_name="Whole Turkey 16 lb",
            category="Turkey",
            advertised_price=0.69,
            unit_price=0.0431,
            unit_size=16.0,
            unit_type="lb",
        )
        self.assertIsNotNone(issue)
        self.assertEqual(issue.issue_type, "unrealistic_unit_price")
        self.assertIn("Unrealistically low unit price", issue.message)

        # Correct unit price $0.69/lb for 1.0 lb
        clean_issue = self.linter.check_unrealistic_unit_price(
            canonical_name="Whole Turkey",
            category="Turkey",
            advertised_price=0.69,
            unit_price=0.69,
            unit_size=1.0,
            unit_type="lb",
        )
        self.assertIsNone(clean_issue)

    def test_unrealistic_advertised_price_detection(self):
        # Concatenated SKU/ID causing $794,989.10 advertised price
        issue = self.linter.check_unrealistic_advertised_price(
            canonical_name="McCormick Hot Chili Seasoning Mix Packet",
            advertised_price=794989.10,
        )
        self.assertIsNotNone(issue)
        self.assertEqual(issue.issue_type, "unrealistic_advertised_price")
        self.assertIn("Unrealistically high advertised price", issue.message)

        # Normal grocery advertised price
        clean_issue = self.linter.check_unrealistic_advertised_price(
            canonical_name="McCormick Hot Chili Seasoning Mix Packet",
            advertised_price=1.00,
        )
        self.assertIsNone(clean_issue)

    def test_per_lb_divided_by_package_weight_detection(self):
        from deals_tracker.src.normalizer.units import is_per_lb_advertised_price

        self.assertTrue(is_per_lb_advertised_price("Chicken Drumsticks - $0.99 /lb. DIGITAL COUPON"))
        self.assertTrue(is_per_lb_advertised_price("Deli Cheese - $6.99 /lb."))
        self.assertFalse(is_per_lb_advertised_price("Berks Smoked Ham - $1 OFF PER LB."))

        # $0.99/lb divided by 4.5 lb -> $0.22/lb (above old $0.20 threshold, caught by raw_title check)
        issue_chicken = self.linter.check_unrealistic_unit_price(
            canonical_name="Our Brand Natural Chicken Drumsticks Family Size Fresh",
            category="Meat & Seafood",
            advertised_price=0.99,
            unit_price=0.22,
            unit_size=4.5,
            unit_type="lb",
            raw_title="Our Brand Natural Chicken Drumsticks Family Size Fresh - $0.99 /lb. DIGITAL COUPON",
        )
        self.assertIsNotNone(issue_chicken)
        self.assertEqual(issue_chicken.issue_type, "unrealistic_unit_price")

        # $6.99/lb deli cheese divided by 2.0 lb -> $3.495/lb
        issue_cheese = self.linter.check_unrealistic_unit_price(
            canonical_name="Cooper Deli Sharp White American Cheese",
            category="Deli",
            advertised_price=6.99,
            unit_price=3.495,
            unit_size=2.0,
            unit_type="lb",
            raw_title="Cooper Deli Sharp White American Cheese - $6.99 /lb. DIGITAL COUPON",
        )
        self.assertIsNotNone(issue_cheese)

        # $1 OFF PER LB on 5 lb ham (adv=23.95, unit_price=4.79) should NOT trigger
        clean_off_lb = self.linter.check_unrealistic_unit_price(
            canonical_name="Berks Fully Cooked Hickory Smoked Whole Berkshire Ham",
            category="Meat & Seafood",
            advertised_price=23.95,
            unit_price=4.79,
            unit_size=5.0,
            unit_type="lb",
            raw_title="Berks Fully Cooked Hickory Smoked Whole Berkshire Ham - $1 OFF PER LB.",
        )
        self.assertIsNone(clean_off_lb)


if __name__ == "__main__":
    unittest.main()
