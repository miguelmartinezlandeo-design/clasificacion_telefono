"""Caso de uso que vuelve a calcular el riesgo con la última captura guardada."""

from dataclasses import replace
from datetime import datetime, timezone

from app.application.dto import RiskAssessmentDTO, ServiceFeaturesDTO
from app.application.exceptions import (
    CustomerNotFoundError,
    InactiveCustomerError,
    PredictionFailedError,
    ServiceSnapshotNotFoundError,
)
from app.application.ports.predictor import Predictor
from app.application.ports.unit_of_work import UnitOfWork
from app.domain.entities.analysis_run import AnalysisRun
from app.domain.entities.prediction import Prediction
from app.domain.entities.service_snapshot import ServiceSnapshot
from app.domain.value_objects.customer_status import CustomerStatus
from app.domain.value_objects.risk_level import RiskLevel
from app.domain.value_objects.risk_probability import RiskProbability


class RecalculateRisk:
    """Guarda una predicción nueva sin cambiar la captura ni el historial previo."""

    def __init__(self, unit_of_work: UnitOfWork, predictor: Predictor) -> None:
        self._unit_of_work = unit_of_work
        self._predictor = predictor

    def execute(self, customer_id: int) -> RiskAssessmentDTO:
        """Predice desde la última captura y guarda ejecución y predicción en una UoW."""
        with self._unit_of_work as unit_of_work:
            customer = unit_of_work.customers.get_by_id(customer_id)
            if customer is None:
                raise CustomerNotFoundError(
                    f"No existe el cliente con ID {customer_id}.",
                    context={"customer_id": customer_id},
                )
            if customer.status is not CustomerStatus.ACTIVE:
                raise InactiveCustomerError(
                    "Solo se puede recalcular el riesgo de clientes activos.",
                    context={"customer_id": customer_id},
                )

            snapshot = unit_of_work.customers.get_latest_snapshot(customer_id)
            if snapshot is None:
                raise ServiceSnapshotNotFoundError(
                    "El cliente no tiene una captura de servicio para calcular el riesgo.",
                    context={"customer_id": customer_id},
                )
            if snapshot.snapshot_id is None:
                raise ServiceSnapshotNotFoundError(
                    "La última captura no tiene un identificador persistido.",
                    context={"customer_id": customer_id},
                )

            try:
                service = self._service_from_snapshot(snapshot)
                results = tuple(self._predictor.predict_many((service,)))
                if len(results) != 1 or not isinstance(results[0], RiskProbability):
                    raise PredictionFailedError(
                        "El predictor debe devolver una probabilidad válida para el cliente."
                    )
                probability = RiskProbability(results[0].value)
                level = RiskLevel.from_probability(probability)
                metadata = self._predictor.metadata
            except PredictionFailedError:
                raise
            except Exception as error:
                raise PredictionFailedError(
                    "No se pudo recalcular el riesgo del cliente."
                ) from error

            now = datetime.now(timezone.utc)
            run = unit_of_work.analyses.create_run(
                AnalysisRun(
                    created_at=now,
                    source="Recalcular ficha",
                    model_artifact=metadata.model_artifact,
                    sklearn_version=metadata.sklearn_version,
                )
            )
            if run.analysis_id is None:
                raise PredictionFailedError(
                    "El repositorio no asignó identificador a la ejecución del análisis."
                )

            # El cambio de vigencia y la nueva predicción comparten una transacción.
            unit_of_work.customers.save(replace(customer, risk_stale=False))
            prediction = Prediction(
                customer_id=customer.customer_id,
                snapshot_id=snapshot.snapshot_id,
                analysis_id=run.analysis_id,
                probability=probability,
                level=level,
            )
            saved = tuple(unit_of_work.analyses.save_predictions((prediction,)))
            if len(saved) != 1:
                raise PredictionFailedError(
                    "El repositorio no guardó la predicción recalculada."
                )

            unit_of_work.commit()

        return RiskAssessmentDTO(
            customer_id=customer.customer_id,
            probability=probability,
            level=level,
            analysis_id=run.analysis_id,
            snapshot_id=snapshot.snapshot_id,
        )

    @staticmethod
    def _service_from_snapshot(snapshot: ServiceSnapshot) -> ServiceFeaturesDTO:
        """Copia las catorce variables de la captura al DTO aceptado por Predictor."""
        return ServiceFeaturesDTO(
            account_length=snapshot.account_length,
            number_vmail_messages=snapshot.number_vmail_messages,
            total_day_minutes=snapshot.total_day_minutes,
            total_day_calls=snapshot.total_day_calls,
            total_eve_minutes=snapshot.total_eve_minutes,
            total_eve_calls=snapshot.total_eve_calls,
            total_night_minutes=snapshot.total_night_minutes,
            total_night_calls=snapshot.total_night_calls,
            total_intl_minutes=snapshot.total_intl_minutes,
            total_intl_calls=snapshot.total_intl_calls,
            customer_service_calls=snapshot.customer_service_calls,
            state=snapshot.state,
            international_plan=snapshot.international_plan,
            voice_mail_plan=snapshot.voice_mail_plan,
        )
