"""Pruebas unitarias de consultas con repositorios falsos, sin base de datos."""

from datetime import date, datetime, timezone

import pytest

from app.application.dto import (
    CustomerDetailDTO,
    CustomerSearchCriteriaDTO,
    CustomerSearchItemDTO,
    CustomerSummaryDTO,
    PredictionHistoryItemDTO,
    RiskCountDTO,
)
from app.application.exceptions import CustomerNotFoundError
from app.application.use_cases import (
    GetCustomerDetail,
    GetCustomerSummary,
    SearchCustomers,
)
from app.domain.entities.analysis_run import AnalysisRun
from app.domain.entities.customer import Customer
from app.domain.entities.prediction import Prediction
from app.domain.entities.service_snapshot import ServiceSnapshot
from app.domain.value_objects.customer_status import CustomerStatus
from app.domain.value_objects.risk_level import RiskLevel
from app.domain.value_objects.risk_probability import RiskProbability


AHORA = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)


def _customer(customer_id: int, status: CustomerStatus = CustomerStatus.ACTIVE) -> Customer:
    """Crea una ficha válida para las pruebas."""
    return Customer(
        customer_id=customer_id,
        first_name=f"Nombre{customer_id}",
        last_name="Prueba",
        phone=f"555000{customer_id:04d}",
        email=f"cliente{customer_id}@example.com",
        status=status,
        churn_date=date(2025, 12, 1) if status is CustomerStatus.CHURNED else None,
    )


def _item(
    customer_id: int,
    probability: float | None,
    status: CustomerStatus = CustomerStatus.ACTIVE,
) -> CustomerSearchItemDTO:
    """Crea un resultado de búsqueda con su riesgo opcional."""
    risk_probability = RiskProbability(probability) if probability is not None else None
    level = RiskLevel.from_probability(risk_probability) if risk_probability else None
    return CustomerSearchItemDTO(
        customer=_customer(customer_id, status),
        latest_snapshot=None,
        probability=risk_probability,
        level=level,
        predicted_at=AHORA if probability is not None else None,
    )


class FakeAnalysisRepository:
    """Repositorio de análisis que conserva las respuestas configuradas."""

    def __init__(self, summary: CustomerSummaryDTO, history=()):
        self.summary = summary
        self.history = tuple(history)
        self.history_customer_id = None

    def get_current_summary(self):
        return self.summary

    def get_customer_history(self, customer_id):
        self.history_customer_id = customer_id
        return self.history


class FakeCustomerRepository:
    """Repositorio de clientes que devuelve resultados sin persistencia real."""

    def __init__(self, matches=(), detail=None):
        self.matches = tuple(matches)
        self.detail = detail
        self.criteria = None
        self.detail_customer_id = None

    def search(self, criteria):
        self.criteria = criteria
        return self.matches

    def get_detail(self, customer_id):
        self.detail_customer_id = customer_id
        return self.detail


def _summary(total: int = 0) -> CustomerSummaryDTO:
    """Construye un resumen representativo devuelto por el Port."""
    return CustomerSummaryDTO(
        total_count=total,
        active_count=total,
        churned_count=0,
        scored_active_count=total,
        active_without_score_count=0,
        average_probability=RiskProbability(0.5 if total else 0),
        risk_distribution=(
            RiskCountDTO(RiskLevel.HIGH, 0, 0),
            RiskCountDTO(RiskLevel.MEDIUM, total, 100 if total else 0),
            RiskCountDTO(RiskLevel.LOW, 0, 0),
        ),
    )


def test_get_customer_summary_devuelve_metricas_y_contadores_del_port():
    expected = _summary(8)
    use_case = GetCustomerSummary(FakeAnalysisRepository(expected))

    result = use_case.execute()

    assert result is expected
    assert result.total_count == 8
    assert result.active_count == 8
    assert result.average_probability == RiskProbability(0.5)
    assert result.risk_distribution[1].count == 8


