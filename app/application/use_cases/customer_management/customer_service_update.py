"""Comparación, validación y predicción de cambios en el servicio del cliente."""

from datetime import datetime

from app.application.dto import ServiceFeaturesDTO
from app.application.exceptions import PredictionFailedError
from app.application.ports.analysis_repository import AnalysisRepository
from app.application.ports.predictor import Predictor
from app.domain.entities.analysis_run import AnalysisRun
from app.domain.entities.customer import Customer
from app.domain.entities.service_snapshot import ServiceSnapshot
from app.domain.value_objects.customer_status import CustomerStatus
from app.domain.value_objects.risk_level import RiskLevel
from app.domain.value_objects.risk_probability import RiskProbability


class CustomerServiceUpdate:
    """Aplica las reglas para saber si el servicio y el riesgo siguen vigentes."""

    _NUMERIC_FIELDS = (
        "account_length",
        "number_vmail_messages",
        "total_day_minutes",
        "total_day_calls",
        "total_eve_minutes",
        "total_eve_calls",
        "total_night_minutes",
        "total_night_calls",
        "total_intl_minutes",
        "total_intl_calls",
        "customer_service_calls",
    )
    _CATEGORICAL_FIELDS = ("state", "international_plan", "voice_mail_plan")

    def __init__(self, predictor: Predictor) -> None:
        self._predictor = predictor

    @classmethod
    def has_changed(
        cls,
        latest: ServiceSnapshot | None,
        proposed: ServiceFeaturesDTO,
    ) -> bool:
        """Compara números por valor y categorías sin distinguir mayúsculas."""
        if latest is None:
            return True
        numeric_changed = any(
            getattr(latest, field) != getattr(proposed, field)
            for field in cls._NUMERIC_FIELDS
        )
        categorical_changed = any(
            getattr(latest, field).casefold() != getattr(proposed, field).casefold()
            for field in cls._CATEGORICAL_FIELDS
        )
        return numeric_changed or categorical_changed

    @staticmethod
    def validate(customer_id: int, service: ServiceFeaturesDTO, captured_at: datetime) -> None:
        """Delega al Domain la validación de las catorce variables de servicio."""
        ServiceSnapshot(
            customer_id=customer_id,
            captured_at=captured_at,
            account_length=service.account_length,
            number_vmail_messages=service.number_vmail_messages,
            total_day_minutes=service.total_day_minutes,
            total_day_calls=service.total_day_calls,
            total_eve_minutes=service.total_eve_minutes,
            total_eve_calls=service.total_eve_calls,
            total_night_minutes=service.total_night_minutes,
            total_night_calls=service.total_night_calls,
            total_intl_minutes=service.total_intl_minutes,
            total_intl_calls=service.total_intl_calls,
            customer_service_calls=service.customer_service_calls,
            state=service.state,
            international_plan=service.international_plan,
            voice_mail_plan=service.voice_mail_plan,
        )

    @staticmethod
    def risk_is_stale(
        current: Customer,
        proposed_status: CustomerStatus,
        service_changed: bool,
    ) -> bool:
        """Determina la vigencia tras baja, reactivación o recálculo del servicio."""
        if proposed_status is CustomerStatus.CHURNED:
            return True
        if service_changed:
            return False
        if current.status is CustomerStatus.CHURNED:
            return True
        return current.risk_stale

    def predict_and_create_run(
        self,
        service: ServiceFeaturesDTO,
        created_at: datetime,
        analyses: AnalysisRepository,
    ) -> tuple[RiskProbability, RiskLevel, int]:
        """Predice con el DTO de servicio y crea metadatos de esa ejecución."""
        try:
            probabilities = tuple(self._predictor.predict_many((service,)))
            if len(probabilities) != 1 or not isinstance(
                probabilities[0], RiskProbability
            ):
                raise PredictionFailedError(
                    "El predictor no devolvió una probabilidad válida."
                )
            probability = RiskProbability(probabilities[0].value)
            level = RiskLevel.from_probability(probability)
            metadata = self._predictor.metadata
        except PredictionFailedError:
            raise
        except Exception as error:
            raise PredictionFailedError(
                "No se pudo recalcular el riesgo del cliente."
            ) from error

        run = analyses.create_run(
            AnalysisRun(
                created_at=created_at,
                source="Edición de ficha",
                model_artifact=metadata.model_artifact,
                sklearn_version=metadata.sklearn_version,
            )
        )
        if run.analysis_id is None:
            raise PredictionFailedError(
                "El repositorio no asignó identificador a la ejecución del análisis."
            )
        return probability, level, run.analysis_id
