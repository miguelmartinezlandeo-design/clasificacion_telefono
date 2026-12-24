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

        self.validate_service_features(
            account_length=self.account_length,
            number_vmail_messages=self.number_vmail_messages,
            total_day_minutes=self.total_day_minutes,
            total_day_calls=self.total_day_calls,
            total_eve_minutes=self.total_eve_minutes,
            total_eve_calls=self.total_eve_calls,
            total_night_minutes=self.total_night_minutes,
            total_night_calls=self.total_night_calls,
            total_intl_minutes=self.total_intl_minutes,
            total_intl_calls=self.total_intl_calls,
            customer_service_calls=self.customer_service_calls,
            state=self.state,
            international_plan=self.international_plan,
            voice_mail_plan=self.voice_mail_plan,
        )

    @staticmethod
    def validate_service_features(
        *,
        account_length: object,
        number_vmail_messages: object,
        total_day_minutes: object,
        total_day_calls: object,
        total_eve_minutes: object,
        total_eve_calls: object,
        total_night_minutes: object,
        total_night_calls: object,
        total_intl_minutes: object,
        total_intl_calls: object,
        customer_service_calls: object,
        state: object,
        international_plan: object,
        voice_mail_plan: object,
    ) -> None:
        """Valida los 14 campos de servicio sin exigir ID ni fecha de captura."""
        values = {
            "account_length": account_length,
            "number_vmail_messages": number_vmail_messages,
            "total_day_minutes": total_day_minutes,
            "total_day_calls": total_day_calls,
            "total_eve_minutes": total_eve_minutes,
            "total_eve_calls": total_eve_calls,
            "total_night_minutes": total_night_minutes,
            "total_night_calls": total_night_calls,
            "total_intl_minutes": total_intl_minutes,
            "total_intl_calls": total_intl_calls,
            "customer_service_calls": customer_service_calls,
        }

        for field_name in INTEGER_FIELDS:
            value = values[field_name]
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise DomainError(
                    f"{field_name} debe ser un entero no negativo.",
                    field=field_name,
                )

        for field_name in MINUTE_FIELDS:
            value = values[field_name]
            if not isinstance(value, Real):
                raise DomainError(
                    f"{field_name} debe ser un número no negativo.",
                    field=field_name,
                )
            if not isfinite(float(value)) or value < 0:
                raise DomainError(
                    f"{field_name} debe ser un número finito no negativo.",
                    field=field_name,
                )

        if not isinstance(state, str) or not state.strip():
            raise DomainError(
                "El estado geográfico no puede estar vacío.",
                field="state",
            )
        if not isinstance(international_plan, str) or international_plan not in {"yes", "no"}:
            raise DomainError(
                "El plan internacional debe ser yes o no.",
                field="international_plan",
            )
        if not isinstance(voice_mail_plan, str) or voice_mail_plan not in {"yes", "no"}:
            raise DomainError(
                "El plan de buzón debe ser yes o no.",
                field="voice_mail_plan",
            )
