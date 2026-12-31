"""Caso de uso que coordina análisis, validación y persistencia de clientes."""

from typing import Sequence

from app.application.dto import AnalysisResultDTO, AnalyzeCustomersDTO, CustomerRiskResultDTO, RiskCountDTO
from app.application.exceptions import InvalidAnalysisInputError, PredictionFailedError
from app.application.ports.predictor import Predictor
from app.application.ports.unit_of_work import UnitOfWork
from app.application.use_cases.customer_analysis.analysis_persistence import AnalysisPersistence
from app.application.use_cases.customer_analysis.analyze_customers_support import (
    BatchValidator,
    PersistenceResult,
    identity_is_complete,
    normalize_profile,
)
from app.domain.value_objects.customer_status import CustomerStatus
from app.domain.value_objects.risk_level import RiskLevel
from app.domain.value_objects.risk_probability import RiskProbability


class AnalyzeCustomers:
    """Coordina la predicción del lote y prepara su respuesta de Application."""

    def __init__(self, predictor: Predictor, unit_of_work: UnitOfWork) -> None:
        self._predictor = predictor
        self._persistence = AnalysisPersistence(unit_of_work, predictor)

    def execute(self, request: AnalyzeCustomersDTO) -> AnalysisResultDTO:
        """Analiza filas activas y persiste solo perfiles con identidad completa."""
        if not request.records:
            raise InvalidAnalysisInputError("El análisis debe contener al menos una fila.")

        profiles = tuple(normalize_profile(record.profile) for record in request.records)
        active_indexes = tuple(
            index
            for index, profile in enumerate(profiles)
            if profile.status is CustomerStatus.ACTIVE
        )
        probabilities, levels = self._predict(request, active_indexes)
        persistable_indexes = tuple(
            index for index, profile in enumerate(profiles) if identity_is_complete(profile)
        )

        persistence = PersistenceResult(customer_ids={}, snapshot_ids={})
        if persistable_indexes:
            BatchValidator.validate(request, profiles, persistable_indexes)
            persistence = self._persistence.execute(
                request, profiles, persistable_indexes, active_indexes, probabilities, levels
            )

        return self._build_result(
            request,
            active_indexes,
            probabilities,
            levels,
            len(profiles) - len(persistable_indexes),
            bool(persistable_indexes),
            persistence,
        )

    def _predict(
        self,
        request: AnalyzeCustomersDTO,
        active_indexes: tuple[int, ...],
    ) -> tuple[tuple[RiskProbability, ...], tuple[RiskLevel, ...]]:
        """Predice solo clientes activos y delega la clasificación al Domain."""
        if not active_indexes:
            return (), ()

        services = tuple(request.records[index].service for index in active_indexes)
        try:
            probabilities = tuple(self._predictor.predict_many(services))
            if len(probabilities) != len(services):
                raise PredictionFailedError(
                    "El predictor no devolvió una probabilidad por cada cliente activo.",
                    context={"expected": len(services), "received": len(probabilities)},
                )
            if any(not isinstance(item, RiskProbability) for item in probabilities):
                raise PredictionFailedError(
                    "El predictor devolvió valores que no son RiskProbability."
                )
            levels = tuple(RiskLevel.from_probability(item) for item in probabilities)
        except PredictionFailedError:
            raise
        except Exception as error:
            raise PredictionFailedError(
                "No se pudo calcular el riesgo de los clientes activos."
            ) from error
        return probabilities, levels

    @staticmethod
    def _build_result(
        request: AnalyzeCustomersDTO,
        active_indexes: tuple[int, ...],
        probabilities: tuple[RiskProbability, ...],
        levels: tuple[RiskLevel, ...],
        temporary_rows: int,
        persistent: bool,
        persistence: PersistenceResult,
    ) -> AnalysisResultDTO:
        """Construye métricas y resultados por cada cliente activo."""
        distribution = AnalyzeCustomers._distribution(levels)
        average = (
            RiskProbability(round(sum(item.value for item in probabilities) / len(probabilities), 3))
            if probabilities
            else RiskProbability(0)
        )
        high_count = next(item.count for item in distribution if item.level is RiskLevel.HIGH)
        high_percentage = next(
            item.percentage for item in distribution if item.level is RiskLevel.HIGH
        )
        client_results = tuple(
            CustomerRiskResultDTO(
                row_number=request.records[index].row_number,
                probability=probabilities[position],
                level=levels[position],
                customer_id=persistence.customer_ids.get(index),
            )
            for position, index in enumerate(active_indexes)
        )
        return AnalysisResultDTO(
            analysis_id=persistence.analysis_id,
            source_label=request.source_label,
            total_clients=len(probabilities),
            risk_distribution=distribution,
            high_risk_count=high_count,
            high_risk_percentage=high_percentage,
            average_probability=average,
            created_customers=persistence.created_customers,
            updated_customers=persistence.updated_customers,
            saved_snapshots=persistence.created_customers + persistence.updated_customers,
            saved_predictions=persistence.saved_predictions,
            temporary_rows=temporary_rows,
            churned_saved=persistence.churned_saved,
            persistent=persistent,
            client_results=client_results,
        )

    @staticmethod
    def _distribution(levels: Sequence[RiskLevel]) -> tuple[RiskCountDTO, ...]:
        """Resume los niveles sin volver a implementar los umbrales de Domain."""
        return tuple(
            RiskCountDTO(
                level=level,
                count=sum(result is level for result in levels),
                percentage=(
                    round(sum(result is level for result in levels) / len(levels) * 100, 1)
                    if levels
                    else 0.0
                ),
            )
            for level in (RiskLevel.HIGH, RiskLevel.MEDIUM, RiskLevel.LOW)
        )
