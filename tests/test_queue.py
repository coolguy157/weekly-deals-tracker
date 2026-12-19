"""
Unit tests for the Deal Anomaly Review Queue and Quarantine system.
"""

import unittest
from src.database import DealsDatabase
from src.fetcher import FlyerMetadata
from src.normalizer import NormalizedDeal
from src.linter import DealLinter


class TestReviewQueue(unittest.TestCase):

    def setUp(self):
        self.db = DealsDatabase(":memory:")
        self.flyer = FlyerMetadata(
            id=1001,
            merchant="Tom Thumb",
            merchant_id=2381,
            name="Weekly Ad",
            postal_code="75080",
            valid_from="2026-11-18T00:00:00",
            valid_to="2026-11-24T23:59:59",
        )
        self.db.upsert_flyer_run(self.flyer)

    def test_queue_and_quarantine_deal(self):
        deal = NormalizedDeal(
            raw_deal_id=1,
            flyer_id=1001,
            page_number=1,
            is_front_page=True,
            canonical_name="Whole Turkey 16 lb",
            raw_title="Whole Turkey 16 lb",
            brand="Honeysuckle",
            unit_size=16.0,
            unit_type="lb",
            advertised_price=0.69,
            unit_price=0.0431,
            image_url=None,
            category="Poultry",
        )
        self.db.record_deals([deal])

        # Get observation ID
        deals = self.db.get_deals_for_flyer(1001)
        self.assertEqual(len(deals), 1)
        deal_id = deals[0]["id"]
        product_id = deals[0]["product_id"]

        # Queue anomaly
        rev_id = self.db.queue_deal(
            deal_id=deal_id,
            flyer_id=1001,
            product_id=product_id,
            issue_type="unrealistic_unit_price",
            severity="error",
            reason="Unrealistically low unit price $0.0431/lb",
            suggested_action="Per-pound price divided by bird weight",
            quarantine=True,
        )
        self.assertIsNotNone(rev_id)

        # Check pending queue
        queue_items = self.db.get_review_queue(status="pending")
        self.assertEqual(len(queue_items), 1)
        self.assertEqual(queue_items[0]["canonical_name"], "Whole Turkey 16 lb")
        self.assertEqual(queue_items[0]["status"], "pending")
        self.assertEqual(queue_items[0]["is_quarantined"], 1)

        # Active deals view must exclude quarantined deals by default!
        active_deals = self.db.get_deals_for_flyer(1001)
        self.assertEqual(len(active_deals), 0)

        # But can be viewed when explicitly requested
        quarantined_included = self.db.get_deals_for_flyer(1001, include_quarantined=True)
        self.assertEqual(len(quarantined_included), 1)

    def test_approve_deal(self):
        deal = NormalizedDeal(
            raw_deal_id=2,
            flyer_id=1001,
            page_number=1,
            is_front_page=True,
            canonical_name="Blackstone 4-Burner Griddle",
            brand="Blackstone",
            advertised_price=599.99,
            unit_size=1.0,
            unit_type="ea",
            unit_price=599.99,
            raw_title="Blackstone 4-Burner Griddle",
            image_url=None,
        )
        self.db.record_deals([deal])
        deals = self.db.get_deals_for_flyer(1001)
        deal_id = deals[0]["id"]
        product_id = deals[0]["product_id"]

        self.db.queue_deal(
            deal_id=deal_id,
            flyer_id=1001,
            product_id=product_id,
            issue_type="unrealistic_advertised_price",
            reason="Price $599.99 > $200",
            quarantine=True,
        )

        # Approve
        success = self.db.approve_deal(deal_id, notes="Legitimate outdoor appliance")
        self.assertTrue(success)

        # Status updated and unquarantined
        item = self.db.get_review_item(deal_id)
        self.assertEqual(item["status"], "approved")
        self.assertEqual(item["is_quarantined"], 0)

        # Visible in active flyer deals again
        active_deals = self.db.get_deals_for_flyer(1001)
        self.assertEqual(len(active_deals), 1)

    def test_dismiss_deal(self):
        deal = NormalizedDeal(
            raw_deal_id=3,
            flyer_id=1001,
            page_number=1,
            is_front_page=True,
            canonical_name="Corrupt Glued UPC Barcode",
            brand=None,
            advertised_price=794989.10,
            unit_size=1.0,
            unit_type="ea",
            unit_price=794989.10,
            raw_title="Corrupt Item",
            image_url=None,
        )
        self.db.record_deals([deal])
        deals = self.db.get_deals_for_flyer(1001)
        deal_id = deals[0]["id"]
        product_id = deals[0]["product_id"]

        self.db.queue_deal(
            deal_id=deal_id,
            flyer_id=1001,
            product_id=product_id,
            issue_type="unrealistic_advertised_price",
            reason="Corrupt glued SKU",
            quarantine=True,
        )

        success = self.db.dismiss_deal(deal_id, notes="Junk barcode deal")
        self.assertTrue(success)

        item = self.db.get_review_item(deal_id)
        self.assertEqual(item["status"], "dismissed")
        self.assertEqual(item["is_quarantined"], 1)

        # Stays hidden from active deals
        self.assertEqual(len(self.db.get_deals_for_flyer(1001)), 0)

    def test_fix_deal(self):
        deal = NormalizedDeal(
            raw_deal_id=4,
            flyer_id=1001,
            page_number=1,
            is_front_page=True,
            canonical_name="Whole Turkey 16 lb",
            brand="Honeysuckle",
            advertised_price=0.69,
            unit_size=16.0,
            unit_type="lb",
            unit_price=0.0431,
            raw_title="Whole Turkey 16 lb",
            image_url=None,
            category="Poultry",
        )
        self.db.record_deals([deal])
        deals = self.db.get_deals_for_flyer(1001)
        deal_id = deals[0]["id"]
        product_id = deals[0]["product_id"]

        self.db.queue_deal(
            deal_id=deal_id,
            flyer_id=1001,
            product_id=product_id,
            issue_type="unrealistic_unit_price",
            reason="Divided by bird weight",
            quarantine=True,
        )

        # Fix deal: reset unit_size to 1.0 lb and unit_price to 0.69
        success = self.db.fix_deal(
            deal_id,
            unit_size=1.0,
            unit_type="lb",
            advertised_price=0.69,
            unit_price=0.69,
            notes="Corrected bird weight division: sold at $0.69/lb",
        )
        self.assertTrue(success)

        item = self.db.get_review_item(deal_id)
        self.assertEqual(item["status"], "fixed")
        self.assertEqual(item["unit_price"], 0.69)
        self.assertEqual(item["unit_size"], 1.0)
        self.assertEqual(item["is_quarantined"], 0)

        # Now active and correct
        active_deals = self.db.get_deals_for_flyer(1001)
        self.assertEqual(len(active_deals), 1)
        self.assertEqual(active_deals[0]["unit_price"], 0.69)

    def test_audit_and_queue_deals(self):
        deal = NormalizedDeal(
            raw_deal_id=5,
            flyer_id=1001,
            page_number=1,
            is_front_page=True,
            canonical_name="Whole Turkey",
            brand="Honeysuckle",
            advertised_price=0.69,
            unit_size=16.0,
            unit_type="lb",
            unit_price=0.0431,
            raw_title="Whole Turkey 16 lb",
            image_url=None,
            category="Poultry",
        )
        self.db.record_deals([deal])

        linter = DealLinter()
        flagged = linter.audit_and_queue_deals(self.db, flyer_id=1001)
        self.assertEqual(len(flagged), 1)
        self.assertEqual(flagged[0].issue_type, "unrealistic_unit_price")

        # Verify queued and quarantined
        queue_items = self.db.get_review_queue(status="pending")
        self.assertEqual(len(queue_items), 1)
        self.assertEqual(queue_items[0]["issue_type"], "unrealistic_unit_price")
        self.assertEqual(queue_items[0]["is_quarantined"], 1)


if __name__ == "__main__":
    unittest.main()
