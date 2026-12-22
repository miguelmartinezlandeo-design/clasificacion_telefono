"""Caso de uso para eliminar físicamente una ficha de cliente."""

from app.application.exceptions import CustomerNotFoundError
from app.application.ports.unit_of_work import UnitOfWork


class DeleteCustomer:
    """Coordina la eliminación de una ficha dentro de una transacción."""

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        self._unit_of_work = unit_of_work

    def execute(self, customer_id: int) -> None:
        """Elimina el cliente o lanza CustomerNotFoundError si no existe."""
        with self._unit_of_work as unit_of_work:
            deleted = unit_of_work.customers.delete(customer_id)
            if not deleted:
                raise CustomerNotFoundError(
                    f"No existe el cliente con ID {customer_id}.",
                    context={"customer_id": customer_id},
                )
            unit_of_work.commit()
