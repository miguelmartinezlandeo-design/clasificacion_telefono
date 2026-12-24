"""Pruebas del lector CSV/Excel con archivos creados en memoria."""

from __future__ import annotations

import io

import pandas as pd
import pytest

from app.application.dto import ParsedCustomerFileDTO
from app.domain.entities.service_snapshot import MODEL_FEATURES
from app.domain.value_objects.customer_status import CustomerStatus
from app.infrastructure.files.pandas_tabular_file_reader import PandasTabularFileReader


def _rows() -> list[dict[str, object]]:
    """Devuelve datos sintéticos mínimos para probar las 14 columnas."""
    first = {
        "account length": 12,
        "number vmail messages": 3,
        "total day minutes": 40.5,
        "total day calls": 20,
        "total eve minutes": 50.5,
        "total eve calls": 21,
        "total night minutes": 60.5,
        "total night calls": 22,
        "total intl minutes": 7.5,
        "total intl calls": 2,
        "customer service calls": 1,
        "state": "ks",
        "international plan": "yes",
        "voice mail plan": "no",
        "Nombre": "Ana",
        "Apellidos": "Prueba",
        "Teléfono": "5550001",
        "Correo electrónico": "ana@example.test",
        "Número de cliente compañía": "ext-1",
    }
    second = {**first, "account length": 18, "Nombre": "Luis", "Número de cliente compañía": "ext-2"}
    return [first, second]


def _csv_bytes(rows: list[dict[str, object]] | None = None) -> bytes:
    return pd.DataFrame(rows or _rows()).to_csv(index=False).encode("utf-8")


def _excel_bytes(rows: list[dict[str, object]] | None = None) -> bytes:
    stream = io.BytesIO()
    pd.DataFrame(rows or _rows()).to_excel(stream, index=False, engine="openpyxl")
    return stream.getvalue()


def test_read_csv_returns_expected_dto_and_preserves_row_order() -> None:
    result = PandasTabularFileReader().read(_csv_bytes(), "demo.csv")

    assert isinstance(result, ParsedCustomerFileDTO)
    assert result.source_label == "Archivo CSV"
    assert [record.profile.first_name for record in result.records] == ["Ana", "Luis"]
    assert [record.row_number for record in result.records] == [2, 3]
    assert result.records[0].profile.company_customer_number == "EXT-1"
    assert result.records[0].profile.status is CustomerStatus.ACTIVE
    assert result.records[0].service.state == "KS"
    assert result.records[0].service.account_length == 12
    assert result.records[0].service.total_day_minutes == 40.5
    assert tuple(
        getattr(result.records[0].service, name.replace(" ", "_"))
        for name in MODEL_FEATURES
    ) == (12, 3, 40.5, 20, 50.5, 21, 60.5, 22, 7.5, 2, 1, "KS", "yes", "no")


def test_read_excel_returns_expected_dto() -> None:
    result = PandasTabularFileReader().read(_excel_bytes(), "demo.xlsx")

    assert isinstance(result, ParsedCustomerFileDTO)
    assert result.source_label == "Archivo Excel"
    assert len(result.records) == 2
    assert result.records[1].profile.first_name == "Luis"
    assert result.records[1].service.account_length == 18


def test_read_accepts_case_insensitive_extension() -> None:
    assert PandasTabularFileReader().read(_csv_bytes(), "demo.CSV").source_label == "Archivo CSV"


@pytest.mark.parametrize("filename", ["demo.txt", "demo.xls", "demo"])
def test_read_rejects_unsupported_extension(filename: str) -> None:
    with pytest.raises(ValueError, match="Formato no admitido"):
        PandasTabularFileReader().read(_csv_bytes(), filename)


def test_read_rejects_empty_bytes() -> None:
    with pytest.raises(ValueError, match="vacío"):
        PandasTabularFileReader().read(b"", "demo.csv")


def test_read_rejects_file_without_data_rows() -> None:
    with pytest.raises(ValueError, match="no contiene clientes"):
        PandasTabularFileReader().read(b"account length,total day minutes\n", "demo.csv")


def test_read_rejects_corrupt_csv() -> None:
    with pytest.raises(ValueError, match="No se pudo leer"):
        PandasTabularFileReader().read(b"\xff\xfe\xff", "bad.csv")


def test_read_rejects_corrupt_excel() -> None:
    with pytest.raises(ValueError, match="No se pudo leer"):
        PandasTabularFileReader().read(b"esto no es un xlsx", "bad.xlsx")


def test_read_rejects_duplicate_headers_after_normalization() -> None:
    data = _rows()[0]
    data["account_length"] = data["account length"]
    with pytest.raises(ValueError, match="encabezados duplicados"):
        PandasTabularFileReader().read(_csv_bytes([data]), "duplicate.csv")


def test_read_reports_missing_model_headers() -> None:
    with pytest.raises(ValueError, match="Faltan variables del modelo"):
        PandasTabularFileReader().read(
            pd.DataFrame([{"account length": 12}]).to_csv(index=False).encode(),
            "incomplete.csv",
        )
