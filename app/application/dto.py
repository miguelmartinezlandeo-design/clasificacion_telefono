"""Objetos de transferencia entre los casos de uso y sus adaptadores.

Estos DTO contienen datos; las reglas de negocio permanecen en Domain.
"""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from app.domain.entities.analysis_run import AnalysisRun
from app.domain.entities.customer import Customer
from app.domain.entities.prediction import Prediction
from app.domain.entities.service_snapshot import ServiceSnapshot
from app.domain.value_objects.customer_status import CustomerStatus
from app.domain.value_objects.risk_level import RiskLevel
from app.domain.value_objects.risk_probability import RiskProbability


@dataclass(frozen=True)
class ServiceFeaturesDTO:
    """Los 14 valores del modelo, sin identidad ni datos personales."""

    account_length: int
    number_vmail_messages: int
    total_day_minutes: float
    total_day_calls: int
    total_eve_minutes: float
    total_eve_calls: int
    total_night_minutes: float
    total_night_calls: int
    total_intl_minutes: float
    total_intl_calls: int
    customer_service_calls: int
    state: str
    international_plan: str
    voice_mail_plan: str


@dataclass(frozen=True)
class CustomerProfileDTO:
    """Datos de ficha; los campos opcionales permiten filas importadas incompletas."""

    first_name: str | None = None
    last_name: str | None = None
    phone: str | None = None
    email: str | None = None
    company_customer_number: str | None = None
    status: CustomerStatus = CustomerStatus.ACTIVE
    churn_date: date | None = None


@dataclass(frozen=True)
class CustomerAnalysisInputDTO:
    """Fila de análisis antes de crear una ficha o una captura persistente."""

    row_number: int
    profile: CustomerProfileDTO
    service: ServiceFeaturesDTO


@dataclass(frozen=True)
class ParsedCustomerFileDTO:
    """Filas normalizadas de un CSV o Excel y su etiqueta de origen."""

    source_label: str
    records: tuple[CustomerAnalysisInputDTO, ...]


@dataclass(frozen=True)
class AnalyzeCustomersDTO:
    """Solicitud común para analizar un lote manual o importado."""

    source_label: str
    records: tuple[CustomerAnalysisInputDTO, ...]
    confirm_matches: bool = False


@dataclass(frozen=True)
class PreviewRiskRequestDTO:
    """Solicitud para probar un riesgo con el servicio y estado propuestos."""

    customer_id: int
    service: ServiceFeaturesDTO
    proposed_status: CustomerStatus


@dataclass(frozen=True)
class PredictorMetadataDTO:
    """Identificación del artefacto y la versión usados para inferir."""

    model_artifact: str
    sklearn_version: str


@dataclass(frozen=True)
class CustomerSearchCriteriaDTO:
    """Criterios de búsqueda disponibles en la vista actual de clientes."""

    field: Literal[
        "phone",
        "email",
        "first_name",
        "last_name",
        "company_customer_number",
        "full_name",
    ]
    query: str


@dataclass(frozen=True)
class CustomerSearchItemDTO:
    """Ficha con su captura y riesgo vigentes, si los tiene."""

    customer: Customer
    latest_snapshot: ServiceSnapshot | None
    probability: RiskProbability | None
    level: RiskLevel | None
    predicted_at: datetime | None


@dataclass(frozen=True)
class RiskCountDTO:
    """Cantidad y porcentaje de clientes para un nivel de riesgo."""

    level: RiskLevel
    count: int
    percentage: float


@dataclass(frozen=True)
class CustomerSummaryDTO:
    """Resumen de fichas y riesgos vigentes calculado por la aplicación."""

    total_count: int
    active_count: int
    churned_count: int
    scored_active_count: int
    active_without_score_count: int
    average_probability: RiskProbability
    risk_distribution: tuple[RiskCountDTO, ...]


@dataclass(frozen=True)
class CustomerSearchResultDTO:
    """Coincidencias y métricas del grupo devuelto por una búsqueda."""

    criteria: CustomerSearchCriteriaDTO
    total_count: int
    active_count: int
    churned_count: int
    scored_active_count: int
    active_without_score_count: int
    average_probability: RiskProbability
    risk_distribution: tuple[RiskCountDTO, ...]
    customers: tuple[CustomerSearchItemDTO, ...]


@dataclass(frozen=True)
class CustomerRiskResultDTO:
    """Resultado de riesgo de una fila del lote analizado."""

    row_number: int
    probability: RiskProbability
    level: RiskLevel
    customer_id: int | None = None


@dataclass(frozen=True)
class RiskAssessmentDTO:
    """Riesgo calculado o ausencia de riesgo, con enlaces persistentes opcionales."""

    customer_id: int
    probability: RiskProbability | None
    level: RiskLevel | None
    analysis_id: int | None = None
    snapshot_id: int | None = None

    def __post_init__(self) -> None:
        # La probabilidad y el nivel siempre aparecen juntos o ambos quedan vacíos.
        if (self.probability is None) != (self.level is None):
            raise ValueError("La probabilidad y el nivel deben indicarse juntos.")

        # Una ausencia de riesgo no puede apuntar a una predicción persistida.
        if self.probability is None and (
            self.analysis_id is not None or self.snapshot_id is not None
        ):
            raise ValueError("Sin predicción no se pueden indicar sus identificadores.")

        # El Domain confirma que el nivel corresponde con la probabilidad.
        if self.probability is not None:
            expected_level = RiskLevel.from_probability(self.probability)
            if self.level is not expected_level:
                raise ValueError("El nivel no corresponde con la probabilidad.")


@dataclass(frozen=True)
class AnalysisResultDTO:
    """Resumen de una ejecución y de la persistencia que produjo."""

    analysis_id: int | None
    source_label: str
    total_clients: int
    risk_distribution: tuple[RiskCountDTO, ...]
    high_risk_count: int
    high_risk_percentage: float
    average_probability: RiskProbability
    created_customers: int
    updated_customers: int
    saved_snapshots: int
    saved_predictions: int
    temporary_rows: int
    churned_saved: int
    persistent: bool
    client_results: tuple[CustomerRiskResultDTO, ...] = ()


@dataclass(frozen=True)
class PredictionHistoryItemDTO:
    """Predicción junto a la fecha de captura y la ejecución que la generó."""

    prediction: Prediction
    snapshot_at: datetime
    analysis_run: AnalysisRun


@dataclass(frozen=True)
class CustomerDetailDTO:
    """Ficha, capturas e historial asociado a análisis y predicciones."""

    customer: Customer
    snapshots: tuple[ServiceSnapshot, ...]
    history: tuple[PredictionHistoryItemDTO, ...] = ()
