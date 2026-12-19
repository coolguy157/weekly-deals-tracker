"""
Main DealsDatabase engine coordinating connection management, schema initialization, and DAOs.
"""

import sqlite3
from pathlib import Path
from typing import Optional

from .schema import SCHEMA_SQL, apply_migrations
from .flyers import FlyersMixin
from .products import ProductsMixin
from .coupons import CouponsMixin
from .analytics import AnalyticsMixin
from .queue import QueueMixin


DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent.parent.parent / "data" / "deals.db"


class DealsDatabase(FlyersMixin, ProductsMixin, CouponsMixin, AnalyticsMixin, QueueMixin):
    """Manages persistence and queries for circular snapshots and historical pricing."""

    def __init__(self, db_path: Optional[str] = None, read_only: bool = False):
        self.read_only = read_only
        if db_path is None:
            self.db_path = str(DEFAULT_DB_PATH)
            if not self.read_only:
                DEFAULT_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        else:
            self.db_path = str(db_path)
            if not self.read_only and self.db_path != ":memory:":
                Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

        self.is_memory = (self.db_path == ":memory:")
        self._memory_conn = None
        if self.is_memory:
            if self.read_only:
                raise ValueError("Cannot open an in-memory database in read_only mode.")
            self._memory_conn = sqlite3.connect(":memory:")
            self._memory_conn.row_factory = sqlite3.Row
            self._memory_conn.execute("PRAGMA foreign_keys = ON")

        if not self.read_only:
            self.init_schema()

    def _get_connection(self) -> sqlite3.Connection:
        if self.is_memory and self._memory_conn:
            return self._memory_conn
        if self.read_only:
            db_uri = f"{Path(self.db_path).resolve().as_uri()}?mode=ro"
            conn = sqlite3.connect(db_uri, uri=True, timeout=1.0)
            conn.row_factory = sqlite3.Row
            return conn
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 30000")
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def init_schema(self) -> None:
        """Create tables and performance indexes if they don't already exist."""
        with self._get_connection() as conn:
            if not self.is_memory:
                conn.execute("PRAGMA journal_mode = WAL")
            conn.executescript(SCHEMA_SQL)
            self._apply_migrations(conn)

    def _apply_migrations(self, conn: sqlite3.Connection) -> None:
        """Add missing columns dynamically if upgrading an existing database."""
        apply_migrations(conn)
