"""
Review queue and quarantine workflows for anomalous deal observations.
"""

import sqlite3
from typing import Optional, List, Dict, Any


class QueueMixin:
    """Methods for staging, inspecting, approving, dismissing, and fixing anomalous deals."""

    def _get_connection(self) -> sqlite3.Connection:
        raise NotImplementedError

    def queue_deal(
        self,
        deal_id: int,
        flyer_id: int,
        product_id: int,
        issue_type: str,
        severity: str = "error",
        reason: str = "",
        suggested_action: Optional[str] = None,
        quarantine: bool = True,
    ) -> int:
        """Insert or update a deal anomaly in the review queue and optionally quarantine it."""
        with self._get_connection() as conn:
            cur = conn.execute(
                """
                INSERT INTO deal_review_queue
                (deal_id, flyer_id, product_id, issue_type, severity, reason, suggested_action, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'pending')
                ON CONFLICT(deal_id, issue_type) DO UPDATE SET
                    severity = excluded.severity,
                    reason = excluded.reason,
                    suggested_action = excluded.suggested_action,
                    status = 'pending',
                    resolved_at = NULL,
                    resolution_notes = NULL
                """,
                (deal_id, flyer_id, product_id, issue_type, severity, reason, suggested_action),
            )
            review_id = cur.lastrowid

            if quarantine:
                conn.execute(
                    """
                    UPDATE deal_observations
                    SET is_quarantined = 1,
                        quarantine_reason = ?
                    WHERE id = ?
                    """,
                    (reason, deal_id),
                )
            return review_id

    def get_review_queue(
        self, status: Optional[str] = "pending", flyer_id: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """Fetch review queue items matching status filter and optional flyer filter."""
        query = """
            SELECT 
                q.review_id, q.deal_id, q.flyer_id, q.product_id,
                q.issue_type, q.severity, q.reason, q.suggested_action,
                q.status, q.flagged_at, q.resolved_at, q.resolution_notes,
                d.advertised_price, d.unit_price, d.promo_type, d.promo_detail,
                d.page_number, d.is_front_page, d.raw_title, d.ad_title,
                d.is_quarantined, d.quarantine_reason,
                p.canonical_name, p.brand, p.category,
                COALESCE(d.unit_size, p.unit_size) as unit_size,
                COALESCE(d.unit_type, p.unit_type) as unit_type,
                f.merchant, f.valid_from, f.valid_to
            FROM deal_review_queue q
            JOIN deal_observations d ON q.deal_id = d.id
            JOIN products p ON q.product_id = p.product_id
            JOIN flyer_runs f ON q.flyer_id = f.flyer_id
            WHERE 1=1
        """
        params: List[Any] = []
        if status and status.lower() != "all":
            query += " AND q.status = ?"
            params.append(status.lower())
        if flyer_id is not None:
            query += " AND q.flyer_id = ?"
            params.append(flyer_id)

        query += " ORDER BY q.flagged_at DESC, q.review_id DESC"

        with self._get_connection() as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(r) for r in rows]

    def get_review_item(self, identifier: int) -> Optional[Dict[str, Any]]:
        """Fetch a specific review item by review_id or deal_id."""
        query = """
            SELECT 
                q.review_id, q.deal_id, q.flyer_id, q.product_id,
                q.issue_type, q.severity, q.reason, q.suggested_action,
                q.status, q.flagged_at, q.resolved_at, q.resolution_notes,
                d.advertised_price, d.unit_price, d.promo_type, d.promo_detail,
                d.page_number, d.is_front_page, d.raw_title, d.ad_title,
                d.is_quarantined, d.quarantine_reason,
                p.canonical_name, p.brand, p.category,
                COALESCE(d.unit_size, p.unit_size) as unit_size,
                COALESCE(d.unit_type, p.unit_type) as unit_type,
                f.merchant, f.valid_from, f.valid_to
            FROM deal_review_queue q
            JOIN deal_observations d ON q.deal_id = d.id
            JOIN products p ON q.product_id = p.product_id
            JOIN flyer_runs f ON q.flyer_id = f.flyer_id
            WHERE q.review_id = ? OR q.deal_id = ?
            LIMIT 1
        """
        with self._get_connection() as conn:
            row = conn.execute(query, (identifier, identifier)).fetchone()
            return dict(row) if row else None

    def approve_deal(self, identifier: int, notes: Optional[str] = None) -> bool:
        """Approve a flagged deal, clearing its quarantine status so it enters active feeds."""
        item = self.get_review_item(identifier)
        if not item:
            return False

        deal_id = item["deal_id"]
        with self._get_connection() as conn:
            conn.execute(
                """
                UPDATE deal_review_queue
                SET status = 'approved',
                    resolved_at = CURRENT_TIMESTAMP,
                    resolution_notes = ?
                WHERE deal_id = ?
                """,
                (notes or "Approved manually as valid deal", deal_id),
            )
            conn.execute(
                """
                UPDATE deal_observations
                SET is_quarantined = 0,
                    quarantine_reason = NULL
                WHERE id = ?
                """,
                (deal_id,),
            )
            return True

    def dismiss_deal(self, identifier: int, notes: Optional[str] = None) -> bool:
        """Dismiss a flagged deal as invalid or bad data, keeping it quarantined and untrusted."""
        item = self.get_review_item(identifier)
        if not item:
            return False

        deal_id = item["deal_id"]
        with self._get_connection() as conn:
            conn.execute(
                """
                UPDATE deal_review_queue
                SET status = 'dismissed',
                    resolved_at = CURRENT_TIMESTAMP,
                    resolution_notes = ?
                WHERE deal_id = ?
                """,
                (notes or "Dismissed manually as invalid/junk deal", deal_id),
            )
            conn.execute(
                """
                UPDATE deal_observations
                SET is_quarantined = 1,
                    is_trusted = 0,
                    quarantine_reason = ?
                WHERE id = ?
                """,
                (notes or "Dismissed anomaly", deal_id),
            )
            return True

    def fix_deal(
        self,
        identifier: int,
        advertised_price: Optional[float] = None,
        unit_price: Optional[float] = None,
        unit_size: Optional[float] = None,
        unit_type: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> bool:
        """Apply manual price/unit correction to a deal and release it from quarantine."""
        item = self.get_review_item(identifier)
        if not item:
            return False

        deal_id = item["deal_id"]
        product_id = item["product_id"]

        with self._get_connection() as conn:
            if unit_size is not None or unit_type is not None:
                conn.execute(
                    """
                    UPDATE products
                    SET unit_size = COALESCE(?, unit_size),
                        unit_type = COALESCE(?, unit_type)
                    WHERE product_id = ?
                    """,
                    (unit_size, unit_type, product_id),
                )

            # If unit_price wasn't explicitly given but price & unit_size exist, recalculate
            new_adv = advertised_price if advertised_price is not None else item.get("advertised_price")
            eff_size = unit_size if unit_size is not None else item.get("unit_size")
            calc_unit_price = unit_price
            if calc_unit_price is None and new_adv is not None and eff_size and eff_size > 0:
                calc_unit_price = round(new_adv / eff_size, 4)

            conn.execute(
                """
                UPDATE deal_observations
                SET advertised_price = COALESCE(?, advertised_price),
                    unit_price = COALESCE(?, unit_price),
                    unit_size = COALESCE(?, unit_size),
                    unit_type = COALESCE(?, unit_type),
                    is_quarantined = 0,
                    quarantine_reason = NULL
                WHERE id = ?
                """,
                (advertised_price, calc_unit_price, unit_size, unit_type, deal_id),
            )

            conn.execute(
                """
                UPDATE deal_review_queue
                SET status = 'fixed',
                    resolved_at = CURRENT_TIMESTAMP,
                    resolution_notes = ?
                WHERE deal_id = ?
                """,
                (notes or "Manually fixed and released from quarantine", deal_id),
            )
            return True

    def count_pending_review_deals(self, flyer_id: Optional[int] = None) -> int:
        """Return the count of pending items in the review queue."""
        import contextlib

        query = "SELECT COUNT(*) as cnt FROM deal_review_queue WHERE status = 'pending'"
        params: List[Any] = []
        if flyer_id is not None:
            query += " AND flyer_id = ?"
            params.append(flyer_id)

        conn = self._get_connection()
        if getattr(self, "is_memory", False):
            row = conn.execute(query, params).fetchone()
            return row["cnt"] if row else 0
        with contextlib.closing(conn):
            row = conn.execute(query, params).fetchone()
            return row["cnt"] if row else 0
