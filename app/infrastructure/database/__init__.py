"""Conexión y transacciones SQLite para los adaptadores de persistencia."""

from app.infrastructure.database.connection import open_sqlite_connection
from app.infrastructure.database.unit_of_work import SQLiteUnitOfWork

__all__ = ["SQLiteUnitOfWork", "open_sqlite_connection"]
