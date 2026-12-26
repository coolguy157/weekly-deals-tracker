"""
Schema definitions, table creations, performance indexes, and database migrations.
"""

import sqlite3

from ..stores import get_default_merchant, resolve_metro_area


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS flyer_runs (
    flyer_id INTEGER PRIMARY KEY,
    postal_code TEXT NOT NULL,
    merchant TEXT NOT NULL DEFAULT 'Tom Thumb',
    store_slug TEXT,
    metro_area TEXT,
    name TEXT NOT NULL,
    valid_from TIMESTAMP NOT NULL,
    valid_to TIMESTAMP NOT NULL,
    is_trusted BOOLEAN DEFAULT 1,
    source_type TEXT DEFAULT 'flipp_api',
    scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS products (
    product_id INTEGER PRIMARY KEY AUTOINCREMENT,
    canonical_name TEXT NOT NULL UNIQUE,
    brand TEXT,
    category TEXT,
    unit_size REAL,
    unit_type TEXT,
    last_shelf_price REAL,
    upc TEXT
);

CREATE TABLE IF NOT EXISTS deal_observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    flyer_id INTEGER NOT NULL REFERENCES flyer_runs(flyer_id),
    product_id INTEGER NOT NULL REFERENCES products(product_id),
    raw_deal_id INTEGER NOT NULL,
    page_number INTEGER NOT NULL,
    is_front_page BOOLEAN DEFAULT 1,
    advertised_price REAL,
    unit_price REAL,
    unit_size REAL,
    unit_type TEXT,
    promo_type TEXT DEFAULT 'standard',
    promo_detail TEXT,
    qualifying_qty INTEGER DEFAULT 1,
    base_price REAL,
    coupon_discount REAL,
    ad_title TEXT,
    raw_title TEXT NOT NULL,
    image_url TEXT,
    is_trusted BOOLEAN DEFAULT 1,
    source_type TEXT DEFAULT 'flipp_api',
    is_quarantined BOOLEAN DEFAULT 0,
    quarantine_reason TEXT,
    recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(flyer_id, product_id, raw_deal_id)
);

CREATE TABLE IF NOT EXISTS deal_review_queue (
    review_id INTEGER PRIMARY KEY AUTOINCREMENT,
    deal_id INTEGER NOT NULL REFERENCES deal_observations(id) ON DELETE CASCADE,
    flyer_id INTEGER NOT NULL REFERENCES flyer_runs(flyer_id) ON DELETE CASCADE,
    product_id INTEGER NOT NULL REFERENCES products(product_id) ON DELETE CASCADE,
    issue_type TEXT NOT NULL,
    severity TEXT NOT NULL DEFAULT 'error',
    reason TEXT NOT NULL,
    suggested_action TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    flagged_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    resolved_at TIMESTAMP,
    resolution_notes TEXT,
    UNIQUE(deal_id, issue_type)
);

