"""Caso de uso de búsqueda y métricas agregadas de clientes."""

from collections.abc import Sequence

from app.application.dto import (
    CustomerSearchCriteriaDTO,
    CustomerSearchItemDTO,
    CustomerSearchResultDTO,
    RiskCountDTO,
)
from app.application.ports.customer_repository import CustomerRepository
from app.domain.value_objects.customer_status import CustomerStatus
from app.domain.value_objects.risk_level import RiskLevel
from app.domain.value_objects.risk_probability import RiskProbability


class SearchCustomers:
    """Busca con los criterios existentes y resume las coincidencias."""

    def __init__(self, customer_repository: CustomerRepository) -> None:
        self._customer_repository = customer_repository

    def execute(self, criteria: CustomerSearchCriteriaDTO) -> CustomerSearchResultDTO:
        """Devuelve las fichas y métricas de riesgo de clientes activos puntuados."""
        customers = tuple(self._customer_repository.search(criteria))
        active = tuple(
            item for item in customers if item.customer.status is CustomerStatus.ACTIVE
        )
        scored = tuple(
            item for item in active if item.probability is not None and item.level is not None
        )

        distribution = tuple(
            self._count_level(level, scored) for level in (
                RiskLevel.HIGH, RiskLevel.MEDIUM, RiskLevel.LOW
            )
        )
        average = (
            sum(item.probability.value for item in scored) / len(scored)
            if scored else 0.0
        )

        return CustomerSearchResultDTO(
            criteria=criteria,
            total_count=len(customers),
            active_count=len(active),
            churned_count=len(customers) - len(active),
            scored_active_count=len(scored),
            active_without_score_count=len(active) - len(scored),
            # La interfaz actual muestra el promedio con una décima de porcentaje.
            average_probability=RiskProbability(round(average, 3)),
            risk_distribution=distribution,
            customers=customers,
        )

    @staticmethod
    def _count_level(
        level: RiskLevel, customers: Sequence[CustomerSearchItemDTO]
    ) -> RiskCountDTO:
        """Cuenta el nivel informado por Domain y calcula su porcentaje del grupo."""
        count = sum(item.level is level for item in customers)
        percentage = round(count / len(customers) * 100, 1) if customers else 0.0
        return RiskCountDTO(level=level, count=count, percentage=percentage)
