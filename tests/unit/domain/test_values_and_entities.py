"""Pruebas del dominio que no cargan el modelo ni consultan SQLite."""

from __future__ import annotations

import ast
from dataclasses import fields
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from app.domain.entities.analysis_run import AnalysisRun
from app.domain.entities.customer import Customer
from app.domain.entities.prediction import Prediction
from app.domain.entities.service_snapshot import MODEL_FEATURES, ServiceSnapshot
from app.domain.exceptions import DomainError
from app.domain.value_objects.customer_status import CustomerStatus
from app.domain.value_objects.risk_level import RiskLevel
from app.domain.value_objects.risk_probability import RiskProbability


def test_probabilidad_admite_extremos_cero_y_uno():
    assert RiskProbability(0).value == 0.0
    assert RiskProbability(1).value == 1.0


@pytest.mark.parametrize("value", [-0.001, 1.001, float("nan"), float("inf"), -float("inf"), True])
def test_probabilidad_rechaza_valores_fuera_del_intervalo(value):
    with pytest.raises(DomainError):
        RiskProbability(value)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0.299, RiskLevel.LOW),
        (0.30, RiskLevel.MEDIUM),
        (0.70, RiskLevel.MEDIUM),
        (0.701, RiskLevel.HIGH),
    ],
)
def test_nivel_de_riesgo_aplica_los_limites_definitivos(value, expected):
    assert RiskLevel.from_probability(RiskProbability(value)) is expected


def test_estados_validos_de_cliente():
    assert CustomerStatus("active") is CustomerStatus.ACTIVE
    assert CustomerStatus("churned") is CustomerStatus.CHURNED

    with pytest.raises(DomainError):
        CustomerStatus("pending")

    with pytest.raises(DomainError):
        RiskLevel("unknown")


def _customer(status: CustomerStatus, churn_date: date | None) -> Customer:
    return Customer(
        customer_id=1,
        company_customer_number="EXT-1",
        first_name="Ada",
        last_name="Lovelace",
        phone="+1-415-555-0101",
        email="ada@example.com",
        status=status,
        churn_date=churn_date,
    )


def test_cliente_activo_no_tiene_fecha_de_baja():
    assert _customer(CustomerStatus.ACTIVE, None).churn_date is None

    with pytest.raises(DomainError, match="activo"):
        _customer(CustomerStatus.ACTIVE, date(2026, 1, 1))


def test_cliente_dado_de_baja_necesita_fecha():
    assert _customer(CustomerStatus.CHURNED, date(2026, 1, 1)).status is CustomerStatus.CHURNED

    with pytest.raises(DomainError, match="necesita fecha"):
        _customer(CustomerStatus.CHURNED, None)


def test_captura_representa_las_14_variables_en_orden_del_modelo():
    snapshot = ServiceSnapshot(
        customer_id=1,
        captured_at=datetime(2026, 12, 18, tzinfo=timezone.utc),
        account_length=120,
        number_vmail_messages=12,
        total_day_minutes=180.5,
        total_day_calls=90,
        total_eve_minutes=200.0,
        total_eve_calls=100,
        total_night_minutes=210.0,
        total_night_calls=80,
        total_intl_minutes=10.5,
        total_intl_calls=4,
        customer_service_calls=2,
        state="KS",
        international_plan="no",
        voice_mail_plan="yes",
    )
    metadata = {"customer_id", "captured_at", "snapshot_id"}
    captured_fields = [item.name for item in fields(ServiceSnapshot) if item.name not in metadata]

    assert len(MODEL_FEATURES) == 14
    assert captured_fields == [
        "account_length", "number_vmail_messages", "total_day_minutes", "total_day_calls",
        "total_eve_minutes", "total_eve_calls", "total_night_minutes", "total_night_calls",
        "total_intl_minutes", "total_intl_calls", "customer_service_calls", "state",
        "international_plan", "voice_mail_plan",
    ]
    assert snapshot.account_length == 120


