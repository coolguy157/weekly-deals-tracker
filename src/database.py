"""
SQLite storage engine for weekly circulars, product entities, and deal price history.
"""

from .db.connection import DEFAULT_DB_PATH, DealsDatabase

__all__ = ["DEFAULT_DB_PATH", "DealsDatabase"]
