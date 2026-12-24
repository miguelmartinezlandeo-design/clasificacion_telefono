"""Pruebas del ciclo de vida y la transacción de SQLiteUnitOfWork."""

import sqlite3

import pytest

from app.infrastructure.database.unit_of_work import SQLiteUnitOfWork


class FakeRepository:
    """Doble mínimo que conserva la conexión recibida por su fábrica."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection


def make_unit_of_work(database_path: str) -> tuple[SQLiteUnitOfWork, list[sqlite3.Connection]]:
    """Crea un Unit of Work con fábricas falsas que registran la conexión."""
    received_connections: list[sqlite3.Connection] = []

    def make_repository(connection: sqlite3.Connection) -> FakeRepository:
        received_connections.append(connection)
        return FakeRepository(connection)

    unit_of_work = SQLiteUnitOfWork(
        database_path,
        customer_repository_factory=make_repository,
        analysis_repository_factory=make_repository,
    )
    return unit_of_work, received_connections


def prepare_test_table(database_path: str) -> None:
    """Crea una tabla solo en la base temporal que usa esta prueba."""
    with sqlite3.connect(database_path) as connection:
        connection.execute("CREATE TABLE transaction_probe (value TEXT NOT NULL)")


def test_abre_y_cierra_la_conexion_al_salir_del_contexto(tmp_path) -> None:
    database_path = str(tmp_path / "lifecycle.db")
    unit_of_work, received_connections = make_unit_of_work(database_path)

    with unit_of_work:
        connection = received_connections[0]
        assert connection.execute("SELECT 1").fetchone()[0] == 1

    # SQLite lanza ProgrammingError al intentar usar una conexión ya cerrada.
    with pytest.raises(sqlite3.ProgrammingError):
        connection.execute("SELECT 1")


def test_commit_guarda_los_cambios_pendientes(tmp_path) -> None:
    database_path = str(tmp_path / "commit.db")
    prepare_test_table(database_path)
    unit_of_work, received_connections = make_unit_of_work(database_path)

    with unit_of_work as work:
        work.customers.connection.execute(
            "INSERT INTO transaction_probe (value) VALUES (?)", ("guardado",)
        )
        work.commit()

    with sqlite3.connect(database_path) as connection:
        result = connection.execute("SELECT value FROM transaction_probe").fetchone()

    assert result == ("guardado",)
    assert received_connections[0] is received_connections[1]


def test_revierte_los_cambios_si_ocurre_una_excepcion(tmp_path) -> None:
    database_path = str(tmp_path / "rollback.db")
    prepare_test_table(database_path)
    unit_of_work, received_connections = make_unit_of_work(database_path)

    with pytest.raises(ValueError, match="fallo de prueba"):
        with unit_of_work as work:
            work.analyses.connection.execute(
                "INSERT INTO transaction_probe (value) VALUES (?)", ("no guardar",)
            )
            raise ValueError("fallo de prueba")

    with sqlite3.connect(database_path) as connection:
        result = connection.execute("SELECT value FROM transaction_probe").fetchall()

    assert result == []
    with pytest.raises(sqlite3.ProgrammingError):
        received_connections[0].execute("SELECT 1")


def test_ambos_repositorios_reciben_la_misma_conexion(tmp_path) -> None:
    database_path = str(tmp_path / "shared.db")
    unit_of_work, received_connections = make_unit_of_work(database_path)

    with unit_of_work as work:
        assert work.customers.connection is work.analyses.connection
        assert work.customers.connection is received_connections[0]
        assert work.analyses.connection is received_connections[1]


def test_salida_normal_sin_commit_revierte_cambios_pendientes(tmp_path) -> None:
    database_path = str(tmp_path / "implicit_rollback.db")
    prepare_test_table(database_path)
    unit_of_work, _ = make_unit_of_work(database_path)

    with unit_of_work as work:
        work.customers.connection.execute(
            "INSERT INTO transaction_probe (value) VALUES (?)", ("pendiente",)
        )

    with sqlite3.connect(database_path) as connection:
        result = connection.execute("SELECT value FROM transaction_probe").fetchall()

    assert result == []