def test_get_customer_summary_admite_cartera_vacia():
    use_case = GetCustomerSummary(FakeAnalysisRepository(_summary()))

    result = use_case.execute()

    assert result.total_count == 0
    assert result.average_probability == RiskProbability(0)
    assert all(item.count == 0 for item in result.risk_distribution)


def test_search_customers_reenvia_filtros_y_calcula_metricas_del_grupo():
    criteria = CustomerSearchCriteriaDTO(field="last_name", query="Prueba")
    matches = (
        _item(1, 0.8),
        _item(2, 0.3),
        _item(3, None),
        _item(4, 0.9, CustomerStatus.CHURNED),
    )
    repository = FakeCustomerRepository(matches)
    result = SearchCustomers(repository).execute(criteria)

    assert repository.criteria is criteria
    assert result.customers == matches
    assert (result.total_count, result.active_count, result.churned_count) == (4, 3, 1)
    assert (result.scored_active_count, result.active_without_score_count) == (2, 1)
    assert result.average_probability == RiskProbability(0.55)
    assert [(item.level, item.count, item.percentage) for item in result.risk_distribution] == [
        (RiskLevel.HIGH, 1, 50.0),
        (RiskLevel.MEDIUM, 1, 50.0),
        (RiskLevel.LOW, 0, 0.0),
    ]


def test_search_customers_sin_coincidencias_devuelve_metricas_en_cero():
    criteria = CustomerSearchCriteriaDTO(field="email", query="no-existe")

    result = SearchCustomers(FakeCustomerRepository()).execute(criteria)

    assert result.customers == ()
    assert result.total_count == result.active_count == result.churned_count == 0
    assert result.average_probability == RiskProbability(0)
    assert all(item.count == item.percentage == 0 for item in result.risk_distribution)


def test_get_customer_detail_incluye_capturas_y_relaciones_del_historial():
    customer_id = 7
    snapshot = ServiceSnapshot(
        customer_id=customer_id,
        captured_at=AHORA,
        account_length=120,
        number_vmail_messages=2,
        total_day_minutes=100.0,
        total_day_calls=90,
        total_eve_minutes=80.0,
        total_eve_calls=70,
        total_night_minutes=60.0,
        total_night_calls=50,
        total_intl_minutes=10.0,
        total_intl_calls=4,
        customer_service_calls=1,
        state="KS",
        international_plan="no",
        voice_mail_plan="yes",
        snapshot_id=17,
    )
    analysis = AnalysisRun(
        created_at=AHORA,
        source="Prueba",
        model_artifact="modelo.joblib",
        sklearn_version="prueba",
        analysis_id=22,
    )
    prediction = Prediction(
        customer_id=customer_id,
        snapshot_id=17,
        analysis_id=22,
        probability=RiskProbability(0.71),
        level=RiskLevel.HIGH,
        prediction_id=33,
    )
    history = PredictionHistoryItemDTO(prediction, AHORA, analysis)
    base_detail = CustomerDetailDTO(_customer(customer_id), (snapshot,))
    customer_repository = FakeCustomerRepository(detail=base_detail)
    analysis_repository = FakeAnalysisRepository(_summary(), (history,))

    result = GetCustomerDetail(customer_repository, analysis_repository).execute(customer_id)

    assert customer_repository.detail_customer_id == customer_id
    assert analysis_repository.history_customer_id == customer_id
    assert result.customer is base_detail.customer
    assert result.snapshots == (snapshot,)
    assert result.history == (history,)
    assert result.history[0].prediction.snapshot_id == result.snapshots[0].snapshot_id
    assert result.history[0].prediction.analysis_id == result.history[0].analysis_run.analysis_id


def test_get_customer_detail_lanza_error_application_si_no_existe():
    analysis_repository = FakeAnalysisRepository(_summary())
    use_case = GetCustomerDetail(FakeCustomerRepository(detail=None), analysis_repository)

    with pytest.raises(CustomerNotFoundError):
        use_case.execute(987)

    # No se intenta leer historial para un cliente inexistente.
    assert analysis_repository.history_customer_id is None
