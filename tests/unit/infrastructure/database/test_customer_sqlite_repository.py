"""Pruebas del repositorio de clientes con copias temporales del esquema actual."""

from dataclasses import replace
from datetime import datetime, timezone
import sqlite3
from pathlib import Path
from typing import cast

import pytest

from app.application.dto import CustomerProfileDTO, CustomerSearchCriteriaDTO, ServiceFeaturesDTO
from app.application.ports.analysis_repository import AnalysisRepository
from app.database import SCHEMA
from app.domain.entities.customer import Customer
from app.domain.value_objects.risk_level import RiskLevel
from app.infrastructure.database.connection import open_sqlite_connection
from app.infrastructure.database.repositories.customer_sqlite_repository import (
    CustomerSQLiteRepository,
)
from app.infrastructure.database.unit_of_work import SQLiteUnitOfWork


@pytest.fixture
def database_path(tmp_path: Path) -> str:
    """Inicializa el esquema vigente en un archivo temporal, nunca en la base real."""
    path = tmp_path / "customers_test.db"
    connection = sqlite3.connect(path)
    try:
        connection.executescript(SCHEMA)
    finally:
        connection.close()
    return str(path)


@pytest.fixture
def connection(database_path: str):
    connection = open_sqlite_connection(database_path)
    try:
        yield connection
    finally:
        connection.close()


@pytest.fixture
def repository(connection: sqlite3.Connection) -> CustomerSQLiteRepository:
    return CustomerSQLiteRepository(connection)


def profile(
    *,
    first_name: str = "Lucía",
    last_name: str = "García",
    phone: str = "+1 (415) 555-0101",
    email: str = "lucia@example.com",
    company_number: str | None = "CA-001",
) -> CustomerProfileDTO:
    return CustomerProfileDTO(
        first_name=first_name,
        last_name=last_name,
        phone=phone,
        email=email,
        company_customer_number=company_number,
    )


def service(*, account_length: int = 120) -> ServiceFeaturesDTO:
    return ServiceFeaturesDTO(
        account_length=account_length,
        number_vmail_messages=8,
        total_day_minutes=180.0,
        total_day_calls=100,
        total_eve_minutes=200.0,
        total_eve_calls=90,
        total_night_minutes=150.0,
        total_night_calls=80,
        total_intl_minutes=12.0,
        total_intl_calls=4,
        customer_service_calls=1,
        state="CA",
        international_plan="no",
        voice_mail_plan="yes",
    )


def add_run_and_prediction(
    connection: sqlite3.Connection,
    customer_id: int,
    snapshot_id: int,
    *,
    probability: float = 0.82,
    level: str = "high",
    created_at: str = "2026-01-02T10:00:00+00:00",
) -> int:
    """Añade relaciones históricas usando las tablas del esquema real."""
    cursor = connection.execute(
        """INSERT INTO analysis_runs
           (created_at, model_artifact, sklearn_version, low_risk_cutoff,
            high_risk_cutoff, source, horizon)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (created_at, "model.joblib", "1.9.0", 0.30, 0.70, "test", "general"),
    )
    analysis_id = cursor.lastrowid
    connection.execute(
        """INSERT INTO predictions
           (analysis_id, snapshot_id, risk_probability, risk_level)
           VALUES (?, ?, ?, ?)""",
        (analysis_id, snapshot_id, probability, level),
    )
    return analysis_id


def test_get_by_id_devuelve_cliente_y_none_si_no_existe(repository) -> None:
    created = repository.create(profile())

    assert repository.get_by_id(created.customer_id) == created
    assert repository.get_by_id(9999) is None


def test_find_by_company_number_no_depende_de_mayusculas(repository) -> None:
    created = repository.create(profile(company_number="CA-001"))

    assert repository.find_by_company_number("ca-001") == created
    assert repository.find_by_company_number("CA-999") is None


def test_find_by_contact_normaliza_telefono_y_correo(repository) -> None:
    created = repository.create(profile())

    matches = repository.find_by_contact("14155550101", "LUCIA@EXAMPLE.COM")

    assert matches == (created,)
    assert repository.find_by_contact("", "missing@example.com") == ()


def test_create_y_save_guardan_y_recuperan_los_campos(repository) -> None:
    created = repository.create(profile())
    updated = replace(
        created,
        first_name="Lucia",
        email="lucia.nueva@example.com",
        risk_stale=True,
    )

    assert repository.save(updated) == updated
    assert repository.get_by_id(created.customer_id) == updated

    missing = replace(updated, customer_id=9999)
    with pytest.raises(LookupError, match="No existe el cliente"):
        repository.save(missing)


def test_add_snapshot_y_get_latest_snapshot_conservan_las_14_variables(
    repository,
) -> None:
    customer = repository.create(profile())
    earlier = datetime(2026, 1, 1, tzinfo=timezone.utc)
    later = datetime(2026, 1, 2, tzinfo=timezone.utc)

    first = repository.add_snapshot(customer.customer_id, service(account_length=100), earlier)
    latest = repository.add_snapshot(customer.customer_id, service(account_length=120), later)

    assert first.account_length == 100
    assert first.snapshot_id is not None
    assert latest.account_length == 120
    assert repository.get_latest_snapshot(customer.customer_id) == latest
    assert repository.get_latest_snapshot(9999) is None


@pytest.mark.parametrize(
    ("field", "query"),
    [
        ("phone", "4155550101"),
        ("email", "LUCIA@EXAMPLE"),
        ("first_name", "luc"),
        ("last_name", "garcia"),
        ("company_customer_number", "ca-00"),
        ("full_name", "lucia garcia"),
    ],
)
def test_search_acepta_los_seis_criterios_y_devuelve_captura_vigente(
    repository, field: str, query: str
) -> None:
    customer = repository.create(profile())
    snapshot = repository.add_snapshot(
        customer.customer_id,
        service(),
        datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    repository._connection.execute(
        """INSERT INTO analysis_runs
           (created_at, model_artifact, sklearn_version, low_risk_cutoff,
            high_risk_cutoff, source, horizon)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        ("2026-01-02T10:00:00+00:00", "model.joblib", "1.9.0", 0.30, 0.70, "test", "general"),
    )
    analysis_id = repository._connection.execute("SELECT last_insert_rowid()").fetchone()[0]
    repository._connection.execute(
        """INSERT INTO predictions
           (analysis_id, snapshot_id, risk_probability, risk_level)
           VALUES (?, ?, ?, ?)""",
        (analysis_id, snapshot.snapshot_id, 0.82, "high"),
    )

    results = repository.search(CustomerSearchCriteriaDTO(field=field, query=query))

    assert len(results) == 1
    assert results[0].customer.customer_id == customer.customer_id
    assert results[0].latest_snapshot == snapshot
    assert results[0].probability.value == pytest.approx(0.82)
    assert results[0].level is RiskLevel.HIGH


