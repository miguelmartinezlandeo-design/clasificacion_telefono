"""Resultado de riesgo asociado a cliente, captura y ejecución."""

from dataclasses import dataclass

from app.domain.exceptions import DomainError
from app.domain.value_objects.risk_level import RiskLevel
from app.domain.value_objects.risk_probability import RiskProbability


@dataclass(frozen=True)
class Prediction:
    """Probabilidad y nivel calculados para una captura de un cliente."""

    customer_id: int
    snapshot_id: int
    analysis_id: int
    probability: RiskProbability
    level: RiskLevel
    prediction_id: int | None = None

    def __post_init__(self) -> None:
        for field_name in ("customer_id", "snapshot_id", "analysis_id"):
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise DomainError(f"{field_name} debe ser un identificador positivo.")
        if self.prediction_id is not None and (
            isinstance(self.prediction_id, bool)
            or not isinstance(self.prediction_id, int)
            or self.prediction_id <= 0
        ):
            raise DomainError("El identificador de predicción debe ser positivo.")
        if not isinstance(self.probability, RiskProbability):
            raise DomainError("La predicción necesita una probabilidad válida.")
        if not isinstance(self.level, RiskLevel):
            raise DomainError("La predicción necesita un nivel de riesgo válido.")

        # La entidad delega la clasificación para no duplicar los umbrales.
        expected_level = RiskLevel.from_probability(self.probability)
        if self.level is not expected_level:
            raise DomainError("El nivel no corresponde con la probabilidad indicada.")
