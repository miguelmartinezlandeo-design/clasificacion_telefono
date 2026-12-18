"""Caso de uso para recuperar la ficha y su historial completo."""

from dataclasses import replace

from app.application.dto import CustomerDetailDTO
from app.application.exceptions import CustomerNotFoundError
from app.application.ports.analysis_repository import AnalysisRepository
from app.application.ports.customer_repository import CustomerRepository


class GetCustomerDetail:
    """Combina la ficha y capturas con las predicciones y ejecuciones históricas."""

    def __init__(
        self,
        customer_repository: CustomerRepository,
        analysis_repository: AnalysisRepository,
    ) -> None:
        self._customer_repository = customer_repository
        self._analysis_repository = analysis_repository

    def execute(self, customer_id: int) -> CustomerDetailDTO:
        """Devuelve la ficha con las relaciones históricas, o un error de Application."""
        detail = self._customer_repository.get_detail(customer_id)
        if detail is None:
            raise CustomerNotFoundError(f"No existe el cliente con ID {customer_id}.")

        history = tuple(self._analysis_repository.get_customer_history(customer_id))
        return replace(detail, history=history)