def test_search_no_muestra_riesgo_de_baja_o_desactualizado(repository) -> None:
    active = repository.create(profile())
    stale = repository.save(replace(repository.create(profile(
        first_name="Ana", email="ana@example.com", company_number="CA-002"
    )), risk_stale=True))
    captured_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
    active_snapshot = repository.add_snapshot(active.customer_id, service(), captured_at)
    stale_snapshot = repository.add_snapshot(stale.customer_id, service(), captured_at)
    add_run_and_prediction(repository._connection, active.customer_id, active_snapshot.snapshot_id)
    add_run_and_prediction(repository._connection, stale.customer_id, stale_snapshot.snapshot_id)

    active_result = repository.search(CustomerSearchCriteriaDTO("first_name", "Lucía"))[0]
    stale_result = repository.search(CustomerSearchCriteriaDTO("first_name", "Ana"))[0]

    assert active_result.level is RiskLevel.HIGH
    assert stale_result.level is None
    assert stale_result.probability is None


def test_list_by_risk_filtra_riesgo_vigente_y_ejecucion(repository, connection) -> None:
    customer = repository.create(profile())
    snapshot = repository.add_snapshot(
        customer.customer_id, service(), datetime(2026, 1, 1, tzinfo=timezone.utc)
    )
    analysis_id = add_run_and_prediction(connection, customer.customer_id, snapshot.snapshot_id)

    current = repository.list_by_risk(RiskLevel.HIGH)
    historical = repository.list_by_risk(RiskLevel.HIGH, analysis_id, "lucia garcia")
    no_match = repository.list_by_risk(RiskLevel.MEDIUM, analysis_id)

    assert len(current) == 1
    assert current[0].level is RiskLevel.HIGH
    assert len(historical) == 1
    assert historical[0].latest_snapshot == snapshot
    assert no_match == ()


def test_get_detail_devuelve_ficha_y_capturas_en_orden(repository) -> None:
    customer = repository.create(profile())
    later = datetime(2026, 1, 2, tzinfo=timezone.utc)
    earlier = datetime(2026, 1, 1, tzinfo=timezone.utc)
    repository.add_snapshot(customer.customer_id, service(account_length=120), later)
    repository.add_snapshot(customer.customer_id, service(account_length=100), earlier)

    detail = repository.get_detail(customer.customer_id)

    assert detail is not None
    assert detail.customer == customer
    assert [item.account_length for item in detail.snapshots] == [100, 120]
    assert detail.history == ()
    assert repository.get_detail(9999) is None


def test_delete_elimina_cliente_y_cascadas_pero_no_la_ejecucion(repository, connection) -> None:
    customer = repository.create(profile())
    snapshot = repository.add_snapshot(
        customer.customer_id, service(), datetime(2026, 1, 1, tzinfo=timezone.utc)
    )
    analysis_id = add_run_and_prediction(connection, customer.customer_id, snapshot.snapshot_id)

    assert repository.delete(customer.customer_id) is True
    assert repository.delete(customer.customer_id) is False
    assert connection.execute("SELECT COUNT(*) FROM customer_snapshots").fetchone()[0] == 0
    assert connection.execute("SELECT COUNT(*) FROM predictions").fetchone()[0] == 0
    assert connection.execute(
        "SELECT COUNT(*) FROM analysis_runs WHERE analysis_id = ?", (analysis_id,)
    ).fetchone()[0] == 1


def test_unit_of_work_entrega_la_conexion_compartida_al_repositorio(
    database_path: str,
) -> None:
    received_analysis_connections: list[sqlite3.Connection] = []

    def analysis_factory(connection: sqlite3.Connection) -> AnalysisRepository:
        received_analysis_connections.append(connection)
        return cast(AnalysisRepository, object())

    unit_of_work = SQLiteUnitOfWork(
        database_path,
        CustomerSQLiteRepository,
        analysis_factory,
    )

    with unit_of_work as work:
        customer = work.customers.create(profile())
        assert work.customers._connection is received_analysis_connections[0]
        work.commit()

    connection = open_sqlite_connection(database_path)
    try:
        assert connection.execute(
            "SELECT first_name FROM customers WHERE customer_id = ?",
            (customer.customer_id,),
        ).fetchone()[0] == "Lucía"
    finally:
        connection.close()
