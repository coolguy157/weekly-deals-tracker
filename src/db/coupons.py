"""
Digital coupon storage, coupon clipping status, and matched stacks persistence.
"""

import sqlite3
from typing import Optional, List, Dict, Any


class CouponsMixin:
    """Methods for managing mobile app digital coupons and calculated penny/free stacks."""

    def _get_connection(self) -> sqlite3.Connection:
        raise NotImplementedError

    def upsert_digital_coupon(self, coupon_data: Dict[str, Any]) -> int:
        """Insert or update a scraped mobile app digital coupon."""
        with self._get_connection() as conn:
            cur = conn.execute(
                """
                INSERT INTO app_digital_coupons (
                    coupon_key, title, description, coupon_type,
                    discount_amount, min_spend, category, eligible_brand,
                    is_clipped, valid_to, raw_node_text, account_email,
                    merchant, postal_code, store_slug
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(coupon_key) DO UPDATE SET
                    title = excluded.title,
                    description = excluded.description,
                    coupon_type = excluded.coupon_type,
                    discount_amount = excluded.discount_amount,
                    min_spend = excluded.min_spend,
                    category = excluded.category,
                    eligible_brand = excluded.eligible_brand,
                    is_clipped = excluded.is_clipped,
                    valid_to = excluded.valid_to,
                    raw_node_text = excluded.raw_node_text,
                    account_email = COALESCE(excluded.account_email, app_digital_coupons.account_email),
                    merchant = COALESCE(excluded.merchant, app_digital_coupons.merchant),
                    postal_code = COALESCE(excluded.postal_code, app_digital_coupons.postal_code),
                    store_slug = COALESCE(excluded.store_slug, app_digital_coupons.store_slug),
                    scraped_at = CURRENT_TIMESTAMP
                """,
                (
                    coupon_data.get("coupon_key"),
                    coupon_data.get("title", ""),
                    coupon_data.get("description"),
                    coupon_data.get("coupon_type", "STORE_COUPON"),
                    coupon_data.get("discount_amount", 0.0),
                    coupon_data.get("min_spend", 0.0),
                    coupon_data.get("category"),
                    coupon_data.get("eligible_brand"),
                    1 if coupon_data.get("is_clipped") else 0,
                    coupon_data.get("valid_to"),
                    coupon_data.get("raw_node_text"),
                    coupon_data.get("account_email"),
                    coupon_data.get("merchant"),
                    coupon_data.get("postal_code"),
                    coupon_data.get("store_slug"),
                ),
            )
            return cur.lastrowid

    def get_digital_coupons(
        self,
        coupon_type: Optional[str] = None,
        unclipped_only: bool = False,
        min_discount: Optional[float] = None,
        account_email: Optional[str] = None,
        active_only: bool = True,
        merchant: Optional[str] = None,
        store_slug: Optional[str] = None,
    ) -> List[sqlite3.Row]:
        """Fetch digital coupons with optional filters (excludes expired ISO valid_to rows by default)."""
        query = "SELECT * FROM app_digital_coupons WHERE 1=1"
        params: List[Any] = []

        if active_only:
            query += " AND (valid_to IS NULL OR valid_to = '' OR valid_to >= date('now'))"
        if coupon_type:
            query += " AND coupon_type = ?"
            params.append(coupon_type)
        if unclipped_only:
            query += " AND is_clipped = 0"
        if min_discount is not None:
            query += " AND discount_amount >= ?"
            params.append(min_discount)
        if account_email is not None:
            query += " AND (account_email = ? OR account_email IS NULL)"
            params.append(account_email)
        if merchant:
            query += " AND (merchant LIKE ? OR merchant IS NULL)"
            params.append(f"%{merchant}%")
        if store_slug:
            query += " AND (store_slug = ? OR store_slug IS NULL)"
            params.append(store_slug)

        query += " ORDER BY discount_amount DESC"

        with self._get_connection() as conn:
            return conn.execute(query, params).fetchall()

    def mark_coupon_clipped(self, coupon_key: str, account_email: Optional[str] = None) -> None:
        """Mark a coupon as clipped by coupon_key."""
        query = "UPDATE app_digital_coupons SET is_clipped = 1"
        params: List[Any] = []
        if account_email:
            query += ", account_email = ?"
            params.append(account_email)
        query += " WHERE coupon_key = ?"
        params.append(coupon_key)
        with self._get_connection() as conn:
            conn.execute(query, params)

    def upsert_matched_stack(self, stack_data: Dict[str, Any]) -> int:
        """Record a calculated stack or free item."""
        with self._get_connection() as conn:
            cur = conn.execute(
                """
                INSERT INTO matched_stacks (
                    product_name, category, retail_price, source_type,
                    store_coupon_discount, mfg_coupon_discount,
                    final_out_of_pocket, is_clipped, coupon_references,
                    account_email, merchant, postal_code, store_slug
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    stack_data.get("product_name", ""),
                    stack_data.get("category"),
                    stack_data.get("retail_price", 0.0),
                    stack_data.get("source_type", "FLYER_SALE"),
                    stack_data.get("store_coupon_discount", 0.0),
                    stack_data.get("mfg_coupon_discount", 0.0),
                    stack_data.get("final_out_of_pocket", 0.0),
                    1 if stack_data.get("is_clipped") else 0,
                    stack_data.get("coupon_references", "[]"),
                    stack_data.get("account_email"),
                    stack_data.get("merchant"),
                    stack_data.get("postal_code"),
                    stack_data.get("store_slug"),
                ),
            )
            return cur.lastrowid

    def get_free_deals(
        self,
        max_price: float = 0.00,
        account_email: Optional[str] = None,
        merchant: Optional[str] = None,
        store_slug: Optional[str] = None,
    ) -> List[sqlite3.Row]:
        """Retrieve all calculated free items or penny deals (<= max_price)."""
        query = "SELECT * FROM matched_stacks WHERE final_out_of_pocket <= ?"
        params: List[Any] = [max_price]
        if account_email is not None:
            query += " AND (account_email = ? OR account_email IS NULL)"
            params.append(account_email)
        if merchant:
            query += " AND (merchant LIKE ? OR merchant IS NULL)"
            params.append(f"%{merchant}%")
        if store_slug:
            query += " AND (store_slug = ? OR store_slug IS NULL)"
            params.append(store_slug)
        query += " ORDER BY final_out_of_pocket ASC, retail_price DESC"
        with self._get_connection() as conn:
            return conn.execute(query, params).fetchall()

    def get_all_matched_stacks(self) -> List[sqlite3.Row]:
        """Retrieve all matched stacks."""
        with self._get_connection() as conn:
            return conn.execute(
                "SELECT * FROM matched_stacks ORDER BY final_out_of_pocket ASC"
            ).fetchall()

    def clear_matched_stacks(self) -> None:
        """Clear previous stack calculations."""
        with self._get_connection() as conn:
            conn.execute("DELETE FROM matched_stacks")
