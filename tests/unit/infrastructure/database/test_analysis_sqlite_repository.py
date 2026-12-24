"""Pruebas de análisis y predicciones con SQLite temporal."""

from datetime import datetime, timezone
import sqlite3
from pathlib import Path

import pytest

from app.application.dto import CustomerProfileDTO, ServiceFeaturesDTO
from app.database import SCHEMA
from app.domain.entities.analysis_run import AnalysisRun
from app.domain.entities.prediction import Prediction
from app.domain.value_objects.customer_status import CustomerStatus
from app.domain.value_objects.risk_level import RiskLevel
from app.domain.value_objects.risk_probability import RiskProbability
from app.infrastructure.database.connection import open_sqlite_connection
from app.infrastructure.database.repositories.analysis_sqlite_repository import (
    AnalysisSQLiteRepository,
)
from app.infrastructure.database.repositories.customer_sqlite_repository import (
    CustomerSQLiteRepository,
)
from app.infrastructure.database.unit_of_work import SQLiteUnitOfWork


@pytest.fixture
def database_path(tmp_path: Path) -> str:
    """Prepara una copia temporal del esquema actual, sin tocar la base de demo."""
    path = tmp_path / "analysis_test.db"
    connection = sqlite3.connect(path)
    try:
        connection.executescript(SCHEMA)
    finally:
        connection.close()
    return str(path)


def make_customer_and_snapshot(
    connection: sqlite3.Connection,
    *,
    first_name: str,
    email: str,
    company_number: str,
    captured_at: datetime,
    status: CustomerStatus = CustomerStatus.ACTIVE,
    churn_date=None,
):
    """Crea una ficha y una captura con el repositorio de clientes existente."""
    customers = CustomerSQLiteRepository(connection)
    customer = customers.create(
        CustomerProfileDTO(
            first_name=first_name,
            last_name="Prueba",
            phone=f"555000{company_number[-3:]}",
            email=email,
            company_customer_number=company_number,
            status=status,
            churn_date=churn_date,
        )
    )
    snapshot = customers.add_snapshot(
        customer.customer_id,
        ServiceFeaturesDTO(
            account_length=120,
            number_vmail_messages=5,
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
        ),
        captured_at,
    )
    return customer, snapshot


def make_run(created_at: datetime, source: str = "prueba") -> AnalysisRun:
    return AnalysisRun(
        created_at=created_at,
        source=source,
        model_artifact="random_forest_churn.joblib",
        sklearn_version="1.9.0",
    )


def make_prediction(customer_id: int, snapshot_id: int, analysis_id: int, probability: float):
    value = RiskProbability(probability)
    return Prediction(
        customer_id=customer_id,
        snapshot_id=snapshot_id,
        analysis_id=analysis_id,
        probability=value,
        level=RiskLevel.from_probability(value),
    )


def test_create_run_guarda_metadatos_y_devuelve_id(database_path: str) -> None:
    connection = open_sqlite_connection(database_path)
    try:
        repository = AnalysisSQLiteRepository(connection)
        expected = make_run(datetime(2026, 1, 2, 10, tzinfo=timezone.utc), "carga CSV")

        saved = repository.create_run(expected)
        restored = repository.get_run(saved.analysis_id)

        assert saved.analysis_id is not None
        assert restored == saved
        assert restored.source == "carga CSV"
        assert restored.low_risk_cutoff == RiskProbability(0.30)
        assert restored.high_risk_cutoff == RiskProbability(0.70)
    finally:
        connection.close()


