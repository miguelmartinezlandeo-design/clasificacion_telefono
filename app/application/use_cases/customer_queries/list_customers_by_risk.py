"""Caso de uso para listar clientes filtrados por nivel de riesgo."""

from app.application.dto import CustomerSearchItemDTO
from app.application.exceptions import InvalidAnalysisInputError
from app.application.ports.customer_repository import CustomerRepository
from app.domain.exceptions import DomainError
from app.domain.value_objects.risk_level import RiskLevel


class ListCustomersByRisk:
    """Obtiene clientes de un nivel de riesgo desde el repositorio."""

    def __init__(self, customer_repository: CustomerRepository) -> None:
        self._customer_repository = customer_repository

    def execute(
        self,
        level: RiskLevel,
        analysis_id: int | None = None,
        query: str | None = None,
    ) -> tuple[CustomerSearchItemDTO, ...]:
        """Lista clientes para un nivel de riesgo y filtros opcionales."""
        if not isinstance(level, RiskLevel):
            raise DomainError("El nivel de riesgo indicado no es válido.")

        if analysis_id is not None and (
            isinstance(analysis_id, bool)
            or not isinstance(analysis_id, int)
            or analysis_id <= 0
        ):
            raise InvalidAnalysisInputError(
                "El identificador de análisis debe ser un entero positivo.",
                context={"analysis_id": analysis_id},
            )

        normalized_query: str | None = None
        if query is not None:
            if not isinstance(query, str):
                raise InvalidAnalysisInputError(
                    "El texto de búsqueda debe ser una cadena.",
                    context={"query": query},
                )
            stripped = query.strip()
            normalized_query = stripped if stripped else None

        return tuple(
            self._customer_repository.list_by_risk(
                level=level,
                analysis_id=analysis_id,
                query=normalized_query,
            )
        )
