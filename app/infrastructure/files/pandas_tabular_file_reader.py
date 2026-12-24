"""Adaptador que convierte archivos CSV/Excel en DTO de Application."""

from __future__ import annotations

import io
import re
import unicodedata
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from app.application.dto import (
    CustomerAnalysisInputDTO,
    CustomerProfileDTO,
    ParsedCustomerFileDTO,
    ServiceFeaturesDTO,
)
from app.domain.entities.service_snapshot import MODEL_FEATURES
from app.domain.value_objects.customer_status import CustomerStatus

_MAX_UPLOAD_BYTES = 10 * 1024 * 1024
_INT_FEATURES = {
    "account length", "number vmail messages", "total day calls",
    "total eve calls", "total night calls", "total intl calls",
    "customer service calls",
}

# Los nombres de la izquierda corresponden a encabezados aceptados por main.py.
_ALIASES = {
    "nombre": "first_name", "first name": "first_name",
    "apellidos": "last_name", "apellido": "last_name",
    "last name": "last_name", "surname": "last_name",
    "telefono": "phone", "phone": "phone", "phone number": "phone",
    "correo": "email", "correo electronico": "email",
    "email": "email", "e mail": "email",
    "numero cliente": "company_customer_number",
    "numero de cliente": "company_customer_number",
    "numero cliente compania": "company_customer_number",
    "numero de cliente compania": "company_customer_number",
    "company customer number": "company_customer_number",
    "customer number": "company_customer_number",
    "account number": "company_customer_number",
    "situacion cliente": "status", "situacion del cliente": "status",
    "estado cliente": "status", "customer status": "status", "status": "status",
    "fecha baja": "churn_date", "fecha de baja": "churn_date",
    "churn date": "churn_date",
    "antiguedad cuenta": "account length",
    "antiguedad de la cuenta": "account length",
    "mensajes buzon de voz": "number vmail messages",
    "mensajes de buzon de voz": "number vmail messages",
    "minutos dia": "total day minutes", "minutos de dia": "total day minutes",
    "llamadas dia": "total day calls", "llamadas de dia": "total day calls",
    "minutos tarde": "total eve minutes", "minutos de tarde": "total eve minutes",
    "llamadas tarde": "total eve calls", "llamadas de tarde": "total eve calls",
    "minutos noche": "total night minutes", "minutos de noche": "total night minutes",
    "llamadas noche": "total night calls", "llamadas de noche": "total night calls",
    "minutos internacionales": "total intl minutes",
    "llamadas internacionales": "total intl calls",
    "llamadas a atencion al cliente": "customer service calls",
    "estado codigo": "state", "codigo estado": "state", "estado state": "state",
    "plan internacional": "international plan",
    "plan de llamadas internacionales": "international plan",
    "plan buzon de voz": "voice mail plan", "plan de buzon de voz": "voice mail plan",
}


