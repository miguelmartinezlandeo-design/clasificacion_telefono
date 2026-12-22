"""Errores de Application que no dependen de la interfaz HTTP."""

from collections.abc import Mapping
from typing import ClassVar


class ApplicationError(Exception):
    """Error de un caso de uso con un código y contexto opcional."""

    code: ClassVar[str] = "application_error"

    def __init__(
        self,
        message: str,
        *,
        context: Mapping[str, object] | None = None,
    ) -> None:
        super().__init__(message)
        self.context = dict(context or {})


class CustomerNotFoundError(ApplicationError):
    """Indica que no existe la ficha de cliente solicitada."""

    code = "customer_not_found"


class InactiveCustomerError(ApplicationError):
    """Indica que una operación de riesgo requiere un cliente activo."""

    code = "inactive_customer"


class ServiceSnapshotNotFoundError(ApplicationError):
    """Indica que el cliente no tiene una captura de servicio para predecir."""

    code = "service_snapshot_not_found"


class PredictionFailedError(ApplicationError):
    """Indica que el predictor no pudo producir un resultado válido."""

    code = "prediction_failed"


class InvalidAnalysisInputError(ApplicationError):
    """Indica que los datos del análisis incumplen una validación de Application."""

    code = "invalid_analysis_input"


class AmbiguousCustomerMatchError(ApplicationError):
    """Indica que los datos de contacto apuntan a más de un cliente."""

    code = "ambiguous_customer_match"


class MatchConfirmationRequiredError(ApplicationError):
    """Indica que una coincidencia por teléfono o correo necesita confirmación."""

    code = "match_confirmation_required"


class BatchAnalysisError(ApplicationError):
    """Indica que un lote no puede procesarse de forma completa y segura."""

    code = "batch_analysis_error"

