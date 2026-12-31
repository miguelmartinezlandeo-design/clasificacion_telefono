"""Estados válidos para una ficha de cliente."""

from enum import Enum

from app.domain.exceptions import DomainError


class CustomerStatus(str, Enum):
    """Estado actual de la relación del cliente con la compañía."""

    ACTIVE = "active"
    CHURNED = "churned"

    @classmethod
    def _missing_(cls, value: object) -> "CustomerStatus":
        """Convierte estados desconocidos en un error propio del dominio."""
        raise DomainError(f"Estado de cliente no válido: {value!r}.")
