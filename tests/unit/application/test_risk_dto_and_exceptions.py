"""Pruebas de los DTO de riesgo y errores propios de Application."""

import ast
from pathlib import Path

import pytest

from app.application.dto import PreviewRiskRequestDTO, RiskAssessmentDTO, ServiceFeaturesDTO
from app.application.exceptions import (
    AmbiguousCustomerMatchError,
    ApplicationError,
    BatchAnalysisError,
    CustomerNotFoundError,
    InactiveCustomerError,
    InvalidAnalysisInputError,
    MatchConfirmationRequiredError,
    PredictionFailedError,
    ServiceSnapshotNotFoundError,
)
from app.domain.exceptions import DomainError
from app.domain.value_objects.customer_status import CustomerStatus
from app.domain.value_objects.risk_level import RiskLevel
from app.domain.value_objects.risk_probability import RiskProbability


def _service() -> ServiceFeaturesDTO:
    """Devuelve las 14 variables válidas para las pruebas de riesgo."""
    return ServiceFeaturesDTO(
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


def test_solicitud_preview_conserva_id_estado_y_servicio():
    service = _service()

    request = PreviewRiskRequestDTO(
        customer_id=42,
        service=service,
        proposed_status=CustomerStatus.ACTIVE,
    )

    assert request.customer_id == 42
    assert request.proposed_status is CustomerStatus.ACTIVE
    assert request.service is service


def test_resultado_de_riesgo_conserva_prediccion_e_ids_opcionales():
    result = RiskAssessmentDTO(
        customer_id=42,
        probability=RiskProbability(0.71),
        level=RiskLevel.HIGH,
        analysis_id=7,
        snapshot_id=13,
    )

    assert result.probability == RiskProbability(0.71)
    assert result.level is RiskLevel.HIGH
    assert result.analysis_id == 7
    assert result.snapshot_id == 13


@pytest.mark.parametrize(
    ("analysis_id", "snapshot_id"),
    [(None, None), (7, None), (None, 13)],
)
def test_resultado_de_preview_acepta_ids_ausentes_o_parciales(analysis_id, snapshot_id):
    result = RiskAssessmentDTO(
        customer_id=42,
        probability=RiskProbability(0.30),
        level=RiskLevel.MEDIUM,
        analysis_id=analysis_id,
        snapshot_id=snapshot_id,
    )

    assert result.analysis_id == analysis_id
    assert result.snapshot_id == snapshot_id


def test_resultado_sin_prediccion_representa_cliente_sin_riesgo():
    result = RiskAssessmentDTO(
        customer_id=42,
        probability=None,
        level=None,
    )

    assert result.probability is None
    assert result.level is None
    assert result.analysis_id is None
    assert result.snapshot_id is None


@pytest.mark.parametrize(
    "changes",
    [
        {"probability": RiskProbability(0.3), "level": None},
        {"probability": None, "level": RiskLevel.LOW},
        {"probability": RiskProbability(0.3), "level": RiskLevel.LOW},
        {"probability": None, "level": None, "analysis_id": 7},
        {"probability": None, "level": None, "snapshot_id": 13},
    ],
)
def test_resultado_rechaza_combinaciones_incoherentes(changes):
    values = {
        "customer_id": 42,
        "probability": RiskProbability(0.5),
        "level": RiskLevel.MEDIUM,
    }
    values.update(changes)

    with pytest.raises(ValueError):
        RiskAssessmentDTO(**values)


@pytest.mark.parametrize(
    ("error_type", "expected_code"),
    [
        (CustomerNotFoundError, "customer_not_found"),
        (InactiveCustomerError, "inactive_customer"),
        (ServiceSnapshotNotFoundError, "service_snapshot_not_found"),
        (PredictionFailedError, "prediction_failed"),
        (InvalidAnalysisInputError, "invalid_analysis_input"),
        (AmbiguousCustomerMatchError, "ambiguous_customer_match"),
        (MatchConfirmationRequiredError, "match_confirmation_required"),
        (BatchAnalysisError, "batch_analysis_error"),
    ],
)
def test_error_application_conserva_codigo_mensaje_y_contexto(error_type, expected_code):
    error = error_type("No se pudo completar la operación.", context={"rows": (2, 4)})

    assert isinstance(error, ApplicationError)
    assert error.code == expected_code
    assert str(error) == "No se pudo completar la operación."
    assert error.context == {"rows": (2, 4)}


def test_domain_error_sigue_separado_de_los_errores_de_application():
    assert not issubclass(DomainError, ApplicationError)


def test_dto_y_excepciones_no_importan_frameworks_ni_infraestructura():
    project_root = Path(__file__).parents[3]
    source_files = (
        project_root / "app" / "application" / "dto.py",
        project_root / "app" / "application" / "exceptions.py",
    )
    forbidden = {"sqlite3", "fastapi", "pandas", "sklearn", "joblib"}

    for source_path in source_files:
        tree = ast.parse(source_path.read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        assert not imported.intersection(forbidden), source_path
