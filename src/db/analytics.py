"""
Time-series pricing queries, commodity unit price baselines, and deal price updates.
"""

import re
import sqlite3
from typing import Optional, List, Dict, Any, Tuple

_RE_CONTAINER_AFTER_UNIT = re.compile(
    r"\b((?:\d+(?:\.\d+)?|\.\d+)\s*(?:lb|lbs|pound|pounds|oz|fl\s*oz|ct|count|gal|gallon|qt|quart|pt|pint))\s+(?:bags?|pkg|packages?|containers?|boxes?)\b",
    re.I,
)
_RE_TRAILING_BAG = re.compile(r"\s+bag\b", re.I)
_RE_PACKAGING_MAY_VARY = re.compile(r"\(packaging may vary\)", re.I)
_RE_DASH_UNIT_TAIL = re.compile(r"\s+-\s+\d+(?:\.\d+)?\s*(?:fl\.?\s*oz\.?|oz\.?|lb\.?|ct\.?)\b.*", re.I)
_RE_DASH_EACH_TAIL = re.compile(r"\s+-\s+Each\b.*", re.I)
_RE_PACK_COUNT = re.compile(r"(?<![\d\.])(\d+)\s*(?:ct|pk|pack|count|roll|rolls|can|cans|bottle|bottles)\b", re.I)
_RE_MULTIOZ = re.compile(r"(?<![\d\.])(\d+)\s*-\s*(\d+(?:\.\d+)?)\s*oz\b", re.I)
_RE_WEIGHT_TIER = re.compile(r"(?<![\d\.])(\d+(?:\.\d+)?)\s*(?:lb|lbs|pound|pounds)\b", re.I)
_RE_OZ_RANGE = re.compile(r"\b\d+(?:\.\d+)?\s*-\s*\d+(?:\.\d+)?\s*(?:oz|ounce)\.?\b", re.I)
_RE_SINGLE_OZ = re.compile(r"\b\d+(?:\.\d+)?\s*(?:fl\.?\s*oz\.?|oz|ounce)\.?\b", re.I)
_RE_PACK_TOKEN = re.compile(r"(?<![\d\.])\d+\s*(?:ct|pk|pack|count|roll|rolls)\.?\b", re.I)
_RE_MULTIOZ_TOKEN = re.compile(r"(?<![\d\.])\d+\s*-\s*\d+(?:\.\d+)?\s*oz\.?\b", re.I)
_RE_WEIGHT_TOKEN = re.compile(r"(?<![\d\.])\d+(?:\.\d+)?\s*(?:lb|lbs|pound|pounds)\.?\b", re.I)
_RE_STORE_BRAND_PREFIX = re.compile(
    r"^(?:Signature SELECT|Signature Farms|Our Brand|Giant Brand|Giant|USDA Produce)\s+(?:Fresh\s+)?",
    re.I,
)
_RE_PILLSBURY_CRESCENT = re.compile(r"\bPillsbury\s+Crescents?\b(?!\s+(?:Rolls?|Dough|Dinner))", re.I)


