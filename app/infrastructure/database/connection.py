"""Funciones pequeñas para abrir conexiones SQLite configuradas."""

from pathlib import Path
import sqlite3


def open_sqlite_connection(
    database_path: str | Path,
    *,
    timeout: float = 5.0,
) -> sqlite3.Connection:
    """Abre una conexión; no crea tablas ni modifica el esquema.

    ``database_path`` también puede ser ``":memory:"`` para una base temporal
    que vive solo mientras esta conexión permanece abierta.
    """
    connection = sqlite3.connect(str(database_path), timeout=timeout)
    connection.row_factory = sqlite3.Row

    # SQLite desactiva las claves foráneas por conexión si no se habilitan aquí.
    connection.execute("PRAGMA foreign_keys = ON")
    return connection
