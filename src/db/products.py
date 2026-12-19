"""
Product entity management, shelf price tracking, and product search queries.
"""

import re
import sqlite3
from typing import Optional, List, Dict, Any

SIZE_SUFFIX_PATTERN = re.compile(
    r"\s+((?:\d+(?:\.\d+)?|\.\d+)(?:\s*-\s*(?:\d+(?:\.\d+)?|\.\d+))?\s*(?:oz|fl\s*oz|lb|lbs|pound|ct|count|pk|pack|gal|gallon|pt|pint|qt|quart|liter|ltr|l|ml)(?:\s+(?:cans?|bottles?|skinless|bags?|pkg|packages?|boxes?|containers?))?)$",
    re.IGNORECASE,
)


class ProductsMixin:
    """Methods for managing canonical products and regular shelf prices."""

    def _get_connection(self) -> sqlite3.Connection:
        raise NotImplementedError

    def get_or_create_product(
        self,
        canonical_name: str,
        brand: Optional[str] = None,
        unit_size: Optional[float] = None,
        unit_type: Optional[str] = None,
        category: Optional[str] = None,
        conn: Optional[sqlite3.Connection] = None,
    ) -> int:
        """Fetch existing product_id or insert new canonical product record."""
        def _execute(c: sqlite3.Connection) -> int:
            cur = c.execute(
                "SELECT product_id FROM products WHERE canonical_name = ?",
                (canonical_name,),
            )
            row = cur.fetchone()
            if row:
                if unit_size is not None or unit_type is not None or brand is not None or category is not None:
                    c.execute(
                        """
                        UPDATE products
                        SET brand = COALESCE(?, brand),
                            unit_size = COALESCE(?, unit_size),
                            unit_type = COALESCE(?, unit_type),
                            category = COALESCE(?, category)
                        WHERE product_id = ?
                        """,
                        (brand, unit_size, unit_type, category, row[0] if isinstance(row, tuple) else row["product_id"]),
                    )
                return row[0] if isinstance(row, tuple) else row["product_id"]

            # If this is a newly parsed sized product (e.g. 'Maruchan Ramen Soup 3 oz'),
            # check if an unsized parent product exists (e.g. 'Maruchan Ramen Soup')
            # and give the parent the newly parsed size and canonical name.
            if unit_size is not None:
                m = SIZE_SUFFIX_PATTERN.search(canonical_name)
                if m:
                    base_name = canonical_name[:m.start()].strip()
                    if base_name:
                        cur = c.execute(
                            "SELECT product_id, brand, category FROM products WHERE LOWER(canonical_name) = LOWER(?) AND unit_size IS NULL",
                            (base_name,),
                        )
                        parent = cur.fetchone()
                        if parent:
                            parent_id = parent[0] if isinstance(parent, tuple) else parent["product_id"]
                            parent_brand = parent[1] if isinstance(parent, tuple) else parent["brand"]
                            p_brand = (parent_brand or "").strip().lower()
                            c_brand = (brand or "").strip().lower()
                            if not p_brand or not c_brand or p_brand == c_brand:
                                c.execute(
                                    """
                                    UPDATE products
                                    SET canonical_name = ?,
                                        brand = COALESCE(?, brand),
                                        unit_size = ?,
                                        unit_type = ?,
                                        category = COALESCE(?, category)
                                    WHERE product_id = ?
                                    """,
                                    (canonical_name, brand, unit_size, unit_type, category, parent_id),
                                )
                                return parent_id

            cur = c.execute(
                """
                INSERT INTO products (canonical_name, brand, unit_size, unit_type, category)
                VALUES (?, ?, ?, ?, ?)
                """,
                (canonical_name, brand, unit_size, unit_type, category),
            )
            return cur.lastrowid

        if conn is not None:
            return _execute(conn)
        with self._get_connection() as c:
            return _execute(c)

    def merge_unsized_products(self, conn: Optional[sqlite3.Connection] = None) -> int:
        """
        Merge pass to unify unsized parent products with their 1-to-1 sized child products.
        Re-points deal_observations to the parent product, updates parent with unit size,
        and removes redundant child product records.
        """
        def _execute(c: sqlite3.Connection) -> int:
            from collections import defaultdict

            cur = c.execute("SELECT product_id, canonical_name, brand, category FROM products WHERE unit_size IS NULL")
            rows = cur.fetchall()
            unsized_products = {
                (r[1] if isinstance(r, tuple) else r["canonical_name"]).strip().lower(): r
                for r in rows
            }

            cur = c.execute(
                "SELECT product_id, canonical_name, brand, unit_size, unit_type, category FROM products WHERE unit_size IS NOT NULL"
            )
            sized_products = cur.fetchall()

            sized_by_base = defaultdict(list)
            for sp in sized_products:
                cname = sp[1] if isinstance(sp, tuple) else sp["canonical_name"]
                cname = cname.strip()
                m = SIZE_SUFFIX_PATTERN.search(cname)
                if m:
                    base = cname[:m.start()].strip().lower()
                    if base in unsized_products:
                        sized_by_base[base].append(sp)

            merged_count = 0
            for base, s_list in sized_by_base.items():
                if len(s_list) == 1:
                    parent = unsized_products[base]
                    child = s_list[0]
                    p_id = parent[0] if isinstance(parent, tuple) else parent["product_id"]
                    p_brand = (parent[2] if isinstance(parent, tuple) else parent["brand"]) or ""
                    c_id = child[0] if isinstance(child, tuple) else child["product_id"]
                    c_brand = (child[2] if isinstance(child, tuple) else child["brand"]) or ""
                    c_name = child[1] if isinstance(child, tuple) else child["canonical_name"]
                    c_size = child[3] if isinstance(child, tuple) else child["unit_size"]
                    c_type = child[4] if isinstance(child, tuple) else child["unit_type"]
                    c_cat = child[5] if isinstance(child, tuple) else child["category"]

                    p_b_str = p_brand.strip().lower()
                    c_b_str = c_brand.strip().lower()
                    if not p_b_str or not c_b_str or p_b_str == c_b_str:
                        # Re-point observations to parent
                        c.execute("UPDATE deal_observations SET product_id = ? WHERE product_id = ?", (p_id, c_id))

                        # Delete child first to free unique canonical_name
                        c.execute("DELETE FROM products WHERE product_id = ?", (c_id,))

                        # Update parent with sized details
                        c.execute(
                            """
                            UPDATE products
                            SET canonical_name = ?,
                                brand = COALESCE(?, brand),
                                unit_size = ?,
                                unit_type = ?,
                                category = COALESCE(?, category)
                            WHERE product_id = ?
                            """,
                            (c_name, c_brand, c_size, c_type, c_cat, p_id),
                        )
                        merged_count += 1

            merged_count += self.consolidate_packaging_variants(conn=c)
            merged_count += self.consolidate_synonymous_canonical_products(conn=c)
            return merged_count

        if conn is not None:
            return _execute(conn)
        with self._get_connection() as c:
            return _execute(c)

    def consolidate_packaging_variants(self, conn: Optional[sqlite3.Connection] = None) -> int:
        """
        Consolidate products with redundant packaging words after unit tokens (e.g. '5 lb Bag' vs '5 lb').
        Re-points deal observations and removes duplicate product entities.
        """
        def _execute(c: sqlite3.Connection) -> int:
            container_pat = re.compile(
                r"\b((?:\d+(?:\.\d+)?|\.\d+)\s*(?:lb|lbs|pound|pounds|oz|fl\s*oz|ct|count|gal|gallon|qt|quart|pt|pint))\s+(?:bags?|pkg|packages?|containers?|boxes?)\b",
                re.IGNORECASE,
            )
            cur = c.execute("SELECT product_id, canonical_name, brand, unit_size, unit_type, category FROM products")
            products = cur.fetchall()

            consolidated = 0
            for p in products:
                p_id = p[0] if isinstance(p, tuple) else p["product_id"]
                cname = p[1] if isinstance(p, tuple) else p["canonical_name"]
                normalized = " ".join(container_pat.sub(r"\1", cname).split()).strip()
                if normalized != cname:
                    # Check if target normalized product already exists
                    cur_match = c.execute(
                        "SELECT product_id FROM products WHERE LOWER(canonical_name) = LOWER(?) AND product_id != ?",
                        (normalized, p_id),
                    )
                    target = cur_match.fetchone()
                    if target:
                        target_id = target[0] if isinstance(target, tuple) else target["product_id"]
                        c.execute("UPDATE deal_observations SET product_id = ? WHERE product_id = ?", (target_id, p_id))
                        c.execute("DELETE FROM products WHERE product_id = ?", (p_id,))
                        consolidated += 1
                    else:
                        c.execute("UPDATE products SET canonical_name = ? WHERE product_id = ?", (normalized, p_id))
                        consolidated += 1
            return consolidated

        if conn is not None:
            return _execute(conn)
        with self._get_connection() as c:
            return _execute(c)

    def consolidate_synonymous_canonical_products(self, conn: Optional[sqlite3.Connection] = None) -> int:
        """
        Consolidate synonymous product entities that describe identical standard items
        (e.g., 'Lucerne Cheese 7 oz' -> 'Lucerne Cheese 6-8 oz').
        Re-points deal observations and prunes duplicate product entities.
        """
        def _execute(c: sqlite3.Connection) -> int:
            consolidated = 0
            # Target synonyms: map source canonical name pattern to target canonical name
            synonym_pairs = [
                ("Lucerne Cheese 7 oz", "Lucerne Cheese 6-8 oz"),
                ("Value Corner Milk Gallon", "Value Corner Milk"),
                ("Value Corner Milk Gallon Butter", "Value Corner Milk"),
                ("Corner Challenge Butter", "Challenge Butter"),
            ]
            for src_name, tgt_name in synonym_pairs:
                src_row = c.execute("SELECT product_id FROM products WHERE canonical_name = ?", (src_name,)).fetchone()
                tgt_row = c.execute("SELECT product_id FROM products WHERE canonical_name = ?", (tgt_name,)).fetchone()
                if src_row and tgt_row:
                    src_id = src_row[0] if isinstance(src_row, tuple) else src_row["product_id"]
                    tgt_id = tgt_row[0] if isinstance(tgt_row, tuple) else tgt_row["product_id"]
                    if src_id != tgt_id:
                        c.execute("UPDATE deal_observations SET product_id = ? WHERE product_id = ?", (tgt_id, src_id))
                        c.execute("DELETE FROM products WHERE product_id = ?", (src_id,))
                        consolidated += 1
                elif src_row and not tgt_row:
                    src_id = src_row[0] if isinstance(src_row, tuple) else src_row["product_id"]
                    c.execute("UPDATE products SET canonical_name = ? WHERE product_id = ?", (tgt_name, src_id))
                    consolidated += 1
            return consolidated

        if conn is not None:
            return _execute(conn)
        with self._get_connection() as c:
            return _execute(c)

    def get_product_shelf_price(self, product_id: int) -> Optional[float]:
        """Fetch the cached regular shelf price for a product."""
        with self._get_connection() as conn:
            row = conn.execute("SELECT last_shelf_price FROM products WHERE product_id = ?", (product_id,)).fetchone()
            return row["last_shelf_price"] if row else None

    def update_product_shelf_price(self, product_id: int, price: float) -> bool:
        """Update the cached regular shelf price for a product."""
        with self._get_connection() as conn:
            cur = conn.execute("UPDATE products SET last_shelf_price = ? WHERE product_id = ?", (price, product_id))
            return cur.rowcount > 0

    def upsert_merchant_sku_default(
        self,
        merchant: str,
        product_key: str,
        unit_size: float,
        unit_type: str,
        upc: Optional[str] = None,
        source: str = "app_enrichment",
    ) -> None:
        """Store or refresh a merchant-scoped SKU size learned from app enrichment or manual verification."""
        norm_key = product_key.strip().lower()
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO merchant_sku_defaults (merchant, product_key, unit_size, unit_type, upc, source, verified_at)
                VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(merchant, product_key) DO UPDATE SET
                    unit_size = excluded.unit_size,
                    unit_type = excluded.unit_type,
                    upc = COALESCE(excluded.upc, merchant_sku_defaults.upc),
                    source = excluded.source,
                    verified_at = CURRENT_TIMESTAMP
                """,
                (merchant.strip(), norm_key, float(unit_size), unit_type.strip().lower(), upc, source),
            )

    def get_merchant_sku_default(
        self,
        merchant: str,
        product_key: str,
        max_age_days: int = 45,
    ) -> Optional[Dict[str, Any]]:
        """Look up a fresh cached SKU size for (merchant, product_key); returns None if missing or stale."""
        norm_key = product_key.strip().lower()
        with self._get_connection() as conn:
            row = conn.execute(
                """
                SELECT merchant, product_key, unit_size, unit_type, upc, source, verified_at
                FROM merchant_sku_defaults
                WHERE merchant = ?
                  AND product_key = ?
                  AND verified_at >= datetime('now', ?)
                """,
                (merchant.strip(), norm_key, f"-{int(max_age_days)} days"),
            ).fetchone()
            return dict(row) if row else None

    def search_products(self, query: str, merchant: Optional[str] = None) -> List[Dict[str, Any]]:
        """Search products by canonical name or brand, optionally filtered by merchant."""
        tokens = query.strip().split()
        if not tokens:
            return []
        with self._get_connection() as conn:
            if merchant:
                where_clauses = ["(p.canonical_name || ' ' || COALESCE(p.brand, '')) LIKE ?" for _ in tokens]
                where_sql = " AND ".join(where_clauses)
                params: List[Any] = [f"%{tok}%" for tok in tokens]
                where_sql += " AND f.merchant LIKE ?"
                params.append(f"%{merchant}%")
                query_sql = f"""
                    SELECT DISTINCT p.product_id, p.canonical_name, p.brand, p.unit_size, p.unit_type
                    FROM products p
                    JOIN deal_observations d ON p.product_id = d.product_id
                    JOIN flyer_runs f ON d.flyer_id = f.flyer_id
                    WHERE {where_sql}
                    ORDER BY p.canonical_name ASC
                    LIMIT 50
                """
                rows = conn.execute(query_sql, params).fetchall()
            else:
                where_clauses_no_alias = ["(canonical_name || ' ' || COALESCE(brand, '')) LIKE ?" for _ in tokens]
                where_sql_no_alias = " AND ".join(where_clauses_no_alias)
                params = [f"%{tok}%" for tok in tokens]
                query_sql = f"""
                    SELECT product_id, canonical_name, brand, unit_size, unit_type
                    FROM products
                    WHERE {where_sql_no_alias}
                    ORDER BY canonical_name ASC
                    LIMIT 50
                """
                rows = conn.execute(query_sql, params).fetchall()
            return [dict(r) for r in rows]