def test_save_predictions_devuelve_ids_y_conserva_relaciones(database_path: str) -> None:
    connection = open_sqlite_connection(database_path)
    try:
        customer, snapshot = make_customer_and_snapshot(
            connection,
            first_name="Ana",
            email="ana@example.com",
            company_number="CA-101",
            captured_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
        repository = AnalysisSQLiteRepository(connection)
        run = repository.create_run(make_run(datetime(2026, 1, 2, tzinfo=timezone.utc)))
        prediction = make_prediction(
            customer.customer_id, snapshot.snapshot_id, run.analysis_id, 0.82
        )

        saved = repository.save_predictions((prediction,))

        assert len(saved) == 1
        assert saved[0].prediction_id is not None
        row = connection.execute(
            """SELECT s.customer_id, p.analysis_id, p.snapshot_id
               FROM predictions AS p
               JOIN customer_snapshots AS s ON s.snapshot_id = p.snapshot_id
               WHERE p.prediction_id = ?""",
            (saved[0].prediction_id,),
        ).fetchone()
        assert tuple(row) == (customer.customer_id, run.analysis_id, snapshot.snapshot_id)
        assert repository.save_predictions(()) == ()
    finally:
        connection.close()


def test_get_run_devuelve_none_para_id_inexistente(database_path: str) -> None:
    connection = open_sqlite_connection(database_path)
    try:
        repository = AnalysisSQLiteRepository(connection)
        assert repository.get_run(404) is None
    finally:
        connection.close()


def test_current_summary_ignora_bajas_riesgo_stale_y_capturas_antiguas(
    database_path: str,
) -> None:
    connection = open_sqlite_connection(database_path)
    try:
        active, current_snapshot = make_customer_and_snapshot(
            connection,
            first_name="Activo",
            email="active@example.com",
            company_number="CA-201",
            captured_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
        stale, stale_snapshot = make_customer_and_snapshot(
            connection,
            first_name="Desactualizado",
            email="stale@example.com",
            company_number="CA-202",
            captured_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
        churned, churned_snapshot = make_customer_and_snapshot(
            connection,
            first_name="Baja",
            email="churned@example.com",
            company_number="CA-203",
            captured_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            status=CustomerStatus.CHURNED,
            churn_date=datetime(2026, 1, 10).date(),
        )
        # Cliente activo sin captura ni puntuación: debe contar como no puntuado.
        CustomerSQLiteRepository(connection).create(
            CustomerProfileDTO(
                first_name="Sin riesgo",
                last_name="Prueba",
                phone="555000204",
                email="none@example.com",
                company_customer_number="CA-204",
            )
        )
        connection.execute(
            "UPDATE customers SET risk_stale = 1 WHERE customer_id = ?",
            (stale.customer_id,),
        )

        analyses = AnalysisSQLiteRepository(connection)
        run = analyses.create_run(make_run(datetime(2026, 1, 2, tzinfo=timezone.utc)))
        analyses.save_predictions((
            make_prediction(active.customer_id, current_snapshot.snapshot_id, run.analysis_id, 0.82),
            make_prediction(stale.customer_id, stale_snapshot.snapshot_id, run.analysis_id, 0.50),
            make_prediction(churned.customer_id, churned_snapshot.snapshot_id, run.analysis_id, 0.90),
        ))

        summary = analyses.get_current_summary()

        assert summary.total_count == 4
        assert summary.active_count == 3
        assert summary.churned_count == 1
        assert summary.scored_active_count == 1
        assert summary.active_without_score_count == 2
        assert summary.average_probability == RiskProbability(0.82)
        assert summary.risk_distribution[0].level is RiskLevel.HIGH
        assert summary.risk_distribution[0].count == 1
        assert summary.risk_distribution[0].percentage == 100.0
    finally:
        connection.close()


def test_current_summary_requiere_que_prediccion_pertenezca_a_ultima_captura(
    database_path: str,
) -> None:
    connection = open_sqlite_connection(database_path)
    try:
        customer, first_snapshot = make_customer_and_snapshot(
            connection,
            first_name="Cambio",
            email="change@example.com",
            company_number="CA-301",
            captured_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
        repository = AnalysisSQLiteRepository(connection)
        run = repository.create_run(make_run(datetime(2026, 1, 2, tzinfo=timezone.utc)))
        repository.save_predictions((
            make_prediction(customer.customer_id, first_snapshot.snapshot_id, run.analysis_id, 0.82),
        ))
        CustomerSQLiteRepository(connection).add_snapshot(
            customer.customer_id,
            ServiceFeaturesDTO(
                account_length=121,
                number_vmail_messages=5,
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
            ),
            datetime(2026, 1, 3, tzinfo=timezone.utc),
        )

        summary = repository.get_current_summary()

        assert summary.active_count == 1
        assert summary.scored_active_count == 0
        assert summary.active_without_score_count == 1
        assert summary.average_probability == RiskProbability(0)
    finally:
        connection.close()


def test_run_summary_es_historico_y_no_depende_de_estado_actual_o_risk_stale(
    database_path: str,
) -> None:
    connection = open_sqlite_connection(database_path)
    try:
        first, first_snapshot = make_customer_and_snapshot(
            connection,
            first_name="Ana",
            email="ana@example.com",
            company_number="CA-401",
            captured_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
        second, second_snapshot = make_customer_and_snapshot(
            connection,
            first_name="Luis",
            email="luis@example.com",
            company_number="CA-402",
            captured_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
        repository = AnalysisSQLiteRepository(connection)
        run = repository.create_run(make_run(datetime(2026, 1, 2, tzinfo=timezone.utc)))
        repository.save_predictions((
            make_prediction(first.customer_id, first_snapshot.snapshot_id, run.analysis_id, 0.82),
            make_prediction(second.customer_id, second_snapshot.snapshot_id, run.analysis_id, 0.50),
        ))
        connection.execute(
            "UPDATE customers SET risk_stale = 1 WHERE customer_id = ?",
            (first.customer_id,),
        )
        connection.execute(
            "UPDATE customers SET status = 'churned', churn_date = ? WHERE customer_id = ?",
            ("2026-02-01", second.customer_id),
        )

        summary = repository.get_run_summary(run.analysis_id)

        assert summary is not None
        assert summary.total_count == 2
        assert summary.scored_active_count == 2
        assert summary.average_probability == RiskProbability(0.66)
        assert summary.risk_distribution[0].count == 1
        assert summary.risk_distribution[1].count == 1
        assert repository.get_run_summary(9999) is None
    finally:
        connection.close()


def test_history_includes_old_stale_and_churned_predictions_in_order(database_path: str) -> None:
    connection = open_sqlite_connection(database_path)
    try:
        customer, first_snapshot = make_customer_and_snapshot(
            connection,
            first_name="Historial",
            email="history@example.com",
            company_number="CA-501",
            captured_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
        customers = CustomerSQLiteRepository(connection)
        second_snapshot = customers.add_snapshot(
            customer.customer_id,
            ServiceFeaturesDTO(
                account_length=121,
                number_vmail_messages=5,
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
            ),
            datetime(2026, 1, 3, tzinfo=timezone.utc),
        )
        analyses = AnalysisSQLiteRepository(connection)
        first_run = analyses.create_run(make_run(datetime(2026, 1, 2, tzinfo=timezone.utc)))
        second_run = analyses.create_run(make_run(datetime(2026, 1, 4, tzinfo=timezone.utc)))
        analyses.save_predictions((
            make_prediction(customer.customer_id, first_snapshot.snapshot_id, first_run.analysis_id, 0.40),
            make_prediction(customer.customer_id, second_snapshot.snapshot_id, second_run.analysis_id, 0.82),
        ))
        # Cambiar el estado actual no elimina ni oculta el historial previo.
        connection.execute(
            "UPDATE customers SET status = 'churned', churn_date = ? WHERE customer_id = ?",
            ("2026-02-01", customer.customer_id),
        )

        history = analyses.get_customer_history(customer.customer_id)

        assert len(history) == 2
        assert [item.analysis_run.analysis_id for item in history] == [
            first_run.analysis_id,
            second_run.analysis_id,
        ]
        assert [item.prediction.snapshot_id for item in history] == [
            first_snapshot.snapshot_id,
            second_snapshot.snapshot_id,
        ]
        assert history[0].snapshot_at == first_snapshot.captured_at
        assert history[1].prediction.level is RiskLevel.HIGH
    finally:
        connection.close()


def test_uow_revierte_run_y_predicciones_en_la_misma_transaccion(database_path: str) -> None:
    connection = open_sqlite_connection(database_path)
    try:
        customer, snapshot = make_customer_and_snapshot(
            connection,
            first_name="Rollback",
            email="rollback@example.com",
            company_number="CA-601",
            captured_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
        connection.commit()
    finally:
        connection.close()

    work = SQLiteUnitOfWork(
        database_path,
        CustomerSQLiteRepository,
        AnalysisSQLiteRepository,
    )
    with pytest.raises(RuntimeError, match="fallo de prueba"):
        with work as unit:
            run = unit.analyses.create_run(make_run(datetime(2026, 1, 2, tzinfo=timezone.utc)))
            unit.analyses.save_predictions((
                make_prediction(customer.customer_id, snapshot.snapshot_id, run.analysis_id, 0.82),
            ))
            raise RuntimeError("fallo de prueba")

    check = open_sqlite_connection(database_path)
    try:
        assert check.execute("SELECT COUNT(*) FROM analysis_runs").fetchone()[0] == 0
        assert check.execute("SELECT COUNT(*) FROM predictions").fetchone()[0] == 0
    finally:
        check.close()
