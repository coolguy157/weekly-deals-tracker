"""
Flyer runs, deal observation storage, trust flags, and re-normalization workflows.
"""

import sqlite3
from typing import Optional, List, Dict, Any, Tuple
from ..fetcher import FlyerMetadata, FlyerItem
from ..normalizer import NormalizedDeal
from ..normalizer.vocabulary import TOM_THUMB_STORE_BRANDS, GIANT_STORE_BRANDS
from ..stores import resolve_metro_area


class FlyersMixin:
    """Methods for managing flyer runs, raw deal observations, and trust lifecycle."""

    def _get_connection(self) -> sqlite3.Connection:
        raise NotImplementedError

    def upsert_flyer_run(
        self,
        metadata: FlyerMetadata,
        is_trusted: bool = True,
        source_type: str = "flipp_api",
        store_slug: Optional[str] = None,
        metro_area: Optional[str] = None,
    ) -> None:
        """Insert or replace a weekly ad circular batch."""
        resolved_metro = metro_area or resolve_metro_area(
            postal_code=metadata.postal_code,
            merchant=metadata.merchant,
        )
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO flyer_runs (
                    flyer_id, postal_code, merchant, store_slug, metro_area,
                    name, valid_from, valid_to, is_trusted, source_type
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(flyer_id) DO UPDATE SET
                    store_slug = COALESCE(excluded.store_slug, flyer_runs.store_slug),
                    metro_area = COALESCE(excluded.metro_area, flyer_runs.metro_area),
                    valid_from = excluded.valid_from,
                    valid_to = excluded.valid_to,
                    is_trusted = excluded.is_trusted,
                    source_type = excluded.source_type,
                    scraped_at = CURRENT_TIMESTAMP
                """,
                (
                    metadata.id,
                    metadata.postal_code,
                    metadata.merchant,
                    store_slug,
                    resolved_metro,
                    metadata.name,
                    metadata.valid_from,
                    metadata.valid_to,
                    1 if is_trusted else 0,
                    source_type,
                ),
            )

    def mark_flyer_trust(self, flyer_id: int, is_trusted: bool, source_type: Optional[str] = None) -> None:
        """Update the trust status for a specific flyer and all its deals."""
        with self._get_connection() as conn:
            params_flyer = [1 if is_trusted else 0]
            params_obs = [1 if is_trusted else 0]
            query_flyer = "UPDATE flyer_runs SET is_trusted = ?"
            query_obs = "UPDATE deal_observations SET is_trusted = ?"

            if source_type:
                query_flyer += ", source_type = ?"
                query_obs += ", source_type = ?"
                params_flyer.append(source_type)
                params_obs.append(source_type)

            query_flyer += " WHERE flyer_id = ?"
            query_obs += " WHERE flyer_id = ?"
            params_flyer.append(flyer_id)
            params_obs.append(flyer_id)

            conn.execute(query_flyer, params_flyer)
            conn.execute(query_obs, params_obs)

    def mark_all_past_deals_trust(self, is_trusted: bool, except_flyer_ids: Optional[List[int]] = None) -> int:
        """Mark past circulars/deals as untrusted or trusted."""
        except_ids = except_flyer_ids or []
        placeholders = ",".join("?" * len(except_ids)) if except_ids else ""
        where_clause = f" WHERE flyer_id NOT IN ({placeholders})" if except_ids else ""

        with self._get_connection() as conn:
            conn.execute(
                f"UPDATE flyer_runs SET is_trusted = ?{where_clause}",
                [1 if is_trusted else 0] + except_ids,
            )
            cur = conn.execute(
                f"UPDATE deal_observations SET is_trusted = ?{where_clause}",
                [1 if is_trusted else 0] + except_ids,
            )
            return cur.rowcount

    def delete_flyer(self, flyer_id: int) -> Tuple[int, int]:
        """Delete a flyer run and all associated deal observations. Also cleans up orphaned products."""
        with self._get_connection() as conn:
            obs_cur = conn.execute("DELETE FROM deal_observations WHERE flyer_id = ?", (flyer_id,))
            deleted_obs = obs_cur.rowcount
            flyer_cur = conn.execute("DELETE FROM flyer_runs WHERE flyer_id = ?", (flyer_id,))
            deleted_flyers = flyer_cur.rowcount
            conn.execute("""
                DELETE FROM products
                WHERE product_id NOT IN (SELECT DISTINCT product_id FROM deal_observations)
            """)
            return deleted_flyers, deleted_obs

    def purge_overlapping_untrusted_flyers(
        self, merchant: str, valid_from: str, valid_to: str, keep_flyer_id: Optional[int] = None
    ) -> List[int]:
        """
        Find and delete any untrusted/backfill flyers for the same merchant whose dates overlap
        with the given date range, superseded by a live/trusted flyer.
        """
        v_from = (valid_from or "")[:10]
        v_to = (valid_to or "")[:10]
        with self._get_connection() as conn:
            rows = conn.execute(
                """
                SELECT flyer_id, valid_from, valid_to, is_trusted, source_type
                FROM flyer_runs
                WHERE merchant LIKE ? AND is_trusted = 0
                """,
                (f"%{merchant}%",),
            ).fetchall()

            to_delete = []
            for r in rows:
                if keep_flyer_id and r["flyer_id"] == keep_flyer_id:
                    continue
                r_from = (r["valid_from"] or "")[:10]
                r_to = (r["valid_to"] or "")[:10]
                if not (r_to < v_from or r_from > v_to):
                    to_delete.append(r["flyer_id"])

            for fid in to_delete:
                conn.execute("DELETE FROM deal_observations WHERE flyer_id = ?", (fid,))
                conn.execute("DELETE FROM flyer_runs WHERE flyer_id = ?", (fid,))

            if to_delete:
                conn.execute("""
                    DELETE FROM products
                    WHERE product_id NOT IN (SELECT DISTINCT product_id FROM deal_observations)
                """)

            return to_delete

    def purge_empty_flyers(self, merchant: Optional[str] = None) -> List[int]:
        """Find and delete any flyer_runs that have 0 deal_observations."""
        with self._get_connection() as conn:
            query = """
                SELECT f.flyer_id
                FROM flyer_runs f
                LEFT JOIN deal_observations d ON f.flyer_id = d.flyer_id
                WHERE 1=1
            """
            params: List[Any] = []
            if merchant:
                query += " AND f.merchant LIKE ?"
                params.append(f"%{merchant}%")
            query += " GROUP BY f.flyer_id HAVING COUNT(d.id) = 0"
            rows = conn.execute(query, tuple(params)).fetchall()
            to_delete = [r["flyer_id"] for r in rows]
            for fid in to_delete:
                conn.execute("DELETE FROM flyer_runs WHERE flyer_id = ?", (fid,))
            return to_delete

    def _upsert_deal_observation(
        self,
        conn: sqlite3.Connection,
        deal: NormalizedDeal,
        promo_type: Optional[str] = None,
        is_trusted: Optional[bool] = None,
        source_type: Optional[str] = None,
        recorded_at: Optional[str] = None,
    ) -> bool:
        """Helper to get/create product entity and upsert a single deal observation."""
        product_id = self.get_or_create_product(
            canonical_name=deal.canonical_name,
            brand=deal.brand,
            unit_size=deal.unit_size,
            unit_type=deal.unit_type,
            category=getattr(deal, "category", None),
            conn=conn,
        )
        cur = conn.execute(
            """
            INSERT OR REPLACE INTO deal_observations
            (flyer_id, product_id, raw_deal_id, page_number, is_front_page,
             advertised_price, unit_price, unit_size, unit_type, promo_type, promo_detail, qualifying_qty,
             base_price, coupon_discount, ad_title, raw_title, image_url,
             is_trusted, source_type, recorded_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, COALESCE(?, CURRENT_TIMESTAMP))
            """,
            (
                deal.flyer_id,
                product_id,
                deal.raw_deal_id,
                deal.page_number,
                1 if deal.is_front_page else 0,
                deal.advertised_price,
                deal.unit_price,
                deal.unit_size,
                deal.unit_type,
                promo_type if promo_type is not None else getattr(deal, "promo_type", "standard"),
                getattr(deal, "promo_detail", None),
                getattr(deal, "qualifying_qty", 1),
                getattr(deal, "base_price", None),
                getattr(deal, "coupon_discount", None),
                getattr(deal, "ad_title", None),
                deal.raw_title,
                deal.image_url,
                (1 if is_trusted else 0) if is_trusted is not None else (1 if getattr(deal, "is_trusted", True) else 0),
                source_type if source_type is not None else getattr(deal, "source_type", "flipp_api"),
                recorded_at,
            ),
        )
        return cur.rowcount > 0

    def record_deals(self, deals: List[NormalizedDeal], conn: Optional[sqlite3.Connection] = None) -> int:
        """Persist normalized deal observations in a single transaction."""
        def _execute(c: sqlite3.Connection) -> int:
            inserted_count = 0
            for deal in deals:
                if self._upsert_deal_observation(c, deal):
                    inserted_count += 1
            return inserted_count

        if conn is not None:
            return _execute(conn)
        with self._get_connection() as c:
            return _execute(c)

    def get_latest_flyer_id(self, merchant: Optional[str] = None) -> Optional[int]:
        """Return the flyer_id of the most recent circular recorded."""
        with self._get_connection() as conn:
            if merchant:
                row = conn.execute(
                    """
                    SELECT f.flyer_id FROM flyer_runs f
                    LEFT JOIN deal_observations d ON f.flyer_id = d.flyer_id
                    WHERE f.merchant LIKE ?
                    GROUP BY f.flyer_id
                    ORDER BY (COUNT(d.id) > 0) DESC, substr(f.valid_from, 1, 10) DESC, f.scraped_at DESC
                    LIMIT 1
                    """,
                    (f"%{merchant}%",),
                ).fetchone()
            else:
                row = conn.execute(
                    """
                    SELECT f.flyer_id FROM flyer_runs f
                    LEFT JOIN deal_observations d ON f.flyer_id = d.flyer_id
                    GROUP BY f.flyer_id
                    ORDER BY (COUNT(d.id) > 0) DESC, substr(f.valid_from, 1, 10) DESC, f.scraped_at DESC
                    LIMIT 1
                    """,
                ).fetchone()
            return row["flyer_id"] if row else None

    def get_deals_for_flyer(
        self,
        flyer_id: int,
        front_page_only: bool = False,
        trusted_only: bool = False,
        include_quarantined: bool = False,
    ) -> List[Dict[str, Any]]:
        """Fetch all deals for a given circular run."""
        query = """
            SELECT 
                d.id, d.flyer_id, d.product_id, d.raw_deal_id, d.page_number, d.is_front_page,
                d.advertised_price, d.unit_price, d.promo_type, d.promo_detail, d.qualifying_qty,
                d.base_price, d.coupon_discount, d.ad_title, d.raw_title, d.image_url, d.is_trusted,
                d.source_type, d.is_quarantined, d.quarantine_reason, d.recorded_at,
                p.canonical_name, p.brand, p.category,
                COALESCE(d.unit_size, p.unit_size) as unit_size,
                COALESCE(d.unit_type, p.unit_type) as unit_type,
                p.last_shelf_price, p.upc,
                f.valid_from, f.valid_to, f.merchant, f.postal_code
            FROM deal_observations d
            JOIN products p ON d.product_id = p.product_id
            JOIN flyer_runs f ON d.flyer_id = f.flyer_id
            WHERE d.flyer_id = ?
        """
        params: List[Any] = [flyer_id]
        if front_page_only:
            query += " AND d.is_front_page = 1"
        if trusted_only:
            query += " AND d.is_trusted = 1"
        if not include_quarantined:
            query += " AND COALESCE(d.is_quarantined, 0) = 0"
        query += " ORDER BY d.page_number ASC, d.advertised_price ASC"

        with self._get_connection() as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(r) for r in rows]

    def mark_deal_doorbuster(self, deal_id: int, is_doorbuster: bool = True) -> bool:
        """Mark a specific deal observation as a doorbuster / outlier promo."""
        promo = "doorbuster" if is_doorbuster else "standard"
        with self._get_connection() as conn:
            cur = conn.execute(
                "UPDATE deal_observations SET promo_type = ? WHERE id = ?",
                (promo, deal_id),
            )
            return cur.rowcount > 0

    def mark_flyer_doorbuster(self, flyer_id: int, is_doorbuster: bool = True) -> int:
        """Mark all deals in a circular flyer as doorbusters."""
        promo = "doorbuster" if is_doorbuster else "standard"
        with self._get_connection() as conn:
            cur = conn.execute(
                "UPDATE deal_observations SET promo_type = ? WHERE flyer_id = ?",
                (promo, flyer_id),
            )
            return cur.rowcount

    def renormalize_all_deals(self, normalizer=None) -> Tuple[int, int, int]:
        """
        Disaggregate all compound deals across circular history, link to canonical product entities,
        and remove obsolete/orphaned compound records.
        Returns: (disaggregated_observations_count, new_observations_count, deleted_orphaned_products_count)
        """
        if normalizer is None:
            from ..normalizer import ProductNormalizer
            normalizer = ProductNormalizer()

        with self._get_connection() as conn:
            rows = conn.execute("""
                SELECT d.id as obs_id, d.flyer_id, d.raw_deal_id, d.page_number, d.is_front_page,
                       d.advertised_price, d.unit_price, d.promo_type, d.raw_title, d.image_url, d.is_trusted, d.source_type,
                       d.recorded_at, p.product_id, p.canonical_name, p.brand, p.category, f.merchant
                FROM deal_observations d
                JOIN products p ON d.product_id = p.product_id
                LEFT JOIN flyer_runs f ON d.flyer_id = f.flyer_id
            """).fetchall()

            disaggregated_obs = 0
            new_obs_total = 0
            processed_raw_deals = set()

            for r in rows:
                deal_key = (r["flyer_id"], r["raw_deal_id"])
                if deal_key in processed_raw_deals:
                    continue

                from ..stores import is_albertsons_banner, is_giant_banner

                item_brand = r["brand"]
                if is_albertsons_banner(r["merchant"]):
                    if item_brand in GIANT_STORE_BRANDS:
                        item_brand = None
                elif is_giant_banner(r["merchant"]):
                    if item_brand in TOM_THUMB_STORE_BRANDS:
                        item_brand = None

                item = FlyerItem(
                    id=r["raw_deal_id"],
                    flyer_id=r["flyer_id"],
                    name=r["raw_title"],
                    price=r["advertised_price"],
                    original_price=None,
                    pre_price_text=None,
                    post_price_text=None,
                    description=None,
                    brand=item_brand,
                    page_number=r["page_number"],
                    is_front_page=bool(r["is_front_page"]),
                    cutout_image_url=r["image_url"],
                    clean_image_url=None,
                )
                deals = normalizer.disaggregate_and_normalize(item)

                if len(deals) > 1:
                    disaggregated_obs += 1
                    new_obs_total += len(deals)
                    processed_raw_deals.add(deal_key)

                    # Remove old observations for this compound flyer item
                    conn.execute(
                        "DELETE FROM deal_observations WHERE flyer_id = ? AND raw_deal_id = ?",
                        deal_key,
                    )

                    # Insert disaggregated single-item deals
                    for deal in deals:
                        self._upsert_deal_observation(
                            conn=conn,
                            deal=deal,
                            promo_type=r["promo_type"],
                            is_trusted=bool(r["is_trusted"]),
                            source_type=r["source_type"],
                            recorded_at=r["recorded_at"],
                        )
                elif len(deals) == 1 and (deals[0].canonical_name != r["canonical_name"] or deals[0].brand != r["brand"] or deals[0].unit_price != r["unit_price"] or deals[0].category != r["category"]):
                    disaggregated_obs += 1
                    new_obs_total += 1

                    # Remove old observation
                    conn.execute("DELETE FROM deal_observations WHERE id = ?", (r["obs_id"],))

                    self._upsert_deal_observation(
                        conn=conn,
                        deal=deals[0],
                        promo_type=r["promo_type"],
                        is_trusted=bool(r["is_trusted"]),
                        source_type=r["source_type"],
                        recorded_at=r["recorded_at"],
                    )

            # Delete orphaned compound products
            del_cur = conn.execute("""
                DELETE FROM products
                WHERE product_id NOT IN (SELECT DISTINCT product_id FROM deal_observations)
            """)
            deleted_orphans = del_cur.rowcount

            return disaggregated_obs, new_obs_total, deleted_orphans

    def get_flyer_info(self, flyer_id: int) -> Optional[Dict[str, Any]]:
        """Fetch basic metadata for a flyer run by ID."""
        with self._get_connection() as conn:
            row = conn.execute(
                """
                SELECT flyer_id, postal_code, merchant, name, valid_from, valid_to, scraped_at
                FROM flyer_runs
                WHERE flyer_id = ?
                """,
                (flyer_id,),
            ).fetchone()
            return dict(row) if row else None

    def get_latest_flyer_summary(self, merchant: str) -> Optional[Dict[str, Any]]:
        """Fetch the most recent flyer run and deal count matching a merchant name."""
        with self._get_connection() as conn:
            row = conn.execute(
                """
                SELECT f.flyer_id, f.valid_from, f.valid_to, f.source_type, COUNT(d.id) as deal_count
                FROM flyer_runs f
                LEFT JOIN deal_observations d ON f.flyer_id = d.flyer_id
                WHERE f.merchant LIKE ?
                GROUP BY f.flyer_id
                ORDER BY substr(f.valid_from, 1, 10) DESC,
                         deal_count DESC,
                         CASE WHEN f.source_type = 'giant_grid_api' THEN 1 ELSE 0 END DESC,
                         f.flyer_id DESC
                LIMIT 1
                """,
                (f"%{merchant}%",),
            ).fetchone()
            return dict(row) if row else None

    def get_historical_shelf_price(self, product_id: int, canonical_name: Optional[str] = None) -> Optional[float]:
        """Look up the most recent positive base or advertised price for a product or canonical name."""
        with self._get_connection() as conn:
            row = conn.execute(
                """
                SELECT COALESCE(base_price, advertised_price) as hist_price
                FROM deal_observations
                WHERE product_id = ? AND (base_price > 0 OR advertised_price > 0)
                ORDER BY id DESC LIMIT 1
                """,
                (product_id,),
            ).fetchone()
            if row and row["hist_price"]:
                return float(row["hist_price"])
            if canonical_name:
                row_c = conn.execute(
                    """
                    SELECT COALESCE(d2.base_price, d2.advertised_price) as hist_price
                    FROM deal_observations d2
                    JOIN products p2 ON d2.product_id = p2.product_id
                    WHERE p2.canonical_name = ? AND (d2.base_price > 0 OR d2.advertised_price > 0)
                    ORDER BY d2.id DESC LIMIT 1
                    """,
                    (canonical_name,),
                ).fetchone()
                if row_c and row_c["hist_price"]:
                    return float(row_c["hist_price"])
        return None

    def get_products_with_deals_for_lint(self) -> List[Any]:
        """Fetch all products joined with their deal observations for linting."""
        with self._get_connection() as conn:
            return conn.execute(
                """
                SELECT p.product_id, p.canonical_name, p.brand, p.category, p.unit_size, p.unit_type,
                       d.id, d.flyer_id, d.advertised_price, d.unit_price, d.raw_title
                FROM products p
                LEFT JOIN deal_observations d ON p.product_id = d.product_id
                ORDER BY p.product_id
                """
            ).fetchall()

    def get_deals_for_audit(self, flyer_id: Optional[int] = None) -> List[Any]:
        """Fetch deal observations joined with product metadata for quarantine auditing."""
        with self._get_connection() as conn:
            query = """
                SELECT p.product_id, p.canonical_name, p.brand, p.category, p.unit_size, p.unit_type,
                       d.id as deal_id, d.flyer_id, d.advertised_price, d.unit_price, d.raw_title
                FROM deal_observations d
                JOIN products p ON d.product_id = p.product_id
                WHERE 1=1
            """
            params: List[Any] = []
            if flyer_id is not None:
                query += " AND d.flyer_id = ?"
                params.append(flyer_id)
            return conn.execute(query, params).fetchall()

    def update_deal_promo_by_title(
        self,
        flyer_id: int,
        target_title: str,
        qualifying_qty: int,
        promo_type: str,
        promo_detail: str,
    ) -> int:
        """Update matching deal_observations promo metadata for a flyer by fuzzy title match."""
        with self._get_connection() as conn:
            cur = conn.execute(
                """
                UPDATE deal_observations
                SET qualifying_qty = ?, promo_type = ?, promo_detail = ?
                WHERE flyer_id = ? AND (
                    lower(raw_title) = lower(?)
                    OR lower(?) LIKE '%' || lower(raw_title) || '%'
                    OR lower(raw_title) LIKE '%' || lower(?) || '%'
                )
                """,
                (qualifying_qty, promo_type, promo_detail, flyer_id, target_title, target_title, target_title),
            )
            conn.commit()
            return cur.rowcount

    def get_unresolved_split_raw_titles(self, flyer_id: int) -> set:
        """Return lowercased raw_titles that split into multiple products without promo details."""
        with self._get_connection() as conn:
            rows = conn.execute(
                """
                SELECT lower(raw_title) FROM deal_observations
                WHERE flyer_id = ? AND qualifying_qty = 1 AND promo_detail IS NULL
                GROUP BY raw_title
                HAVING count(DISTINCT product_id) > 1
                """,
                (flyer_id,),
            ).fetchall()
            return {row[0].strip() for row in rows if row[0]}

    def purge_unpriced_and_generic_observations(
        self,
        flyer_id: int,
        target_title: str,
        purge_generic: bool = False,
    ) -> int:
        """Remove unpriced parent umbrella observations matching target_title, and optionally generic placeholders."""
        from ..normalizer.cleaner import is_generic_placeholder

        removed = 0
        with self._get_connection() as conn:
            cur = conn.execute(
                """
                DELETE FROM deal_observations
                WHERE flyer_id = ? AND (advertised_price IS NULL OR advertised_price = 0)
                  AND (lower(raw_title) = lower(?) OR lower(?) LIKE '%' || lower(raw_title) || '%')
                """,
                (flyer_id, target_title, target_title),
            )
            removed += cur.rowcount
            if purge_generic:
                prod_rows = conn.execute(
                    """
                    SELECT DISTINCT p.product_id, p.canonical_name
                    FROM products p
                    JOIN deal_observations d ON d.product_id = p.product_id
                    WHERE d.flyer_id = ?
                    """,
                    (flyer_id,),
                ).fetchall()
                generic_pids = [
                    (flyer_id, r[0])
                    for r in prod_rows
                    if is_generic_placeholder(r[1])
                ]
                if generic_pids:
                    cur = conn.executemany(
                        "DELETE FROM deal_observations WHERE flyer_id = ? AND product_id = ?",
                        generic_pids,
                    )
                    removed += cur.rowcount
            conn.commit()
        return removed

    def backfill_meal_deal_promo_types(self, pattern: Any, promo_type_value: str) -> tuple:
        """Backfill deal_observations rows matching the canonical MEAL_DEAL_PATTERN."""
        with self._get_connection() as conn:
            rows = conn.execute(
                "SELECT id, promo_type, promo_detail, raw_title, ad_title FROM deal_observations"
            ).fetchall()
            to_update = []
            for r in rows:
                ptype = (r[1] or "").strip().lower()
                if ptype == promo_type_value:
                    continue
                blob = " ".join(str(v or "") for v in (r[2], r[3], r[4]))
                if pattern.search(blob):
                    to_update.append((promo_type_value, r[0]))
            if to_update:
                conn.executemany(
                    "UPDATE deal_observations SET promo_type = ? WHERE id = ?",
                    to_update,
                )
                conn.commit()
            return len(rows), len(to_update)
