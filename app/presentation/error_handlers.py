"""Traducción de errores de Domain y Application a respuestas HTTP."""

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from app.application.exceptions import (
    AmbiguousCustomerMatchError,
    ApplicationError,
    BatchAnalysisError,
    CustomerNotFoundError,
    InactiveCustomerError,
    InvalidAnalysisInputError,
    MatchConfirmationRequiredError,
    PredictionFailedError,
    ServiceSnapshotNotFoundError,
)
from app.application.ports.predictor import PredictorInputError
from app.domain.exceptions import DomainError


def http_exception_from_error(error: Exception) -> HTTPException:
    """Convierte errores del dominio, puertos o casos de uso en HTTPException."""
    if isinstance(error, CustomerNotFoundError):
        return HTTPException(status_code=404, detail=str(error))

    if isinstance(error, AmbiguousCustomerMatchError):
        return HTTPException(
            status_code=409,
            detail={
                "code": "AMBIGUOUS_CONTACT",
                "message": str(error),
            },
        )

    if isinstance(error, MatchConfirmationRequiredError):
        return HTTPException(
            status_code=409,
            detail={
                "code": "MATCH_CONFIRMATION_REQUIRED",
                "message": str(error),
                "matches": error.context.get("matches", []),
            },
        )

    if isinstance(error, InactiveCustomerError):
        return HTTPException(status_code=409, detail=str(error))

    if isinstance(error, InvalidAnalysisInputError):
        # Las colisiones de teléfono, correo o número externo en edición devuelven 409.
        if error.context.get("field") in {
            "phone",
            "email",
            "company_customer_number",
        } and "pertenece a otra ficha" in str(error):
            return HTTPException(status_code=409, detail=str(error))
        return HTTPException(status_code=400, detail=str(error))

    if isinstance(
        error,
        (
            ServiceSnapshotNotFoundError,
            BatchAnalysisError,
            DomainError,
            PredictorInputError,
        ),
    ):
        return HTTPException(status_code=400, detail=str(error))

    if isinstance(error, PredictionFailedError):
        return HTTPException(status_code=500, detail=str(error))

    if isinstance(error, ApplicationError):
        return HTTPException(status_code=400, detail=str(error))

    return HTTPException(status_code=500, detail="Error interno del servidor.")


def register_exception_handlers(app: FastAPI) -> None:
    """Registra manejadores globales de Domain, Predictor y Application en FastAPI."""

    async def _handle_known_error(_request: Request, exc: Exception) -> JSONResponse:
        http_error = http_exception_from_error(exc)
        return JSONResponse(
            status_code=http_error.status_code,
            content={"detail": http_error.detail},
        )

    app.add_exception_handler(DomainError, _handle_known_error)
    app.add_exception_handler(PredictorInputError, _handle_known_error)
    app.add_exception_handler(ApplicationError, _handle_known_error)
