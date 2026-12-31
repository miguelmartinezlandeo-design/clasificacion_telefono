"""Caso de uso de previsualización de riesgo sin persistencia."""

from app.application.dto import PreviewRiskRequestDTO, RiskAssessmentDTO
from app.application.exceptions import (
    CustomerNotFoundError,
    InvalidAnalysisInputError,
    PredictionFailedError,
)
from app.application.ports.customer_repository import CustomerRepository
from app.application.ports.predictor import Predictor
from app.domain.value_objects.customer_status import CustomerStatus
from app.domain.value_objects.risk_level import RiskLevel
from app.domain.value_objects.risk_probability import RiskProbability


class PreviewRisk:
    """Calcula un riesgo temporal sin crear ni modificar datos persistentes."""

    def __init__(self, customers: CustomerRepository, predictor: Predictor) -> None:
        self._customers = customers
        self._predictor = predictor

    def execute(self, request: PreviewRiskRequestDTO) -> RiskAssessmentDTO:
        """Comprueba la ficha y devuelve una predicción temporal si está activa."""
        customer = self._customers.get_by_id(request.customer_id)
        if customer is None:
            raise CustomerNotFoundError(
                f"No existe el cliente con ID {request.customer_id}.",
                context={"customer_id": request.customer_id},
            )

        if not isinstance(request.proposed_status, CustomerStatus):
            raise InvalidAnalysisInputError("El estado propuesto no es válido.")

        # Una baja propuesta no necesita modelo y representa ausencia de riesgo.
        if request.proposed_status is CustomerStatus.CHURNED:
            return RiskAssessmentDTO(
                customer_id=customer.customer_id,
                probability=None,
                level=None,
            )

        try:
            # El DTO de servicio contiene solo las catorce variables predictivas.
            results = tuple(self._predictor.predict_many((request.service,)))
            if len(results) != 1 or not isinstance(results[0], RiskProbability):
                raise PredictionFailedError(
                    "El predictor debe devolver una probabilidad válida para el cliente."
                )

            probability = RiskProbability(results[0].value)
            level = RiskLevel.from_probability(probability)
        except PredictionFailedError:
            raise
        except Exception as error:
            raise PredictionFailedError(
                "No se pudo calcular el riesgo del cliente."
            ) from error

        return RiskAssessmentDTO(
            customer_id=customer.customer_id,
            probability=probability,
            level=level,
        )
