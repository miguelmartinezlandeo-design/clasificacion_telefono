"""Contrato de persistencia y consulta de ejecuciones y predicciones."""

from typing import Protocol, Sequence, runtime_checkable

from app.application.dto import CustomerSummaryDTO, PredictionHistoryItemDTO
from app.domain.entities.analysis_run import AnalysisRun
from app.domain.entities.prediction import Prediction


@runtime_checkable
class AnalysisRepository(Protocol):
    """Operaciones para conservar análisis, predicciones y sus resúmenes."""

    def create_run(self, analysis_run: AnalysisRun) -> AnalysisRun:
        """Guarda una ejecución y devuelve su identificador asignado."""
        ...

    def save_predictions(self, predictions: Sequence[Prediction]) -> Sequence[Prediction]:
        """Guarda predicciones y devuelve las entidades con sus IDs asignados."""
        ...

    def get_run(self, analysis_id: int) -> AnalysisRun | None:
        """Busca los metadatos de una ejecución."""
        ...

    def get_current_summary(self) -> CustomerSummaryDTO:
        """Devuelve el resumen de las puntuaciones vigentes de la base."""
        ...

    def get_run_summary(self, analysis_id: int) -> CustomerSummaryDTO | None:
        """Devuelve el resumen de una ejecución concreta."""
        ...

    def get_customer_history(
        self, customer_id: int
    ) -> Sequence[PredictionHistoryItemDTO]:
        """Devuelve el historial del cliente con sus capturas y ejecuciones."""
        ...
