"""Entidad que representa la ficha y el estado de un cliente."""

from dataclasses import dataclass
from datetime import date

from app.domain.exceptions import DomainError
from app.domain.value_objects.customer_status import CustomerStatus


@dataclass(frozen=True)
class Customer:
    """Ficha de cliente con coherencia entre el estado y la fecha de baja."""

    customer_id: int
    first_name: str
    last_name: str
    phone: str
    email: str
    status: CustomerStatus
    churn_date: date | None = None
    company_customer_number: str | None = None
    risk_stale: bool = False

    def __post_init__(self) -> None:
        if (
            isinstance(self.customer_id, bool)
            or not isinstance(self.customer_id, int)
            or self.customer_id <= 0
        ):
            raise DomainError("El identificador del cliente debe ser positivo.")
        self.validate_status_and_churn_date(self.status, self.churn_date)
        if not isinstance(self.risk_stale, bool):
            raise DomainError("El indicador risk_stale debe ser booleano.")
        if self.company_customer_number is not None and not isinstance(
            self.company_customer_number, str
        ):
            raise DomainError("El número externo del cliente debe ser texto.")

    @staticmethod
    def validate_status_and_churn_date(
        status: object,
        churn_date: object,
    ) -> None:
        """Valida la coherencia del ciclo de vida sin necesitar una ficha completa."""
        if not isinstance(status, CustomerStatus):
            raise DomainError("El estado del cliente no es válido.", field="status")
        if churn_date is not None and not isinstance(churn_date, date):
            raise DomainError("La fecha de baja debe ser una fecha válida.", field="churn_date")
        if status is CustomerStatus.ACTIVE and churn_date is not None:
            raise DomainError(
                "Un cliente activo no puede tener fecha de baja.",
                field="churn_date",
            )
        if status is CustomerStatus.CHURNED and churn_date is None:
            raise DomainError(
                "Un cliente dado de baja necesita fecha de baja.",
                field="churn_date",
            )