def test_captura_rechaza_valores_de_servicio_negativos():
    with pytest.raises(DomainError, match="no negativo"):
        ServiceSnapshot(
            customer_id=1,
            captured_at=datetime(2026, 12, 18, tzinfo=timezone.utc),
            account_length=120,
            number_vmail_messages=12,
            total_day_minutes=-0.1,
            total_day_calls=90,
            total_eve_minutes=200.0,
            total_eve_calls=100,
            total_night_minutes=210.0,
            total_night_calls=80,
            total_intl_minutes=10.5,
            total_intl_calls=4,
            customer_service_calls=2,
            state="KS",
            international_plan="no",
            voice_mail_plan="yes",
        )


def test_captura_rechaza_planes_fuera_de_yes_no():
    with pytest.raises(DomainError, match="plan internacional"):
        ServiceSnapshot(
            customer_id=1,
            captured_at=datetime(2026, 12, 18, tzinfo=timezone.utc),
            account_length=120,
            number_vmail_messages=12,
            total_day_minutes=180.5,
            total_day_calls=90,
            total_eve_minutes=200.0,
            total_eve_calls=100,
            total_night_minutes=210.0,
            total_night_calls=80,
            total_intl_minutes=10.5,
            total_intl_calls=4,
            customer_service_calls=2,
            state="KS",
            international_plan="maybe",
            voice_mail_plan="yes",
        )


def test_domain_acepta_estado_geografico_no_vacio_sin_conocer_modelo():
    ServiceSnapshot.validate_service_features(
        account_length=120,
        number_vmail_messages=12,
        total_day_minutes=180.5,
        total_day_calls=90,
        total_eve_minutes=200.0,
        total_eve_calls=100,
        total_night_minutes=210.0,
        total_night_calls=80,
        total_intl_minutes=10.5,
        total_intl_calls=4,
        customer_service_calls=2,
        state="ZZ",
        international_plan="no",
        voice_mail_plan="yes",
    )

    with pytest.raises(DomainError, match="no puede estar vacío"):
        ServiceSnapshot.validate_service_features(
            account_length=120,
            number_vmail_messages=12,
            total_day_minutes=180.5,
            total_day_calls=90,
            total_eve_minutes=200.0,
            total_eve_calls=100,
            total_night_minutes=210.0,
            total_night_calls=80,
            total_intl_minutes=10.5,
            total_intl_calls=4,
            customer_service_calls=2,
            state=" ",
            international_plan="no",
            voice_mail_plan="yes",
        )


def _analysis_run(**changes) -> AnalysisRun:
    values = {
        "created_at": datetime(2026, 12, 18, tzinfo=timezone.utc),
        "source": "Entrada manual",
        "model_artifact": "random_forest_churn.joblib",
        "sklearn_version": "1.9.0",
    }
    values.update(changes)
    return AnalysisRun(**values)


def test_ejecucion_usa_cortes_fijos_y_horizonte_general():
    run = _analysis_run()

    assert run.low_risk_cutoff == RiskProbability(0.30)
    assert run.high_risk_cutoff == RiskProbability(0.70)
    assert run.horizon == "general"


@pytest.mark.parametrize(
    "changes",
    [
        {"low_risk_cutoff": RiskProbability(0.29)},
        {"high_risk_cutoff": RiskProbability(0.71)},
        {"horizon": "six_months"},
    ],
)
def test_ejecucion_rechaza_cortes_o_horizonte_no_admitidos(changes):
    with pytest.raises(DomainError):
        _analysis_run(**changes)


def test_prediccion_exige_nivel_coherente_con_probabilidad():
    prediction = Prediction(
        customer_id=1,
        snapshot_id=2,
        analysis_id=3,
        probability=RiskProbability(0.701),
        level=RiskLevel.HIGH,
    )
    assert prediction.level is RiskLevel.HIGH

    with pytest.raises(DomainError, match="no corresponde"):
        Prediction(
            customer_id=1,
            snapshot_id=2,
            analysis_id=3,
            probability=RiskProbability(0.299),
            level=RiskLevel.HIGH,
        )


def test_domain_no_importa_frameworks_ni_adaptadores():
    project_root = Path(__file__).parents[3]
    forbidden = {"fastapi", "sqlite3", "pandas", "sklearn", "joblib"}

    for source_path in (project_root / "app" / "domain").rglob("*.py"):
        tree = ast.parse(source_path.read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        assert not imported.intersection(forbidden), source_path
