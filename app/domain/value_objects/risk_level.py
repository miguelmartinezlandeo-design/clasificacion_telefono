"""Clasificación única de probabilidades en niveles de riesgo."""

from enum import Enum

from app.domain.exceptions import DomainError
from app.domain.value_objects.risk_probability import RiskProbability


# Estos son los únicos umbrales usados para clasificar el riesgo.
LOW_RISK_CUTOFF = 0.30
HIGH_RISK_CUTOFF = 0.70


class RiskLevel(str, Enum):
    """Nivel general de riesgo de abandono."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"

    @classmethod
    def _missing_(cls, value: object) -> "RiskLevel":
        """Rechaza categorías que no formen parte del dominio."""
        raise DomainError(f"Nivel de riesgo no válido: {value!r}.")

    @classmethod
    def from_probability(cls, probability: RiskProbability) -> "RiskLevel":
        """Clasifica una probabilidad con los cortes definitivos del negocio."""
        if not isinstance(probability, RiskProbability):
            raise DomainError("La clasificación requiere un objeto RiskProbability.")

        if probability.value > HIGH_RISK_CUTOFF:
            return cls.HIGH
        if probability.value >= LOW_RISK_CUTOFF:
            return cls.MEDIUM
        return cls.LOW
