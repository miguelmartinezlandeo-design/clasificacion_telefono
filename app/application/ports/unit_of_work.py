"""Contrato para agrupar escrituras de varios repositorios en una transacción."""

from types import TracebackType
from typing import Protocol, Self, runtime_checkable

from app.application.ports.analysis_repository import AnalysisRepository
from app.application.ports.customer_repository import CustomerRepository


@runtime_checkable
class UnitOfWork(Protocol):
    """Proporciona repositorios y confirma o revierte la operación completa."""

    customers: CustomerRepository
    analyses: AnalysisRepository

    def __enter__(self) -> Self:
        """Abre el contexto transaccional."""
        ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool | None:
        """Revierte ante una excepción y libera los recursos al salir."""
        ...

    def commit(self) -> None:
        """Confirma todas las escrituras de los repositorios."""
        ...

    def rollback(self) -> None:
        """Revierte todas las escrituras de la operación."""
        ...
