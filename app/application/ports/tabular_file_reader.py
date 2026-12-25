"""Contrato para leer CSV y Excel sin exponer Pandas u OpenPyXL."""

from typing import Protocol, runtime_checkable

from app.application.dto import ParsedCustomerFileDTO


@runtime_checkable
class TabularFileReader(Protocol):
    """Convierte el contenido de un archivo en filas normalizadas."""

    def read(self, content: bytes, filename: str) -> ParsedCustomerFileDTO:
        """Lee un archivo tabular; la implementación valida formato y tamaño."""
        ...
