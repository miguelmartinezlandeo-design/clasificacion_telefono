"""Probabilidad de abandono dentro del intervalo permitido."""

from dataclasses import dataclass
from math import isfinite
from numbers import Real

from app.domain.exceptions import DomainError


@dataclass(frozen=True)
class RiskProbability:
    """Probabilidad entre cero y uno, ambos incluidos."""

    value: float

    def __post_init__(self) -> None:
        if isinstance(self.value, bool) or not isinstance(self.value, Real):
            raise DomainError("La probabilidad debe ser un número real.")

        normalized = float(self.value)
        if not isfinite(normalized) or not 0 <= normalized <= 1:
            raise DomainError("La probabilidad debe estar entre 0 y 1.")

        object.__setattr__(self, "value", normalized)
