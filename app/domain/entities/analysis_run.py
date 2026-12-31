"""Metadatos y reglas de una ejecución general del análisis."""

from dataclasses import dataclass, field
from datetime import datetime

from app.domain.exceptions import DomainError
from app.domain.value_objects.risk_level import (
    HIGH_RISK_CUTOFF,
    LOW_RISK_CUTOFF,
)
from app.domain.value_objects.risk_probability import RiskProbability


@dataclass(frozen=True)
# dataclass se utiliza para crear clases inmutables con atributos definidos.
class AnalysisRun:
    """Ejecución que conserva el origen y la versión del modelo utilizado."""

    created_at: datetime
    source: str
    model_artifact: str
    sklearn_version: str
    analysis_id: int | None = None
    low_risk_cutoff: RiskProbability = field(
        default_factory=lambda: RiskProbability(LOW_RISK_CUTOFF)
    )
    high_risk_cutoff: RiskProbability = field(
        default_factory=lambda: RiskProbability(HIGH_RISK_CUTOFF)
    )
    horizon: str = "general"

    def __post_init__(self) -> None:
        if not isinstance(self.created_at, datetime):
            raise DomainError("La ejecución necesita una fecha y hora válidas.")
        if self.analysis_id is not None and (
            isinstance(self.analysis_id, bool)
            or not isinstance(self.analysis_id, int)
            or self.analysis_id <= 0
        ):
            raise DomainError("El identificador del análisis debe ser positivo.")
        if not isinstance(self.source, str) or not self.source.strip():
            raise DomainError("El origen del análisis no puede estar vacío.")
        if not isinstance(self.model_artifact, str) or not self.model_artifact.strip():
            raise DomainError("Debe indicarse el artefacto utilizado.")
        if not isinstance(self.sklearn_version, str) or not self.sklearn_version.strip():
            raise DomainError("Debe indicarse la versión de Scikit-learn.")
        if self.horizon != "general":
            raise DomainError("El horizonte de análisis debe ser general.")
        if not isinstance(self.low_risk_cutoff, RiskProbability):
            raise DomainError("El umbral inferior debe ser una probabilidad válida.")
        if not isinstance(self.high_risk_cutoff, RiskProbability):
            raise DomainError("El umbral superior debe ser una probabilidad válida.")
        if self.low_risk_cutoff.value != LOW_RISK_CUTOFF:
            raise DomainError("El umbral inferior definitivo es 0.30.")
        if self.high_risk_cutoff.value != HIGH_RISK_CUTOFF:
            raise DomainError("El umbral superior definitivo es 0.70.")
        if self.low_risk_cutoff.value >= self.high_risk_cutoff.value:
            raise DomainError("El umbral inferior debe ser menor que el superior.")