class PandasTabularFileReader:
    """Lee CSV y XLSX en memoria y devuelve las filas normalizadas."""

    def read(self, content: bytes, filename: str) -> ParsedCustomerFileDTO:
        """Lee el archivo sin escribirlo en disco y crea el DTO acordado."""
        extension = Path(filename).suffix.lower()
        if extension not in {".csv", ".xlsx"}:
            raise ValueError("Formato no admitido. Utiliza CSV o XLSX.")
        if not content:
            raise ValueError("El archivo está vacío.")
        if len(content) > _MAX_UPLOAD_BYTES:
            raise ValueError("El archivo supera el tamaño máximo de 10 MiB.")

        try:
            # BytesIO presenta los bytes como un archivo en memoria para Pandas.
            stream = io.BytesIO(content)
            frame = (
                pd.read_csv(stream)
                if extension == ".csv"
                else pd.read_excel(stream, engine="openpyxl")
            )
        except Exception as error:
            raise ValueError("No se pudo leer el archivo CSV o Excel.") from error

        if frame.empty:
            raise ValueError("El archivo no contiene clientes.")

        frame = self._normalize_headers(frame)
        missing = [name for name in MODEL_FEATURES if name not in frame.columns]
        if missing:
            raise ValueError("Faltan variables del modelo: " + ", ".join(missing))

        records = tuple(
            CustomerAnalysisInputDTO(
                row_number=row_index + 2,
                profile=self._profile(row),
                service=self._service(row),
            )
            for row_index, (_, row) in enumerate(frame.iterrows())
        )
        label = "Archivo Excel" if extension == ".xlsx" else "Archivo CSV"
        return ParsedCustomerFileDTO(source_label=label, records=records)

    @classmethod
    def _normalize_headers(cls, frame: pd.DataFrame) -> pd.DataFrame:
        """Canoniza tildes y separadores y aplica los alias ya admitidos."""
        headers = [cls._header_key(str(item)) for item in frame.columns]
        headers = [_ALIASES.get(item, item) for item in headers]
        if len(set(headers)) != len(headers):
            raise ValueError("Hay encabezados duplicados o equivalentes en el archivo.")
        result = frame.copy()
        result.columns = headers
        return result

    @staticmethod
    def _header_key(value: str) -> str:
        value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
        value = value.lower().replace("_", " ").replace("-", " ")
        return " ".join(re.sub(r"[^a-z0-9 ]", " ", value).split())

    @classmethod
    def _profile(cls, row: pd.Series) -> CustomerProfileDTO:
        status_text = cls._text(row.get("status"))
        status = cls._status(status_text)
        raw_churn_date = row.get("churn_date")
        churn_date = cls._date(raw_churn_date) if status is CustomerStatus.CHURNED else None
        company_number = cls._text(row.get("company_customer_number"))
        return CustomerProfileDTO(
            first_name=cls._text(row.get("first_name")),
            last_name=cls._text(row.get("last_name")),
            phone=cls._text(row.get("phone")),
            email=cls._text(row.get("email")),
            company_customer_number=company_number.upper() if company_number else None,
            status=status,
            churn_date=churn_date,
        )

    @classmethod
    def _service(cls, row: pd.Series) -> ServiceFeaturesDTO:
        values: dict[str, Any] = {}
        for name in MODEL_FEATURES[:11]:
            try:
                number = pd.to_numeric(row.get(name), errors="raise")
                if pd.isna(number):
                    raise ValueError
                if name in _INT_FEATURES:
                    if not float(number).is_integer():
                        raise ValueError
                    values[name] = int(number)
                else:
                    values[name] = float(number)
            except (TypeError, ValueError) as error:
                raise ValueError(f"El valor de '{name}' no tiene el formato esperado.") from error

        state = cls._text(row.get("state"))
        values["state"] = state.upper() if state else ""
        values["international plan"] = cls._plan(row.get("international plan"))
        values["voice mail plan"] = cls._plan(row.get("voice mail plan"))

        return ServiceFeaturesDTO(
            account_length=values["account length"],
            number_vmail_messages=values["number vmail messages"],
            total_day_minutes=values["total day minutes"],
            total_day_calls=values["total day calls"],
            total_eve_minutes=values["total eve minutes"],
            total_eve_calls=values["total eve calls"],
            total_night_minutes=values["total night minutes"],
            total_night_calls=values["total night calls"],
            total_intl_minutes=values["total intl minutes"],
            total_intl_calls=values["total intl calls"],
            customer_service_calls=values["customer service calls"],
            state=values["state"],
            international_plan=values["international plan"],
            voice_mail_plan=values["voice mail plan"],
        )

    @staticmethod
    def _text(value: Any) -> str | None:
        if value is None or pd.isna(value):
            return None
        result = str(value).strip()
        return result or None

    @staticmethod
    def _status(value: str | None) -> CustomerStatus:
        if value is None or value.lower() in {"active", "activo", "activa", "en servicio"}:
            return CustomerStatus.ACTIVE
        if value.lower() in {
            "churned", "baja", "cancelado", "cancelada",
            "inactive", "inactivo", "inactiva",
        }:
            return CustomerStatus.CHURNED
        raise ValueError(f"Estado de cliente no reconocido: {value}")

    @staticmethod
    def _date(value: Any) -> date | None:
        if value is None or pd.isna(value) or str(value).strip() == "":
            return None
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        try:
            return pd.to_datetime(value, errors="raise").date()
        except Exception as error:
            raise ValueError(f"La fecha de baja no tiene un formato válido: {value}") from error

    @classmethod
    def _plan(cls, value: Any) -> str:
        text = cls._text(value)
        if text is None:
            return ""
        lowered = text.lower()
        return {
            "true": "yes", "1": "yes", "sí": "yes", "si": "yes",
            "false": "no", "0": "no",
        }.get(lowered, lowered)
