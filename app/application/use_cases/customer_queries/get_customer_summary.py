"""Caso de uso que obtiene las métricas vigentes de la cartera."""

from app.application.dto import CustomerSummaryDTO
from app.application.ports.analysis_repository import AnalysisRepository


class GetCustomerSummary:
    """Solicita al repositorio el resumen vigente definido por la aplicación."""

    def __init__(self, analysis_repository: AnalysisRepository) -> None:
        self._analysis_repository = analysis_repository

    def execute(self) -> CustomerSummaryDTO:
        """Devuelve contadores y métricas, incluso si la cartera está vacía."""
        return self._analysis_repository.get_current_summary()
    # get_current_summary es un método del repositorio que devuelve el resumen vigente de la cartera.