CREATE TABLE IF NOT EXISTS app_digital_coupons (
    coupon_id INTEGER PRIMARY KEY AUTOINCREMENT,
    coupon_key TEXT UNIQUE,
    title TEXT NOT NULL,
    description TEXT,
    coupon_type TEXT NOT NULL,
    discount_amount REAL NOT NULL,
    min_spend REAL DEFAULT 0.0,
    category TEXT,
    eligible_brand TEXT,
    is_clipped BOOLEAN DEFAULT 0,
    valid_to TIMESTAMP,
    raw_node_text TEXT,
    account_email TEXT,
    merchant TEXT,
    postal_code TEXT,
    store_slug TEXT,
    scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS matched_stacks (
    stack_id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_name TEXT NOT NULL,
    category TEXT,
    retail_price REAL NOT NULL,
    source_type TEXT NOT NULL,
    store_coupon_discount REAL DEFAULT 0.0,
    mfg_coupon_discount REAL DEFAULT 0.0,
    final_out_of_pocket REAL NOT NULL,
    is_free BOOLEAN GENERATED ALWAYS AS (final_out_of_pocket <= 0.00),
    is_clipped BOOLEAN DEFAULT 0,
    coupon_references TEXT,
    account_email TEXT,
    merchant TEXT,
    postal_code TEXT,
    store_slug TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_obs_product_rec 
    ON deal_observations(product_id, recorded_at);
CREATE INDEX IF NOT EXISTS idx_obs_flyer 
    ON deal_observations(flyer_id);
CREATE INDEX IF NOT EXISTS idx_prod_category
    ON products(category);
CREATE INDEX IF NOT EXISTS idx_coupon_type 
    ON app_digital_coupons(coupon_type);
CREATE INDEX IF NOT EXISTS idx_coupon_cat 
    ON app_digital_coupons(category);
CREATE INDEX IF NOT EXISTS idx_stacks_is_free 
    ON matched_stacks(is_free);
CREATE INDEX IF NOT EXISTS idx_review_status 
    ON deal_review_queue(status);
CREATE INDEX IF NOT EXISTS idx_review_deal 
    ON deal_review_queue(deal_id);

CREATE TABLE IF NOT EXISTS merchant_sku_defaults (
    merchant TEXT NOT NULL,
    product_key TEXT NOT NULL,
    unit_size REAL NOT NULL,
    unit_type TEXT NOT NULL,
    upc TEXT,
    source TEXT NOT NULL DEFAULT 'app_enrichment',
    verified_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (merchant, product_key)
);
"""


def _ensure_columns(conn: sqlite3.Connection, table: str, specs: tuple[tuple[str, str], ...]) -> None:
    """Add any missing columns to an existing SQLite table idempotently."""
    cur = conn.execute(f"PRAGMA table_info({table})")
    existing = {row["name"] for row in cur.fetchall()}
    for col_name, col_def in specs:
        if col_name not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}")


def _backfill_store_scopes(conn: sqlite3.Connection) -> None:
    """Deterministically backfill metro_area on flyer_runs and merchant on legacy coupons/stacks."""
    flyer_rows = conn.execute(
        "SELECT flyer_id, merchant, postal_code FROM flyer_runs WHERE metro_area IS NULL OR metro_area = ''"
    ).fetchall()
    for row in flyer_rows:
        metro = resolve_metro_area(postal_code=row["postal_code"], merchant=row["merchant"])
        if metro:
            conn.execute("UPDATE flyer_runs SET metro_area = ? WHERE flyer_id = ?", (metro, row["flyer_id"]))

    default_merchant = get_default_merchant()
    conn.execute(
        "UPDATE app_digital_coupons SET merchant = ? WHERE merchant IS NULL OR merchant = ''",
        (default_merchant,),
    )
    conn.execute(
        "UPDATE matched_stacks SET merchant = ? WHERE merchant IS NULL OR merchant = ''",
        (default_merchant,),
    )


def apply_migrations(conn: sqlite3.Connection) -> None:
    """Add missing columns dynamically if upgrading an existing database."""
    _ensure_columns(
        conn,
        "flyer_runs",
        (
            ("is_trusted", "BOOLEAN DEFAULT 1"),
            ("source_type", "TEXT DEFAULT 'flipp_api'"),
            ("store_slug", "TEXT"),
            ("metro_area", "TEXT"),
        ),
    )
    _ensure_columns(
        conn,
        "products",
        (
            ("last_shelf_price", "REAL"),
            ("upc", "TEXT"),
        ),
    )
    _ensure_columns(
        conn,
        "deal_observations",
        (
            ("is_trusted", "BOOLEAN DEFAULT 1"),
            ("source_type", "TEXT DEFAULT 'flipp_api'"),
            ("promo_detail", "TEXT"),
            ("qualifying_qty", "INTEGER DEFAULT 1"),
            ("base_price", "REAL"),
            ("coupon_discount", "REAL"),
            ("ad_title", "TEXT"),
            ("is_quarantined", "BOOLEAN DEFAULT 0"),
            ("quarantine_reason", "TEXT"),
            ("unit_size", "REAL"),
            ("unit_type", "TEXT"),
        ),
    )
    _ensure_columns(
        conn,
        "app_digital_coupons",
        (
            ("account_email", "TEXT"),
            ("merchant", "TEXT"),
            ("postal_code", "TEXT"),
            ("store_slug", "TEXT"),
        ),
    )
    _ensure_columns(
        conn,
        "matched_stacks",
        (
            ("account_email", "TEXT"),
            ("merchant", "TEXT"),
            ("postal_code", "TEXT"),
            ("store_slug", "TEXT"),
        ),
    )

    # Ensure deal_review_queue table exists
    conn.execute("""
    CREATE TABLE IF NOT EXISTS deal_review_queue (
        review_id INTEGER PRIMARY KEY AUTOINCREMENT,
        deal_id INTEGER NOT NULL REFERENCES deal_observations(id) ON DELETE CASCADE,
        flyer_id INTEGER NOT NULL REFERENCES flyer_runs(flyer_id) ON DELETE CASCADE,
        product_id INTEGER NOT NULL REFERENCES products(product_id) ON DELETE CASCADE,
        issue_type TEXT NOT NULL,
        severity TEXT NOT NULL DEFAULT 'error',
        reason TEXT NOT NULL,
        suggested_action TEXT,
        status TEXT NOT NULL DEFAULT 'pending',
        flagged_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        resolved_at TIMESTAMP,
        resolution_notes TEXT,
        UNIQUE(deal_id, issue_type)
    )
    """)

    # Ensure performance indexes exist on existing databases
    conn.execute("CREATE INDEX IF NOT EXISTS idx_obs_ad_title ON deal_observations(ad_title)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_prod_category ON products(category)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_review_status ON deal_review_queue(status)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_review_deal ON deal_review_queue(deal_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_flyer_merchant_zip ON flyer_runs(merchant, postal_code)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_flyer_metro ON flyer_runs(metro_area)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_coupon_merchant_type ON app_digital_coupons(merchant, coupon_type)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_stacks_merchant_free ON matched_stacks(merchant, is_free)")

    _backfill_store_scopes(conn)

    # Ensure merchant_sku_defaults table exists for app-enriched merchant-specific SKU sizes
    conn.execute("""
    CREATE TABLE IF NOT EXISTS merchant_sku_defaults (
        merchant TEXT NOT NULL,
        product_key TEXT NOT NULL,
        unit_size REAL NOT NULL,
        unit_type TEXT NOT NULL,
        upc TEXT,
        source TEXT NOT NULL DEFAULT 'app_enrichment',
        verified_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (merchant, product_key)
    )
    """)
