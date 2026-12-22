"""Caso de uso para cambiar el estado de un cliente entre activo y baja."""

from datetime import date

from app.application.exceptions import CustomerNotFoundError
from app.application.ports.unit_of_work import UnitOfWork
from app.domain.entities.customer import Customer
from app.domain.exceptions import DomainError
from app.domain.value_objects.customer_status import CustomerStatus


class ChangeCustomerStatus:
    """Actualiza el estado y la fecha de baja conservando identidad e historial."""

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        self._unit_of_work = unit_of_work

    def execute(
        self,
        customer_id: int,
        status: CustomerStatus,
        churn_date: date | None = None,
    ) -> Customer:
        """Cambia el estado del cliente dentro de una única transacción."""
        if not isinstance(status, CustomerStatus):
            raise DomainError("El estado de cliente no es válido.")

        with self._unit_of_work as unit_of_work:
            current = unit_of_work.customers.get_by_id(customer_id)
            if current is None:
                raise CustomerNotFoundError(
                    f"No existe el cliente con ID {customer_id}.",
                    context={"customer_id": customer_id},
                )

            if status is CustomerStatus.CHURNED or current.status is CustomerStatus.CHURNED:
                next_risk_stale = True
            else:
                next_risk_stale = current.risk_stale

            updated = Customer(
                customer_id=current.customer_id,
                first_name=current.first_name,
                last_name=current.last_name,
                phone=current.phone,
                email=current.email,
                status=status,
                churn_date=churn_date,
                company_customer_number=current.company_customer_number,
                risk_stale=next_risk_stale,
            )

            saved = unit_of_work.customers.save(updated)
            unit_of_work.commit()

        return saved
