"""Persistencia transaccional del análisis de clientes."""

from dataclasses import replace
from datetime import datetime, timezone

from app.application.dto import AnalyzeCustomersDTO, CustomerProfileDTO
from app.application.exceptions import BatchAnalysisError
from app.application.ports.predictor import Predictor
from app.application.ports.unit_of_work import UnitOfWork
from app.application.use_cases.customer_analysis.analyze_customers_support import (
    CustomerMatchResolver,
    PersistenceResult,
)
from app.domain.entities.analysis_run import AnalysisRun
from app.domain.entities.prediction import Prediction
from app.domain.value_objects.customer_status import CustomerStatus
from app.domain.value_objects.risk_level import RiskLevel
from app.domain.value_objects.risk_probability import RiskProbability


class AnalysisPersistence:
    """Coordina la persistencia completa del análisis dentro de una transacción."""

    def __init__(self, unit_of_work: UnitOfWork, predictor: Predictor) -> None:
        self._unit_of_work = unit_of_work
        self._predictor = predictor

    def execute(
        self,
        request: AnalyzeCustomersDTO,
        profiles: tuple[CustomerProfileDTO, ...],
        persistable_indexes: tuple[int, ...],
        active_indexes: tuple[int, ...],
        probabilities: tuple[RiskProbability, ...],
        levels: tuple[RiskLevel, ...],
    ) -> PersistenceResult:
        """Guarda perfiles, capturas, ejecución y predicciones de forma atómica."""
        position_by_index = {
            index: position for position, index in enumerate(active_indexes)
        }
        now = datetime.now(timezone.utc)
        customer_ids: dict[int, int] = {}
        snapshot_ids: dict[int, int] = {}
        created = 0
        updated = 0
        churned = 0
        analysis_id = None
        saved_predictions = 0

        # UnitOfWork se encarga de revertir al salir con una excepción.
        with self._unit_of_work as unit_of_work:
            matches = CustomerMatchResolver.resolve(
                request, profiles, persistable_indexes, unit_of_work
            )
            for index in persistable_indexes:
                profile = profiles[index]
                existing = matches.get(index)
                if existing is None:
                    customer = unit_of_work.customers.create(profile)
                    created += 1
                else:
                    customer = unit_of_work.customers.save(
                        replace(
                            existing,
                            company_customer_number=(
                                profile.company_customer_number
                                or existing.company_customer_number
                            ),
                            first_name=profile.first_name or "",
                            last_name=profile.last_name or "",
                            phone=profile.phone or "",
                            email=profile.email or "",
                            status=profile.status,
                            churn_date=profile.churn_date,
                        )
                    )
                    updated += 1

                customer_ids[index] = customer.customer_id
                snapshot = unit_of_work.customers.add_snapshot(
                    customer.customer_id,
                    request.records[index].service,
                    now,
                )
                if snapshot.snapshot_id is not None:
                    snapshot_ids[index] = snapshot.snapshot_id
                if profile.status is CustomerStatus.CHURNED:
                    churned += 1

            predicted_indexes = tuple(
                index for index in persistable_indexes if index in position_by_index
            )
            if predicted_indexes:
                analysis_id, saved_predictions = self._save_predictions(
                    request,
                    predicted_indexes,
                    customer_ids,
                    snapshot_ids,
                    position_by_index,
                    probabilities,
                    levels,
                    now,
                    unit_of_work,
                )

            unit_of_work.commit()

        return PersistenceResult(
            customer_ids=customer_ids,
            snapshot_ids=snapshot_ids,
            created_customers=created,
            updated_customers=updated,
            churned_saved=churned,
            analysis_id=analysis_id,
            saved_predictions=saved_predictions,
        )

    def _save_predictions(
        self,
        request: AnalyzeCustomersDTO,
        predicted_indexes: tuple[int, ...],
        customer_ids: dict[int, int],
        snapshot_ids: dict[int, int],
        position_by_index: dict[int, int],
        probabilities: tuple[RiskProbability, ...],
        levels: tuple[RiskLevel, ...],
        now: datetime,
        unit_of_work: UnitOfWork,
    ) -> tuple[int, int]:
        """Crea una ejecución y vincula cada predicción con su cliente y captura."""
        metadata = self._predictor.metadata
        run = unit_of_work.analyses.create_run(
            AnalysisRun(
                created_at=now,
                source=request.source_label,
                model_artifact=metadata.model_artifact,
                sklearn_version=metadata.sklearn_version,
            )
        )
        if run.analysis_id is None:
            raise BatchAnalysisError(
                "El repositorio no asignó identificador a la ejecución."
            )

        predictions = []
        for index in predicted_indexes:
            snapshot_id = snapshot_ids.get(index)
            if snapshot_id is None:
                raise BatchAnalysisError(
                    "El repositorio no devolvió identificador para una captura activa.",
                    context={"row_number": request.records[index].row_number},
                )
            position = position_by_index[index]
            predictions.append(
                Prediction(
                    customer_id=customer_ids[index],
                    snapshot_id=snapshot_id,
                    analysis_id=run.analysis_id,
                    probability=probabilities[position],
                    level=levels[position],
                )
            )

        persisted = tuple(unit_of_work.analyses.save_predictions(predictions))
        if len(persisted) != len(predictions):
            raise BatchAnalysisError(
                "El repositorio no guardó todas las predicciones del lote.",
                context={"expected": len(predictions), "saved": len(persisted)},
            )
        return run.analysis_id, len(persisted)
