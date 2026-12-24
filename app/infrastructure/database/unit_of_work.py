"""Unidad de trabajo SQLite compartida por los repositorios de Application."""

from collections.abc import Callable
from pathlib import Path
import sqlite3
from types import TracebackType
from typing import Self

from app.application.ports.analysis_repository import AnalysisRepository
from app.application.ports.customer_repository import CustomerRepository
from app.infrastructure.database.connection import open_sqlite_connection


class SQLiteUnitOfWork:
    """Agrupa los repositorios sobre una conexión y una transacción SQLite.

    Las fábricas se inyectan para que esta clase no dependa de implementaciones
    concretas. Cada fábrica recibe la misma conexión abierta por esta unidad.
    """

    def __init__(
        self,
        database_path: str | Path,
        customer_repository_factory: Callable[[sqlite3.Connection], CustomerRepository],
        analysis_repository_factory: Callable[[sqlite3.Connection], AnalysisRepository],
        *,
        timeout: float = 5.0,
    ) -> None:
        self._database_path = database_path
        self._customer_repository_factory = customer_repository_factory
        self._analysis_repository_factory = analysis_repository_factory
        self._timeout = timeout
        self._connection: sqlite3.Connection | None = None
        self._customers: CustomerRepository | None = None
        self._analyses: AnalysisRepository | None = None

    @property
    def customers(self) -> CustomerRepository:
        """Repositorio de clientes, disponible mientras el contexto está abierto."""
        if self._customers is None:
            raise RuntimeError("Abre el Unit of Work antes de usar customers.")
        return self._customers

    @property
    def analyses(self) -> AnalysisRepository:
        """Repositorio de análisis, disponible mientras el contexto está abierto."""
        if self._analyses is None:
            raise RuntimeError("Abre el Unit of Work antes de usar analyses.")
        return self._analyses

    def __enter__(self) -> Self:
        """Abre la conexión, inicia la transacción y crea ambos repositorios."""
        if self._connection is not None:
            raise RuntimeError("Esta unidad de trabajo ya está abierta.")

        connection = open_sqlite_connection(self._database_path, timeout=self._timeout)

        try:
            # BEGIN explícito asegura que ambos repositorios compartan una transacción.
            connection.execute("BEGIN")
            self._connection = connection
            self._customers = self._customer_repository_factory(connection)
            self._analyses = self._analysis_repository_factory(connection)
        except Exception:
            connection.rollback()
            connection.close()
            self._reset()
            raise

        return self

    def commit(self) -> None:
        """Confirma en SQLite todas las escrituras de esta unidad de trabajo."""
        self._active_connection().commit()

    def rollback(self) -> None:
        """Deshace las escrituras todavía no confirmadas."""
        connection = self._active_connection()
        if connection.in_transaction:
            connection.rollback()

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool | None:
        """Revierte lo pendiente y cierra la conexión al salir del contexto."""
        connection = self._active_connection()
        try:
            # También revierte una salida normal si el llamador olvidó commit().
            if connection.in_transaction:
                connection.rollback()
        finally:
            connection.close()
            self._reset()

        # None permite que cualquier excepción original siga propagándose.
        return None

    def _active_connection(self) -> sqlite3.Connection:
        """Evita operar con la unidad cerrada o antes de entrar al contexto."""
        if self._connection is None:
            raise RuntimeError("La unidad de trabajo no está abierta.")
        return self._connection

    def _reset(self) -> None:
        """Quita referencias a los recursos que ya se cerraron."""
        self._connection = None
        self._customers = None
        self._analyses = None
