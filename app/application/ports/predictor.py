"""Contrato para consultar el modelo predictivo sin exponer su librería."""

from typing import Protocol, Sequence, runtime_checkable

from app.application.dto import PredictorMetadataDTO, ServiceFeaturesDTO
from app.domain.value_objects.risk_probability import RiskProbability


@runtime_checkable
class Predictor(Protocol):
    """Predice riesgo usando exclusivamente variables de servicio."""

    @property
    def metadata(self) -> PredictorMetadataDTO:
        """Identifica el artefacto y la versión utilizados."""
        ...

    def predict_many(
        self, features: Sequence[ServiceFeaturesDTO]
    ) -> Sequence[RiskProbability]:
        """Devuelve una probabilidad por cada fila, en el mismo orden."""
        ...
