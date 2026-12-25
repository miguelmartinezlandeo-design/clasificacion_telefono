"""Captura histórica de las 14 variables de servicio del modelo."""

from dataclasses import dataclass
from datetime import datetime
from math import isfinite
from numbers import Real

from app.domain.exceptions import DomainError


# Orden original esperado por el pipeline Random Forest actual.
MODEL_FEATURES = (
    "account length",
    "number vmail messages",
    "total day minutes",
    "total day calls",
    "total eve minutes",
    "total eve calls",
    "total night minutes",
    "total night calls",
    "total intl minutes",
    "total intl calls",
    "customer service calls",
    "state",
    "international plan",
    "voice mail plan",
)

INTEGER_FIELDS = (
    "account_length",
    "number_vmail_messages",
    "total_day_calls",
    "total_eve_calls",
    "total_night_calls",
    "total_intl_calls",
    "customer_service_calls",
)

MINUTE_FIELDS = (
    "total_day_minutes",
    "total_eve_minutes",
    "total_night_minutes",
    "total_intl_minutes",
)


@dataclass(frozen=True)
class ServiceSnapshot:
    """Valores de servicio de un cliente en un momento determinado."""

    customer_id: int
    captured_at: datetime
    account_length: int
    number_vmail_messages: int
    total_day_minutes: float
    total_day_calls: int
    total_eve_minutes: float
    total_eve_calls: int
    total_night_minutes: float
    total_night_calls: int
    total_intl_minutes: float
    total_intl_calls: int
    customer_service_calls: int
    state: str
    international_plan: str
    voice_mail_plan: str
    snapshot_id: int | None = None

    def __post_init__(self) -> None:
        if (
            isinstance(self.customer_id, bool)
            or not isinstance(self.customer_id, int)
            or self.customer_id <= 0
        ):
            raise DomainError("La captura debe pertenecer a un cliente válido.")
        if self.snapshot_id is not None and (
            isinstance(self.snapshot_id, bool)
            or not isinstance(self.snapshot_id, int)
            or self.snapshot_id <= 0
        ):
            raise DomainError("El identificador de captura debe ser positivo.")
        if not isinstance(self.captured_at, datetime):
            raise DomainError("La captura necesita fecha y hora válidas.")

        for field_name in INTEGER_FIELDS:
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise DomainError(f"{field_name} debe ser un entero no negativo.")

        for field_name in MINUTE_FIELDS:
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, Real):
                raise DomainError(f"{field_name} debe ser un número no negativo.")
            if not isfinite(float(value)) or value < 0:
                raise DomainError(f"{field_name} debe ser un número finito no negativo.")

        if not isinstance(self.state, str) or not self.state.strip():
            raise DomainError("El estado geográfico no puede estar vacío.")
        if not isinstance(self.international_plan, str) or self.international_plan not in {"yes", "no"}:
            raise DomainError("El plan internacional debe ser yes o no.")
        if not isinstance(self.voice_mail_plan, str) or self.voice_mail_plan not in {"yes", "no"}:
            raise DomainError("El plan de buzón debe ser yes o no.")