class AnalyticsMixin:
    """Methods for historical price analytics and price updates."""

    def _get_connection(self) -> sqlite3.Connection:
        raise NotImplementedError

    def get_product_price_history(
        self, product_id: int, trusted_only: bool = False, merchant: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Fetch time-series price history for a given product."""
        query = """
            SELECT 
                d.id as deal_id, d.advertised_price, d.unit_price, d.page_number, d.is_front_page,
                d.promo_type, d.promo_detail, d.qualifying_qty, d.base_price, d.coupon_discount,
                d.is_trusted, d.source_type, d.recorded_at, f.valid_from, f.valid_to, f.flyer_id, f.merchant, f.postal_code,
                COALESCE(d.unit_size, p.unit_size) as unit_size,
                COALESCE(d.unit_type, p.unit_type) as unit_type,
                p.category, p.last_shelf_price, p.upc
            FROM deal_observations d
            JOIN products p ON d.product_id = p.product_id
            JOIN flyer_runs f ON d.flyer_id = f.flyer_id
            WHERE d.product_id = ?
              AND COALESCE(d.is_quarantined, 0) = 0
        """
        params: List[Any] = [product_id]
        if trusted_only:
            query += " AND d.is_trusted = 1"
        if merchant:
            query += " AND f.merchant LIKE ?"
            params.append(f"%{merchant}%")
        query += " ORDER BY f.valid_from ASC"

        with self._get_connection() as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(r) for r in rows]

    def get_flyer_product_histories(self, flyer_id: int) -> Dict[int, List[Dict[str, Any]]]:
        """Batch fetch historical deal observations for all products appearing in a circular flyer."""
        query = """
            SELECT 
                d.id as deal_id, d.advertised_price, d.unit_price, d.page_number, d.is_front_page,
                d.promo_type, d.promo_detail, d.qualifying_qty, d.base_price, d.coupon_discount,
                d.is_trusted, d.source_type, d.recorded_at, f.valid_from, f.valid_to, f.flyer_id, f.merchant, f.postal_code,
                COALESCE(d.unit_size, p.unit_size) as unit_size,
                COALESCE(d.unit_type, p.unit_type) as unit_type,
                p.category, p.last_shelf_price, p.upc, d.product_id
            FROM deal_observations d
            JOIN products p ON d.product_id = p.product_id
            JOIN flyer_runs f ON d.flyer_id = f.flyer_id
            WHERE d.product_id IN (SELECT DISTINCT product_id FROM deal_observations WHERE flyer_id = ?)
              AND COALESCE(d.is_quarantined, 0) = 0
            ORDER BY f.valid_from ASC
        """
        result: Dict[int, List[Dict[str, Any]]] = {}
        with self._get_connection() as conn:
            rows = conn.execute(query, (flyer_id,)).fetchall()
            for r in rows:
                pid = r["product_id"]
                if pid not in result:
                    result[pid] = []
                result[pid].append(dict(r))
        return result

    def get_commodity_unit_price_history(
        self, category: str, unit_type: Optional[str] = None, trusted_only: bool = False
    ) -> List[Dict[str, Any]]:
        """Fetch historical unit price observations across all brands for a commodity category."""
        query = """
            SELECT 
                d.id as deal_id, d.advertised_price,
                COALESCE(d.unit_price, CASE WHEN COALESCE(d.unit_size, p.unit_size) > 0 THEN ROUND(d.advertised_price / COALESCE(d.unit_size, p.unit_size), 4) ELSE NULL END) as unit_price,
                d.page_number, d.is_front_page,
                d.promo_type, d.is_trusted, d.source_type, d.recorded_at, f.valid_from, f.valid_to, f.flyer_id,
                p.product_id, p.canonical_name, p.brand, p.category,
                COALESCE(d.unit_size, p.unit_size) as unit_size,
                COALESCE(d.unit_type, p.unit_type) as unit_type
            FROM deal_observations d
            JOIN products p ON d.product_id = p.product_id
            JOIN flyer_runs f ON d.flyer_id = f.flyer_id
            WHERE (p.category = ? COLLATE NOCASE OR (p.category IS NULL AND (
                p.canonical_name LIKE ? 
                OR p.canonical_name LIKE ? 
                OR p.canonical_name LIKE ?
                OR p.canonical_name = ?
            )))
              AND (d.unit_price IS NOT NULL OR (d.advertised_price IS NOT NULL AND COALESCE(d.unit_size, p.unit_size) > 0))
              AND d.advertised_price IS NOT NULL
              AND COALESCE(d.is_quarantined, 0) = 0
        """
        params: List[Any] = [category, f"% {category} %", f"% {category}", f"{category} %", category]
        if unit_type:
            query += " AND COALESCE(d.unit_type, p.unit_type) = ?"
            params.append(unit_type)
        if trusted_only:
            query += " AND d.is_trusted = 1"
        query += " ORDER BY unit_price ASC, f.valid_from DESC"

        with self._get_connection() as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(r) for r in rows]

    def update_deal_price(
        self,
        deal_id: int,
        advertised_price: float,
        unit_price: Optional[float] = None,
        base_price: Optional[float] = None,
    ) -> bool:
        """Update calculated effective advertised price and unit price for an observation."""
        with self._get_connection() as conn:
            cur = conn.execute(
                """
                UPDATE deal_observations
                SET advertised_price = ?,
                    unit_price = COALESCE(?, unit_price),
                    base_price = COALESCE(?, base_price)
                WHERE id = ?
                """,
                (advertised_price, unit_price, base_price, deal_id),
            )
            return cur.rowcount > 0

    def get_ad_title_price_history(
        self,
        ad_title: str,
        target_flyer_id: Optional[int] = None,
        current_valid_from: Optional[str] = None,
        merchant: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Fetch historical observations matching a parent circular ad title or canonical product name."""
        query = """
            SELECT 
                d.id as deal_id, d.advertised_price, d.unit_price, d.page_number, d.is_front_page,
                d.promo_type, d.promo_detail, d.qualifying_qty, d.base_price, d.coupon_discount,
                d.is_trusted, d.source_type, d.recorded_at, f.valid_from, f.valid_to, f.flyer_id, f.merchant, f.postal_code,
                COALESCE(d.unit_size, p.unit_size) as unit_size,
                COALESCE(d.unit_type, p.unit_type) as unit_type,
                p.category, p.last_shelf_price, p.upc
            FROM deal_observations d
            JOIN products p ON d.product_id = p.product_id
            JOIN flyer_runs f ON d.flyer_id = f.flyer_id
            WHERE (d.ad_title = ? OR p.canonical_name = ?)
              AND d.advertised_price IS NOT NULL
              AND COALESCE(d.is_quarantined, 0) = 0
        """
        params: List[Any] = [ad_title, ad_title]
        if target_flyer_id is not None:
            query += " AND d.flyer_id != ?"
            params.append(target_flyer_id)
        if current_valid_from:
            query += " AND substr(f.valid_from, 1, 10) < ?"
            params.append(current_valid_from)
        if merchant:
            query += " AND f.merchant LIKE ?"
            params.append(f"%{merchant}%")
        query += " ORDER BY f.valid_from ASC"

        with self._get_connection() as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(r) for r in rows]

    def get_group_price_history(
        self,
        deal_record: Dict[str, Any],
        target_flyer_id: Optional[int] = None,
        current_valid_from: Optional[str] = None,
        merchant: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Fetch historical observations sharing the same canonical product group key."""
        target_key, _ = self._compute_history_group_key(deal_record)
        placeholder_names = {
            "assorted products",
            "assorted product",
            "assorted varieties",
            "select varieties",
            "selected varieties",
            "mix or match",
        }
        if not target_key or target_key.lower() in placeholder_names:
            return []

        brand = (deal_record.get("brand") or "").strip()
        category = (deal_record.get("category") or "").strip()
        where_parts = ["d.advertised_price IS NOT NULL"]
        params: List[Any] = []
        if target_flyer_id is not None:
            where_parts.append("d.flyer_id != ?")
            params.append(target_flyer_id)
        if current_valid_from:
            where_parts.append("substr(f.valid_from, 1, 10) < ?")
            params.append(current_valid_from)
        if merchant:
            where_parts.append("f.merchant LIKE ?")
            params.append(f"%{merchant}%")

        filter_clauses = []
        if brand:
            filter_clauses.append("p.brand LIKE ?")
            params.append(f"%{brand}%")
        if category:
            filter_clauses.append("p.category LIKE ?")
            params.append(f"%{category}%")

        if filter_clauses:
            where_parts.append(f"({' OR '.join(filter_clauses)})")

        where_parts.append("COALESCE(d.is_quarantined, 0) = 0")
        where_sql = " AND ".join(where_parts)
        query = f"""
            SELECT 
                d.id as deal_id, d.advertised_price, d.unit_price, d.page_number, d.is_front_page,
                d.promo_type, d.promo_detail, d.qualifying_qty, d.base_price, d.coupon_discount,
                d.is_trusted, d.source_type, d.recorded_at, f.valid_from, f.valid_to, f.flyer_id, f.merchant, f.postal_code,
                COALESCE(d.unit_size, p.unit_size) as unit_size,
                COALESCE(d.unit_type, p.unit_type) as unit_type,
                p.category, p.last_shelf_price, p.upc, d.product_id,
                p.canonical_name, p.brand, d.ad_title
            FROM deal_observations d
            JOIN products p ON d.product_id = p.product_id
            JOIN flyer_runs f ON d.flyer_id = f.flyer_id
            WHERE {where_sql}
            ORDER BY f.valid_from ASC
        """
        with self._get_connection() as conn:
            rows = conn.execute(query, params).fetchall()

        matched = []
        for r in rows:
            gk, _ = self._compute_history_group_key(dict(r))
            if gk == target_key:
                matched.append(dict(r))
        return matched

    def get_flyer_group_histories(
        self,
        target_flyer_id: int,
        current_valid_from: Optional[str] = None,
        merchant: Optional[str] = None,
    ) -> Dict[str, List[Dict[str, Any]]]:
        """Batch-load all historical observations grouped by canonical history group key in a single query."""
        grouped, _ = self.get_flyer_batch_histories(
            target_flyer_id,
            current_valid_from=current_valid_from,
            merchant=merchant,
        )
        return grouped

    def get_flyer_batch_histories(
        self,
        target_flyer_id: int,
        current_valid_from: Optional[str] = None,
        merchant: Optional[str] = None,
    ) -> Tuple[Dict[str, List[Dict[str, Any]]], Dict[str, List[Dict[str, Any]]]]:
        """Batch-load historical observations indexed by both group key and ad_title/canonical_name in one query."""
        where_parts = [
            "d.advertised_price IS NOT NULL",
            "d.flyer_id != ?",
            "COALESCE(d.is_quarantined, 0) = 0",
        ]
        params: List[Any] = [target_flyer_id]
        if current_valid_from:
            where_parts.append("substr(f.valid_from, 1, 10) < ?")
            params.append(current_valid_from)
        if merchant:
            where_parts.append("f.merchant LIKE ?")
            params.append(f"%{merchant}%")

        where_sql = " AND ".join(where_parts)
        query = f"""
            SELECT 
                d.id as deal_id, d.advertised_price, d.unit_price, d.page_number, d.is_front_page,
                d.promo_type, d.promo_detail, d.qualifying_qty, d.base_price, d.coupon_discount,
                d.is_trusted, d.source_type, d.recorded_at, f.valid_from, f.valid_to, f.flyer_id, f.merchant, f.postal_code,
                COALESCE(d.unit_size, p.unit_size) as unit_size,
                COALESCE(d.unit_type, p.unit_type) as unit_type,
                p.category, p.last_shelf_price, p.upc, d.product_id,
                p.canonical_name, p.brand, d.ad_title
            FROM deal_observations d
            JOIN products p ON d.product_id = p.product_id
            JOIN flyer_runs f ON d.flyer_id = f.flyer_id
            WHERE {where_sql}
            ORDER BY f.valid_from ASC
        """
        with self._get_connection() as conn:
            rows = conn.execute(query, params).fetchall()

        grouped: Dict[str, List[Dict[str, Any]]] = {}
        by_ad_title: Dict[str, List[Dict[str, Any]]] = {}
        for r in rows:
            r_dict = dict(r)
            gk, _ = self._compute_history_group_key(r_dict)
            if gk:
                grouped.setdefault(gk.lower(), []).append(r_dict)
            at = (r_dict.get("ad_title") or "").strip().lower()
            cn = (r_dict.get("canonical_name") or "").strip().lower()
            if at:
                by_ad_title.setdefault(at, []).append(r_dict)
            if cn and cn != at:
                by_ad_title.setdefault(cn, []).append(r_dict)
        return grouped, by_ad_title

    def get_flyer_category_unit_prices(
        self,
        target_flyer_id: int,
        current_valid_from: Optional[str] = None,
        category_unit_keys: Optional[set] = None,
    ) -> Dict[Tuple[str, str], List[Dict[str, Any]]]:
        """Batch-load historical unit prices keyed by (category.lower(), unit_type.lower()) in one query."""
        query = """
            SELECT
                COALESCE(d.unit_price, CASE WHEN COALESCE(d.unit_size, p.unit_size) > 0 THEN ROUND(d.advertised_price / COALESCE(d.unit_size, p.unit_size), 4) ELSE NULL END) as unit_price,
                f.valid_from, f.flyer_id, p.category,
                COALESCE(d.unit_type, p.unit_type) as unit_type,
                p.canonical_name
            FROM deal_observations d
            JOIN products p ON d.product_id = p.product_id
            JOIN flyer_runs f ON d.flyer_id = f.flyer_id
            WHERE COALESCE(d.unit_type, p.unit_type) IS NOT NULL
              AND (d.unit_price IS NOT NULL OR (d.advertised_price IS NOT NULL AND COALESCE(d.unit_size, p.unit_size) > 0))
              AND d.advertised_price IS NOT NULL
              AND COALESCE(d.is_quarantined, 0) = 0
        """
        with self._get_connection() as conn:
            rows = conn.execute(query).fetchall()

        cat_cache: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
        null_cat_rows: List[Tuple[str, str, float]] = []
        for r in rows:
            if r["flyer_id"] == target_flyer_id:
                continue
            if current_valid_from and (r["valid_from"] or "")[:10] >= current_valid_from:
                continue
            up = r["unit_price"]
            if up is None:
                continue
            cat = r["category"]
            ut = r["unit_type"].lower()
            if cat is not None:
                cat_cache.setdefault((cat.lower(), ut), []).append({"unit_price": up})
            else:
                null_cat_rows.append((ut, (r["canonical_name"] or "").lower(), up))

        if category_unit_keys:
            for ck in category_unit_keys:
                cat_l, ut_l = ck
                cat_cache.setdefault(ck, [])
                if null_cat_rows:
                    p1, p2, p3 = f" {cat_l} ", f" {cat_l}", f"{cat_l} "
                    for r_ut, r_cn, r_up in null_cat_rows:
                        if r_ut == ut_l and (
                            p1 in r_cn or r_cn.endswith(p2) or r_cn.startswith(p3) or r_cn == cat_l
                        ):
                            cat_cache[ck].append({"unit_price": r_up})

        return cat_cache

    @staticmethod
    def _compute_history_group_key(r: Dict[str, Any]) -> Tuple[str, str]:
        """
        Compute a general canonical history grouping key and display title for an observation.
        Collapses minor ounce-range variations, pack-size representations (e.g. '6 ct' vs '6-2.4 oz'),
        and synonymous product representations into a single unified timeline.
        """
        import re
        raw_name = (r.get("canonical_name") or "").strip()
        brand = (r.get("brand") or "").strip()
        ad_title = (r.get("ad_title") or "").strip()
        unit_size = r.get("unit_size")
        unit_type = (r.get("unit_type") or "").lower()

        placeholder_names = {
            "assorted products",
            "assorted product",
            "assorted varieties",
            "select varieties",
            "selected varieties",
            "mix or match",
        }

        # Prefer ad_title if provided and not a placeholder, unless ad_title is just a generic fragment
        if ad_title and ad_title.lower() not in placeholder_names:
            name = ad_title
        elif raw_name.lower() in placeholder_names:
            name = (r.get("raw_title") or "").strip()
        else:
            name = raw_name

        # Strip packaging container nouns right after unit tokens (e.g. "5 lb Bag" -> "5 lb", "16 oz bag" -> "16 oz")
        name = _RE_CONTAINER_AFTER_UNIT.sub(r"\1", name)
        # Strip trailing packaging nouns and Albertsons app boilerplate
        name = _RE_TRAILING_BAG.sub("", name)
        name = _RE_PACKAGING_MAY_VARY.sub("", name)
        name = _RE_DASH_UNIT_TAIL.sub("", name)
        name = _RE_DASH_EACH_TAIL.sub("", name)

        # 2. Extract Multi-Pack Count (ct / pk / pack)
        # Pattern A: e.g. "6 ct", "10 pk", "12 pack", "18 ct", but NOT decimals like "1.69" or "2.40"
        pack_count = None
        m_pack = _RE_PACK_COUNT.search(name)
        if m_pack:
            pack_count = int(m_pack.group(1))
        else:
            # Pattern B: Supermarket N-count of M-oz format: "6-2.4 oz", "12-12 oz", "24-12 oz"
            # Distinguish from hyphenated ounce ranges like "6-8 oz", "8-16.3 oz" (where n1 < n2)
            m_multioz = _RE_MULTIOZ.search(name)
            if m_multioz:
                n1 = int(m_multioz.group(1))
                n2_str = m_multioz.group(2)
                if n1 >= float(n2_str):
                    pack_count = n1
            elif unit_type in ("ct", "pk", "roll") and unit_size and unit_size > 1:
                pack_count = int(unit_size)
            elif ad_title and raw_name:
                m_canon_p = _RE_PACK_COUNT.search(raw_name)
                if m_canon_p:
                    pack_count = int(m_canon_p.group(1))

        # 3. Extract Weight Tier (lb / lbs / pound) for produce & groceries
        weight_tier = None
        m_weight = _RE_WEIGHT_TIER.search(name)
        if m_weight:
            w_val = float(m_weight.group(1))
            if w_val > 1:
                w_str = f"{int(w_val)}" if w_val.is_integer() else f"{w_val}"
                weight_tier = f"{w_str} lb"
        elif unit_type in ("lb", "lbs", "pound") and unit_size and unit_size > 1:
            w_str = f"{int(unit_size)}" if isinstance(unit_size, (int, float)) and float(unit_size).is_integer() else f"{unit_size}"
            weight_tier = f"{w_str} lb"
        elif ad_title and raw_name:
            m_canon_w = _RE_WEIGHT_TIER.search(raw_name)
            if m_canon_w:
                w_val = float(m_canon_w.group(1))
                if w_val > 1:
                    w_str = f"{int(w_val)}" if w_val.is_integer() else f"{w_val}"
                    weight_tier = f"{w_str} lb"

        # 4. Standardize base product line (strip minor ounce ranges & pack/weight tokens)
        # Remove ounce range (e.g. "1.69-2.40 oz", "12-16 oz", "4-6 oz", "8.9-10.8 oz")
        base = _RE_OZ_RANGE.sub("", name)
        # Remove single ounce specs (e.g. "2.045 oz", "2.4 oz", "14.4 oz.", "16 oz.", "16 Fl. Oz.")
        # But preserve standard container nouns like "Pint", "Quart", "Half Gallon", "Gallon"
        base = _RE_SINGLE_OZ.sub("", base)
        # Remove pack tokens from base (e.g. "6 ct", "10 pk", "6-2.4 oz")
        base = _RE_PACK_TOKEN.sub("", base)
        base = _RE_MULTIOZ_TOKEN.sub("", base)
        # Remove weight tokens from base (e.g. "5 lb", "10 lb", "3 lbs")
        base = _RE_WEIGHT_TOKEN.sub("", base)

        # Clean whitespace and trailing punctuation
        base = " ".join(base.split()).strip(" ,.-")
        base = _RE_PILLSBURY_CRESCENT.sub("Pillsbury Crescent Rolls", base)

        # 5. Formulate canonical pack/weight tier
        if pack_count and pack_count > 1:
            tier_suffix = f"{pack_count} ct"
        elif weight_tier:
            tier_suffix = weight_tier
        else:
            tier_suffix = ""

        key_base = _RE_STORE_BRAND_PREFIX.sub("", base).strip() or base
        display_title = f"{base} {tier_suffix}".strip() if tier_suffix else base
        group_key = f"{key_base.lower()}_{tier_suffix.lower()}".strip("_")
        return group_key, display_title

    def get_grouped_price_history(
        self,
        query: str,
        merchant: Optional[str] = None,
        trusted_only: bool = False,
    ) -> List[Dict[str, Any]]:
        """Fetch historical price timeline aggregated by canonical ad/product groups."""
        tokens = query.strip().split()
        where_clauses = [
            "(p.canonical_name || ' ' || COALESCE(p.brand, '') || ' ' || COALESCE(p.category, '') || ' ' || COALESCE(d.ad_title, '')) LIKE ?"
            for _ in tokens
        ]
        where_clauses.append("COALESCE(d.is_quarantined, 0) = 0")
        where_sql = " AND ".join(where_clauses) if where_clauses else "1=1"
        params: List[Any] = [f"%{tok}%" for tok in tokens]

        query_sql = f"""
            SELECT 
                d.id as deal_id, d.advertised_price, d.unit_price, d.page_number, d.is_front_page,
                d.promo_type, d.promo_detail, d.qualifying_qty, d.base_price, d.coupon_discount,
                d.ad_title, d.is_trusted, d.source_type, d.recorded_at,
                p.product_id, p.canonical_name, p.brand, p.category,
                COALESCE(d.unit_size, p.unit_size) as unit_size,
                COALESCE(d.unit_type, p.unit_type) as unit_type,
                f.flyer_id, f.valid_from, f.valid_to, f.merchant, f.postal_code
            FROM deal_observations d
            JOIN products p ON d.product_id = p.product_id
            JOIN flyer_runs f ON d.flyer_id = f.flyer_id
            WHERE {where_sql}
        """
        if merchant:
            query_sql += " AND f.merchant LIKE ?"
            params.append(f"%{merchant}%")
        if trusted_only:
            query_sql += " AND d.is_trusted = 1"

        query_sql += " ORDER BY f.valid_from ASC, d.advertised_price ASC"

        with self._get_connection() as conn:
            rows = [dict(r) for r in conn.execute(query_sql, params).fetchall()]

        # Generic placeholder names to avoid lumping into an "Assorted Varieties" group
        placeholder_names = {
            "assorted products",
            "assorted product",
            "assorted varieties",
            "select varieties",
            "selected varieties",
            "mix or match",
        }

        # Group observations by general canonical history key and title
        groups: Dict[str, Dict[str, Any]] = {}
        for r in rows:
            key, group_title = self._compute_history_group_key(r)
            if key not in groups:
                groups[key] = {
                    "title": group_title,
                    "brands": set(),
                    "categories": set(),
                    "runs_map": {},
                }

            g = groups[key]
            if r.get("brand"):
                g["brands"].add(r["brand"])
            if r.get("category"):
                g["categories"].add(r["category"])

            run_key = (
                r["flyer_id"],
                (r.get("valid_from") or "")[:10],
                (r.get("valid_to") or "")[:10],
                r.get("merchant"),
            )
            if run_key not in g["runs_map"]:
                g["runs_map"][run_key] = []
            g["runs_map"][run_key].append(r)

        result: List[Dict[str, Any]] = []
        for key, g in sorted(groups.items(), key=lambda x: x[1]["title"].lower()):
            runs_list = []
            for run_key, obs_list in sorted(g["runs_map"].items(), key=lambda x: x[0][1]):
                fid, v_from, v_to, merch = run_key
                prices = [o["advertised_price"] for o in obs_list if o.get("advertised_price") is not None]
                unit_prices = []
                for o in obs_list:
                    if o.get("unit_price") is not None:
                        unit_prices.append(o["unit_price"])
                    elif o.get("advertised_price") is not None and o.get("unit_size") and o["unit_size"] > 0:
                        unit_prices.append(round(o["advertised_price"] / o["unit_size"], 4))
                unit_types = [o["unit_type"] for o in obs_list if o.get("unit_type")]
                promos = [o["promo_detail"] for o in obs_list if o.get("promo_detail")]
                pages = sorted(list(set(o.get("page_number") for o in obs_list if o.get("page_number"))))
                unique_varieties = sorted(list(set(o["canonical_name"] for o in obs_list)))

                runs_list.append({
                    "flyer_id": fid,
                    "valid_from": v_from,
                    "valid_to": v_to,
                    "merchant": merch,
                    "min_price": min(prices) if prices else None,
                    "max_price": max(prices) if prices else None,
                    "min_unit_price": min(unit_prices) if unit_prices else None,
                    "max_unit_price": max(unit_prices) if unit_prices else None,
                    "unit_type": unit_types[0] if unit_types else None,
                    "is_front_page": any(o.get("is_front_page") for o in obs_list),
                    "pages": pages,
                    "promo_detail": promos[0] if promos else None,
                    "is_trusted": all(o.get("is_trusted", 1) for o in obs_list),
                    "is_doorbuster": any(o.get("promo_type") in ("doorbuster", "outlier") for o in obs_list),
                    "varieties": unique_varieties,
                    "observations": obs_list,
                })

            result.append({
                "title": g["title"],
                "brands": sorted(list(g["brands"])),
                "categories": sorted(list(g["categories"])),
                "runs": runs_list,
            })

        return result

