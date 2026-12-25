from __future__ import annotations

import io
import re
import sqlite3
import unicodedata
import warnings
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import joblib
import pandas as pd
import sklearn
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from openpyxl import Workbook
from pydantic import BaseModel, Field

from app.database import DB_PATH, connect, initialize_database

APP_DIR = Path(__file__).resolve().parent
PROJECT_DIR = APP_DIR.parent
MODEL_PATH = PROJECT_DIR / "random_forest_churn.joblib"
DEMO_PATH = APP_DIR / "data" / "clientes_prueba_modelo.csv"
STATIC_DIR = APP_DIR / "static"

# Exact feature contract stored in the Random Forest pipeline.
FEATURES = [
    "account length",
    "number vmail messages",
    "total day minutes",
    "total day calls",
    "total eve minutes",
    "total eve calls",
    "total night minutes",
    "total night calls",
    "total intl minutes",
    "total intl calls",
    "customer service calls",
    "state",
    "international plan",
    "voice mail plan",
]
NUMERIC_FEATURES = FEATURES[:11]
PLAN_FEATURES = ["international plan", "voice mail plan"]
IDENTITY_FIELDS = ("first_name", "last_name", "phone", "email")
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
LOWER_BOUND = 0.30
UPPER_BOUND = 0.70

ALIASES = {}


def _header_key(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode()
    text = text.lower().replace("_", " ").replace("-", " ")
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", text).split())


for _feature in FEATURES:
    ALIASES[_header_key(_feature)] = _feature

ALIASES.update({
    "nombre": "first_name",
    "first name": "first_name",
    "apellidos": "last_name",
    "apellido": "last_name",
    "last name": "last_name",
    "surname": "last_name",
    "telefono": "phone",
    "phone": "phone",
    "phone number": "phone",
    "correo": "email",
    "correo electronico": "email",
    "email": "email",
    "e mail": "email",
    "numero cliente": "company_customer_number",
    "numero de cliente": "company_customer_number",
    "numero cliente compania": "company_customer_number",
    "numero de cliente compania": "company_customer_number",
    "company customer number": "company_customer_number",
    "customer number": "company_customer_number",
    "account number": "company_customer_number",
    "situacion cliente": "status",
    "situacion del cliente": "status",
    "estado cliente": "status",
    "customer status": "status",
    "status": "status",
    "fecha baja": "churn_date",
    "fecha de baja": "churn_date",
    "churn date": "churn_date",
    "antiguedad cuenta": "account length",
    "antiguedad de la cuenta": "account length",
    "mensajes buzon de voz": "number vmail messages",
    "mensajes de buzon de voz": "number vmail messages",
    "minutos dia": "total day minutes",
    "minutos de dia": "total day minutes",
    "llamadas dia": "total day calls",
    "llamadas de dia": "total day calls",
    "minutos tarde": "total eve minutes",
    "minutos de tarde": "total eve minutes",
    "llamadas tarde": "total eve calls",
    "llamadas de tarde": "total eve calls",
    "minutos noche": "total night minutes",
    "minutos de noche": "total night minutes",
    "llamadas noche": "total night calls",
    "llamadas de noche": "total night calls",
    "minutos internacionales": "total intl minutes",
    "llamadas internacionales": "total intl calls",
    "llamadas a atencion al cliente": "customer service calls",
    "estado codigo": "state",
    "codigo estado": "state",
    "estado state": "state",
    "plan internacional": "international plan",
    "plan de llamadas internacionales": "international plan",
    "plan buzon de voz": "voice mail plan",
    "plan de buzon de voz": "voice mail plan",
})

SNAPSHOT_COLUMNS = {
    "account length": "account_length",
    "number vmail messages": "number_vmail_messages",
    "total day minutes": "total_day_minutes",
    "total day calls": "total_day_calls",
    "total eve minutes": "total_eve_minutes",
    "total eve calls": "total_eve_calls",
    "total night minutes": "total_night_minutes",
    "total night calls": "total_night_calls",
    "total intl minutes": "total_intl_minutes",
    "total intl calls": "total_intl_calls",
    "customer service calls": "customer_service_calls",
    "state": "state",
    "international plan": "international_plan",
    "voice mail plan": "voice_mail_plan",
}

model = None
model_error: str | None = None
if MODEL_PATH.exists():
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            model = joblib.load(MODEL_PATH)
        if sklearn.__version__ != "1.9.0":
            model_error = (
                f"El modelo se guardó con scikit-learn 1.9.0 y el entorno usa "
                f"{sklearn.__version__}. Instala app/requirements.txt."
            )
        elif caught:
            model_error = "El modelo se cargó con avisos de compatibilidad."
    except Exception as exc:
        model_error = f"No se pudo cargar el modelo: {exc}"
else:
    model_error = f"No se encontró el artefacto en {MODEL_PATH}."


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database()
    yield


app = FastAPI(title="ClienteAlerta", version="0.2.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class ManualClient(BaseModel):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=120)
    phone: str = Field(min_length=6, max_length=40)
    email: str = Field(min_length=5, max_length=254)
    company_customer_number: str | None = Field(default=None, max_length=80)
    account_length: int = Field(ge=0)
    number_vmail_messages: int = Field(ge=0)
    total_day_minutes: float = Field(ge=0)
    total_day_calls: int = Field(ge=0)
    total_eve_minutes: float = Field(ge=0)
    total_eve_calls: int = Field(ge=0)
    total_night_minutes: float = Field(ge=0)
    total_night_calls: int = Field(ge=0)
    total_intl_minutes: float = Field(ge=0)
    total_intl_calls: int = Field(ge=0)
    customer_service_calls: int = Field(ge=0)
    state: str = Field(min_length=1, max_length=10)
    international_plan: Literal["yes", "no"]
    voice_mail_plan: Literal["yes", "no"]


class ManualEntry(ManualClient):
    confirm_matches: bool = False


class ManualBatch(BaseModel):
    clients: list[ManualClient] = Field(min_length=1, max_length=500)
    confirm_matches: bool = False


class CustomerStatusUpdate(BaseModel):
    status: Literal["active", "churned"]
    churn_date: str | None = None

class CustomerUpdate(ManualClient):
    status: Literal["active", "churned"]
    churn_date: str | None = None


def _load_model():
    if model is None:
        raise HTTPException(status_code=503, detail=model_error or "El modelo no está disponible.")
    return model


def _canonicalize_columns(frame: pd.DataFrame) -> pd.DataFrame:
    result = frame.copy()
    mapped = []
    for original in result.columns:
        key = _header_key(original)
        mapped.append(ALIASES.get(key, key))
    if len(set(mapped)) != len(mapped):
        raise HTTPException(status_code=400, detail="Hay encabezados duplicados o equivalentes en el archivo.")
    result.columns = mapped
    return result


def _prepare_frame(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    if frame.empty:
        raise HTTPException(status_code=400, detail="El archivo no contiene clientes.")
    frame = _canonicalize_columns(frame)

    missing = [field for field in FEATURES if field not in frame.columns]
    if missing:
        raise HTTPException(
            status_code=400,
            detail="Faltan variables del modelo: " + ", ".join(missing),
        )

    records = frame.reset_index(drop=True)
    model_frame = records[FEATURES].copy()
    for column in NUMERIC_FEATURES:
        model_frame[column] = pd.to_numeric(model_frame[column], errors="coerce")
    invalid_numeric = model_frame[NUMERIC_FEATURES].isna().any(axis=1)
    if invalid_numeric.any():
        rows = (invalid_numeric[invalid_numeric].index[:8] + 2).tolist()
        raise HTTPException(
            status_code=400,
            detail=f"Hay valores numéricos vacíos o inválidos. Revisa las filas {rows}.",
        )
    if (model_frame[NUMERIC_FEATURES] < 0).any().any():
        raise HTTPException(status_code=400, detail="Las variables numéricas no pueden ser negativas.")

    model_frame["state"] = model_frame["state"].fillna("").astype(str).str.strip().str.upper()
    if model_frame["state"].eq("").any():
        rows = (model_frame.index[model_frame["state"].eq("")][:8] + 2).tolist()
        raise HTTPException(status_code=400, detail=f"Falta el estado en las filas {rows}.")

    for column in PLAN_FEATURES:
        model_frame[column] = (
            model_frame[column].fillna("").astype(str).str.strip().str.lower()
            .replace({"true": "yes", "1": "yes", "sí": "yes", "si": "yes", "false": "no", "0": "no"})
        )
        invalid = ~model_frame[column].isin(["yes", "no"])
        if invalid.any():
            rows = (model_frame.index[invalid][:8] + 2).tolist()
            raise HTTPException(
                status_code=400,
                detail=f"'{column}' debe ser yes/no o sí/no. Revisa las filas {rows}.",
            )

    return records, model_frame


def _text(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    return str(value).strip()


def _parse_status(value: object) -> tuple[str, str | None]:
    raw = _header_key(value) if _text(value) else "activo"
    if raw in {"", "activo", "activa", "active", "en servicio"}:
        return "active", None
    if raw in {"baja", "churned", "cancelado", "cancelada", "inactive", "inactivo", "inactiva"}:
        return "churned", "churned"
    raise HTTPException(status_code=400, detail=f"Estado de cliente no reconocido: {_text(value)}.")


def _profiles_from_frame(records: pd.DataFrame) -> list[dict]:
    profiles = []
    for row_index, row in records.iterrows():
        profile = {field: _text(row.get(field)) for field in IDENTITY_FIELDS}
        company_number = _text(row.get("company_customer_number")).upper() or None
        status, _ = _parse_status(row.get("status"))
        churn_date_raw = _text(row.get("churn_date"))
        churn_date = None
        if status == "churned":
            parsed = pd.to_datetime(churn_date_raw, errors="coerce")
            if pd.isna(parsed):
                raise HTTPException(
                    status_code=400,
                    detail=f"El cliente de baja de la fila {row_index + 2} necesita una fecha de baja válida.",
                )
            churn_date = parsed.date().isoformat()
        complete = all(profile[field] for field in IDENTITY_FIELDS)
        if complete and ("@" not in profile["email"] or "." not in profile["email"].split("@")[-1]):
            raise HTTPException(status_code=400, detail=f"El correo de la fila {row_index + 2} no parece válido.")
        profiles.append({
            **profile,
            "company_customer_number": company_number,
            "status": status,
            "churn_date": churn_date,
            "identity_complete": complete,
            "row_index": row_index,
        })
    return profiles


def _features_from_manual(client: ManualClient) -> pd.DataFrame:
    values = client.model_dump()
    feature_values = {
        "account length": values["account_length"],
        "number vmail messages": values["number_vmail_messages"],
        "total day minutes": values["total_day_minutes"],
        "total day calls": values["total_day_calls"],
        "total eve minutes": values["total_eve_minutes"],
        "total eve calls": values["total_eve_calls"],
        "total night minutes": values["total_night_minutes"],
        "total night calls": values["total_night_calls"],
        "total intl minutes": values["total_intl_minutes"],
        "total intl calls": values["total_intl_calls"],
        "customer service calls": values["customer_service_calls"],
        "state": values["state"].strip().upper(),
        "international plan": values["international_plan"],
        "voice mail plan": values["voice_mail_plan"],
    }
    return pd.DataFrame([feature_values], columns=FEATURES)


def _manual_profile(client: ManualClient, row_index: int) -> dict:
    email = client.email.strip()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(status_code=400, detail="Escribe un correo electrónico válido.")
    if sum(character.isdigit() for character in client.phone) < 6:
        raise HTTPException(status_code=400, detail="El teléfono debe contener al menos seis dígitos.")
    return {
        "first_name": client.first_name.strip(),
        "last_name": client.last_name.strip(),
        "phone": client.phone.strip(),
        "email": email,
        "company_customer_number": client.company_customer_number.strip().upper() or None
            if client.company_customer_number else None,
        "status": "active",
        "churn_date": None,
        "identity_complete": True,
        "row_index": row_index,
    }


def _risk_level(probability: float) -> str:
    if probability > UPPER_BOUND:
        return "high"
    if probability >= LOWER_BOUND:
        return "medium"
    return "low"


def _score_frame(model_frame: pd.DataFrame) -> tuple[list[float], list[str]]:
    if model_frame.empty:
        return [], []
    estimator = _load_model()
    class_values = list(estimator.classes_)
    if 1 not in class_values:
        raise HTTPException(status_code=503, detail="No se encontró la clase de abandono (1).")
    positive_index = class_values.index(1)
    probabilities = estimator.predict_proba(model_frame[FEATURES])[:, positive_index]
    scores = [float(value) for value in probabilities]
    return scores, [_risk_level(value) for value in scores]


def _summary(probabilities: list[float], levels: list[str], source: str) -> dict:
    total = len(levels)
    distribution = {}
    for key in ("high", "medium", "low"):
        count = levels.count(key)
        distribution[{"high": "alto", "medium": "medio", "low": "bajo"}[key]] = {
            "count": count,
            "percentage": round(count / total * 100, 1) if total else 0,
        }
    high = distribution["alto"]
    average = sum(probabilities) / len(probabilities) if probabilities else 0
    return {
        "source": source,
        "total_clients": total,
        "risk_distribution": distribution,
        "high_risk_count": high["count"],
        "high_risk_percentage": high["percentage"],
        "average_score": round(average * 100, 1),
        "risk_levels": {"low_below": 30, "high_above": 70},
        "time_horizon": "Riesgo general; el modelo no predice cuándo ocurrirá la baja.",
        "model_warning": model_error,
    }


def _existing_customer(connection: sqlite3.Connection, profile: dict):
    company_number = profile.get("company_customer_number")
    if company_number:
        row = connection.execute(
            "SELECT * FROM customers WHERE company_customer_number = ?",
            (company_number,),
        ).fetchone()
        return row, "company_customer_number" if row else None

    rows = connection.execute(
        """
        SELECT * FROM customers
        WHERE lower(phone) = lower(?) OR lower(email) = lower(?)
        ORDER BY customer_id
        """,
        (profile["phone"], profile["email"]),
    ).fetchall()
    unique = {row["customer_id"]: row for row in rows}
    if len(unique) > 1:
        return list(unique.values()), "ambiguous_contact"
    if unique:
        return next(iter(unique.values())), "phone_or_email"
    return None, None


def _check_duplicate_ids(profiles: list[dict]) -> None:
    seen: dict[str, int] = {}
    for profile in profiles:
        key = profile.get("company_customer_number")
        if not key:
            continue
        if key in seen:
            first = seen[key] + 2
            current = profile["row_index"] + 2
            raise HTTPException(
                status_code=400,
                detail=f"El número de cliente {key} está duplicado en las filas {first} y {current}. No se guardó ningún cambio.",
            )
        seen[key] = profile["row_index"]


def _persist_records(
    profiles: list[dict],
    features_by_row: dict[int, dict],
    scores_by_row: dict[int, tuple[float, str]],
    source: str,
    confirm_matches: bool = False,
) -> dict:
    persistable = [profile for profile in profiles if profile["identity_complete"]]
    temporary_count = len(profiles) - len(persistable)
    if not persistable:
        return {
            "analysis_id": None,
            "created_customers": 0,
            "updated_customers": 0,
            "saved_snapshots": 0,
            "saved_predictions": 0,
            "temporary_rows": temporary_count,
            "churned_saved": 0,
            "persistent": False,
        }

    _check_duplicate_ids(persistable)
    now = datetime.now(timezone.utc).isoformat(timespec="microseconds")
    connection = connect()
    try:
        connection.execute("BEGIN IMMEDIATE")
        matches: dict[int, tuple[sqlite3.Row, str]] = {}
        confirmation_rows = []
        contact_keys: dict[str, int] = {}
        for profile in persistable:
            index = profile["row_index"]
            if not profile.get("company_customer_number"):
                for key in (profile["phone"].lower(), profile["email"].lower()):
                    if key in contact_keys:
                        first = contact_keys[key] + 2
                        current = index + 2
                        raise HTTPException(
                            status_code=400,
                            detail=f"Posible cliente duplicado en las filas {first} y {current}. Corrige o consolida el archivo.",
                        )
                    contact_keys[key] = index

            existing, matched_by = _existing_customer(connection, profile)
            if isinstance(existing, list):
                raise HTTPException(
                    status_code=409,
                    detail={
                        "code": "AMBIGUOUS_CONTACT",
                        "message": f"La fila {index + 2} coincide con más de una ficha por teléfono/correo. Revisa la base manualmente.",
                    },
                )
            if existing is not None:
                matches[index] = (existing, matched_by or "")
                if matched_by == "phone_or_email" and not confirm_matches:
                    confirmation_rows.append({
                        "row": index + 2,
                        "customer": f"{existing['first_name']} {existing['last_name']}",
                        "company_customer_number": existing["company_customer_number"],
                    })

        if confirmation_rows:
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "MATCH_CONFIRMATION_REQUIRED",
                    "message": "El teléfono o correo coincide con fichas guardadas. ¿Quieres actualizar esas fichas?",
                    "matches": confirmation_rows,
                },
            )

        saved: dict[int, int] = {}
        created = 0
        updated = 0
        churned_saved = 0
        for profile in persistable:
            index = profile["row_index"]
            match = matches.get(index)
            company_number = profile.get("company_customer_number")
            if match:
                existing = match[0]
                customer_id = existing["customer_id"]
                connection.execute(
                    """
                    UPDATE customers
                    SET company_customer_number = COALESCE(?, company_customer_number),
                        first_name = ?, last_name = ?, phone = ?, email = ?,
                        status = ?, churn_date = ?
                    WHERE customer_id = ?
                    """,
                    (
                        company_number,
                        profile["first_name"],
                        profile["last_name"],
                        profile["phone"],
                        profile["email"],
                        profile["status"],
                        profile["churn_date"],
                        customer_id,
                    ),
                )
                updated += 1
            else:
                cursor = connection.execute(
                    """
                    INSERT INTO customers
                        (company_customer_number, first_name, last_name, phone,
                         email, status, churn_date, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        company_number,
                        profile["first_name"],
                        profile["last_name"],
                        profile["phone"],
                        profile["email"],
                        profile["status"],
                        profile["churn_date"],
                        now,
                    ),
                )
                customer_id = cursor.lastrowid
                created += 1

            feature_values = features_by_row[index]
            snapshot_values = [
                customer_id,
                now,
                *[feature_values[field] for field in FEATURES],
            ]
            cursor = connection.execute(
                """
                INSERT INTO customer_snapshots
                    (customer_id, captured_at, account_length, number_vmail_messages,
                     total_day_minutes, total_day_calls, total_eve_minutes, total_eve_calls,
                     total_night_minutes, total_night_calls, total_intl_minutes, total_intl_calls,
                     customer_service_calls, state, international_plan, voice_mail_plan)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                snapshot_values,
            )
            saved[index] = cursor.lastrowid
            if profile["status"] == "churned":
                churned_saved += 1

        predicted_rows = [
            index for index, profile in enumerate(profiles)
            if profile["identity_complete"]
            and profile["status"] == "active"
            and index in saved
            and index in scores_by_row
        ]
        analysis_id = None
        if predicted_rows:
            cursor = connection.execute(
                """
                INSERT INTO analysis_runs
                    (created_at, model_artifact, sklearn_version,
                     low_risk_cutoff, high_risk_cutoff, source, horizon)
                VALUES (?, ?, ?, ?, ?, ?, 'general')
                """,
                (now, MODEL_PATH.name, sklearn.__version__, LOWER_BOUND, UPPER_BOUND, source),
            )
            analysis_id = cursor.lastrowid
            for index in predicted_rows:
                probability, level = scores_by_row[index]
                connection.execute(
                    """
                    INSERT INTO predictions
                        (analysis_id, snapshot_id, risk_probability, risk_level)
                    VALUES (?, ?, ?, ?)
                    """,
                    (analysis_id, saved[index], probability, level),
                )

        connection.commit()
        return {
            "analysis_id": analysis_id,
            "created_customers": created,
            "updated_customers": updated,
            "saved_snapshots": len(saved),
            "saved_predictions": len(predicted_rows),
            "temporary_rows": temporary_count,
            "churned_saved": churned_saved,
            "persistent": True,
        }
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def _analyze(
    records: pd.DataFrame,
    model_frame: pd.DataFrame,
    profiles: list[dict],
    source: str,
    confirm_matches: bool = False,
    client_results: bool = False,
) -> dict:
    active_rows = [profile["row_index"] for profile in profiles if profile["status"] == "active"]
    active_frame = model_frame.iloc[active_rows].reset_index(drop=True) if active_rows else model_frame.iloc[0:0]
    probabilities, levels = _score_frame(active_frame)
    score_map = {
        row_index: (probabilities[position], levels[position])
        for position, row_index in enumerate(active_rows)
    }
    summary = _summary(probabilities, levels, source)

    features_by_row: dict[int, dict] = {}
    for row_index in range(len(records)):
        features_by_row[row_index] = model_frame.iloc[row_index].to_dict()

    persistence = _persist_records(
        profiles,
        features_by_row,
        score_map,
        source,
        confirm_matches=confirm_matches,
    )
    summary.update(persistence)
    summary["analysis_id"] = persistence["analysis_id"]
    summary["persistence_note"] = (
        f"Fichas nuevas: {persistence['created_customers']}; "
        f"actualizadas: {persistence['updated_customers']}; "
        f"filas temporales: {persistence['temporary_rows']}; "
        f"bajas guardadas: {persistence['churned_saved']}."
    )
    if client_results:
        summary["client_results"] = [
            {
                "client_number": position + 1,
                "risk_score": round(probabilities[position] * 100, 1),
                "risk_level": {"high": "alto", "medium": "medio", "low": "bajo"}[levels[position]],
            }
            for position in range(len(probabilities))
        ]
    return summary




def _normalize_unique(field: str, value: str | None) -> str:
    clean = (value or "").strip()
    if field == "phone":
        return "".join(character for character in clean if character.isdigit())
    if field == "email":
        return clean.casefold()
    return clean.upper()


def _validate_unique_customer(connection: sqlite3.Connection, customer_id: int, update: CustomerUpdate) -> None:
    candidates = {
        "phone": update.phone,
        "email": update.email,
        "company_customer_number": update.company_customer_number,
    }
    existing = connection.execute(
        """
        SELECT customer_id, phone, email, company_customer_number
        FROM customers WHERE customer_id != ?
        """,
        (customer_id,),
    ).fetchall()
    labels = {
        "phone": "El teléfono",
        "email": "El correo",
        "company_customer_number": "El número de cliente",
    }
    for field, value in candidates.items():
        key = _normalize_unique(field, value)
        if not key:
            continue
        if any(_normalize_unique(field, row[field]) == key for row in existing):
            raise HTTPException(
                status_code=409,
                detail=f"{labels[field]} ya pertenece a otra ficha. No se guardaron los cambios.",
            )


def _model_values_from_snapshot(snapshot: sqlite3.Row) -> dict:
    return {
        "account length": snapshot["account_length"],
        "number vmail messages": snapshot["number_vmail_messages"],
        "total day minutes": snapshot["total_day_minutes"],
        "total day calls": snapshot["total_day_calls"],
        "total eve minutes": snapshot["total_eve_minutes"],
        "total eve calls": snapshot["total_eve_calls"],
        "total night minutes": snapshot["total_night_minutes"],
        "total night calls": snapshot["total_night_calls"],
        "total intl minutes": snapshot["total_intl_minutes"],
        "total intl calls": snapshot["total_intl_calls"],
        "customer service calls": snapshot["customer_service_calls"],
        "state": snapshot["state"],
        "international plan": snapshot["international_plan"],
        "voice mail plan": snapshot["voice_mail_plan"],
    }


def _insert_customer_snapshot(
    connection: sqlite3.Connection,
    customer_id: int,
    model_values: dict,
    captured_at: str,
) -> int:
    cursor = connection.execute(
        """
        INSERT INTO customer_snapshots
            (customer_id, captured_at, account_length, number_vmail_messages,
             total_day_minutes, total_day_calls, total_eve_minutes, total_eve_calls,
             total_night_minutes, total_night_calls, total_intl_minutes, total_intl_calls,
             customer_service_calls, state, international_plan, voice_mail_plan)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [customer_id, captured_at, *[model_values[field] for field in FEATURES]],
    )
    return cursor.lastrowid


def _insert_customer_prediction(
    connection: sqlite3.Connection,
    snapshot_id: int,
    probability: float,
    level: str,
    source: str,
    created_at: str,
) -> int:
    run = connection.execute(
        """
        INSERT INTO analysis_runs
            (created_at, model_artifact, sklearn_version,
             low_risk_cutoff, high_risk_cutoff, source, horizon)
        VALUES (?, ?, ?, ?, ?, ?, 'general')
        """,
        (created_at, MODEL_PATH.name, sklearn.__version__, LOWER_BOUND, UPPER_BOUND, source),
    )
    analysis_id = run.lastrowid
    connection.execute(
        """
        INSERT INTO predictions (analysis_id, snapshot_id, risk_probability, risk_level)
        VALUES (?, ?, ?, ?)
        """,
        (analysis_id, snapshot_id, probability, level),
    )
    return analysis_id


def _search_text(value: object, phone: bool = False) -> str:
    clean = unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode().casefold()
    if phone:
        return "".join(character for character in clean if character.isdigit())
    return " ".join(re.sub(r"[^a-z0-9@.+_-]", " ", clean).split())


def _current_customer_summary() -> dict:
    with connect(DB_PATH) as connection:
        rows = _customer_search_rows(connection)
    active = [row for row in rows if row["status"] == "active"]
    scored = [row for row in active if row["current_probability"] is not None]
    probabilities = [float(row["current_probability"]) for row in scored]
    levels = [row["current_level"] for row in scored]
    summary = _summary(probabilities, levels, "Riesgo vigente de clientes en SQLite")
    summary.update({
        "analysis_id": None,
        "active_count": len(active),
        "churned_count": len(rows) - len(active),
        "active_without_score_count": len(active) - len(scored),
        "scored_active_count": len(scored),
        "persistence": True,
    })
    return summary


def _customer_search_rows(connection: sqlite3.Connection) -> list[sqlite3.Row]:
    return connection.execute(
        """
        WITH latest_snapshot AS (
            SELECT s.*,
                   ROW_NUMBER() OVER (
                       PARTITION BY s.customer_id
                       ORDER BY s.captured_at DESC, s.snapshot_id DESC
                   ) AS snapshot_rank
            FROM customer_snapshots s
        ),
        latest_prediction AS (
            SELECT p.snapshot_id, s.customer_id, p.risk_probability, p.risk_level,
                   r.created_at AS prediction_at,
                   ROW_NUMBER() OVER (
                       PARTITION BY s.customer_id
                       ORDER BY r.created_at DESC, p.prediction_id DESC
                   ) AS prediction_rank
            FROM predictions p
            JOIN customer_snapshots s ON s.snapshot_id = p.snapshot_id
            JOIN analysis_runs r ON r.analysis_id = p.analysis_id
        )
        SELECT c.*,
               s.snapshot_id AS latest_snapshot_id,
               s.captured_at AS latest_snapshot_at,
               s.account_length, s.number_vmail_messages, s.total_day_minutes,
               s.total_day_calls, s.total_eve_minutes, s.total_eve_calls,
               s.total_night_minutes, s.total_night_calls, s.total_intl_minutes,
               s.total_intl_calls, s.customer_service_calls, s.state,
               s.international_plan, s.voice_mail_plan,
               CASE
                 WHEN c.status = 'active' AND c.risk_stale = 0
                      AND p.snapshot_id = s.snapshot_id THEN p.risk_probability
                 ELSE NULL
               END AS current_probability,
               CASE
                 WHEN c.status = 'active' AND c.risk_stale = 0
                      AND p.snapshot_id = s.snapshot_id THEN p.risk_level
                 ELSE NULL
               END AS current_level,
               CASE
                 WHEN c.status = 'active' AND c.risk_stale = 0
                      AND p.snapshot_id = s.snapshot_id THEN p.prediction_at
                 ELSE NULL
               END AS prediction_at
        FROM customers c
        LEFT JOIN latest_snapshot s
          ON s.customer_id = c.customer_id AND s.snapshot_rank = 1
        LEFT JOIN latest_prediction p
          ON p.customer_id = c.customer_id AND p.prediction_rank = 1
        ORDER BY c.last_name, c.first_name, c.customer_id
        """
    ).fetchall()


def _summary_from_database(analysis_id: int, source_label: str) -> dict:
    with connect(DB_PATH) as connection:
        run = connection.execute(
            "SELECT * FROM analysis_runs WHERE analysis_id = ?",
            (analysis_id,),
        ).fetchone()
        if run is None:
            raise HTTPException(status_code=404, detail="No se encontró ese análisis.")
        rows = connection.execute(
            """
            SELECT risk_level, COUNT(*) AS quantity, AVG(risk_probability) AS average_probability
            FROM predictions
            WHERE analysis_id = ?
            GROUP BY risk_level
            """,
            (analysis_id,),
        ).fetchall()
    counts = {row["risk_level"]: row["quantity"] for row in rows}
    total = sum(counts.values())
    distribution = {}
    for key, label in (("high", "alto"), ("medium", "medio"), ("low", "bajo")):
        quantity = counts.get(key, 0)
        distribution[label] = {
            "count": quantity,
            "percentage": round(quantity / total * 100, 1) if total else 0,
        }
    avg = (
        sum(row["average_probability"] * row["quantity"] for row in rows) / total
        if total else 0
    )
    return {
        "analysis_id": analysis_id,
        "source": source_label,
        "total_clients": total,
        "risk_distribution": distribution,
        "high_risk_count": distribution["alto"]["count"],
        "high_risk_percentage": distribution["alto"]["percentage"],
        "average_score": round(avg * 100, 1),
        "risk_levels": {"low_below": 30, "high_above": 70},
        "time_horizon": "Riesgo general; el modelo no predice cuándo ocurrirá la baja.",
        "model_warning": model_error,
        "persistence": True,
        "saved_predictions": total,
    }


def _template_bytes() -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Clientes"
    headers = [
        "Número cliente compañía",
        "Nombre",
        "Apellidos",
        "Teléfono",
        "Correo electrónico",
        "Situación del cliente",
        "Fecha de baja",
        "Antigüedad de la cuenta",
        "Mensajes de buzón de voz",
        "Minutos de día",
        "Llamadas de día",
        "Minutos de tarde",
        "Llamadas de tarde",
        "Minutos de noche",
        "Llamadas de noche",
        "Minutos internacionales",
        "Llamadas internacionales",
        "Llamadas a atención al cliente",
        "Estado (código)",
        "Plan internacional",
        "Plan de buzón de voz",
    ]
    sheet.append(headers)
    sheet.append([
        "DEMO-NUEVO-0001", "Cliente", "Ejemplo 0001", "+1-202-555-0101",
        "cliente0001@example.com", "Activo", "", 120, 0, 180.0, 100,
        200.0, 100, 200.0, 100, 10.0, 4, 1, "CA", "no", "no",
    ])
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:U{sheet.max_row}"
    for cell in sheet[1]:
        cell.font = cell.font.copy(bold=True, color="FFFFFF")
        cell.fill = cell.fill.copy(fill_type="solid", fgColor="5946C8")
    for column in sheet.columns:
        letter = column[0].column_letter
        sheet.column_dimensions[letter].width = min(max(max(len(str(cell.value or "")) for cell in column) + 2, 14), 34)

    guide = workbook.create_sheet("Instrucciones")
    guide.append(["Campos de identidad requeridos para guardar una ficha"])
    guide.append(["Nombre", "Apellidos", "Teléfono", "Correo electrónico"])
    guide.append(["Número cliente compañía", "Opcional; si falta, se usa el ID interno y se coteja teléfono/correo."])
    guide.append(["Situación", "Opcional; Activo por defecto. Para Baja, Fecha de baja es obligatoria."])
    guide.append(["Variables del modelo", "Las 14 variables de servicio de la hoja Clientes son obligatorias."])
    guide.append(["Sin identidad completa", "Se puede analizar la fila temporalmente, pero no se guarda como ficha."])
    guide.append(["Duplicados", "Números de cliente duplicados en el mismo archivo rechazan la importación completa."])
    guide.append(["Modelo", "Calcula riesgo general, no predice un plazo de baja."])
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


def _duplicate_file(company_numbers: list[str | None]) -> None:
    seen: dict[str, int] = {}
    for row, value in enumerate(company_numbers, start=2):
        if not value:
            continue
        key = value.strip().upper()
        if key in seen:
            raise HTTPException(
                status_code=400,
                detail=f"El número de cliente {key} está duplicado en las filas {seen[key]} y {row}. No se guardó ningún cambio.",
            )
        seen[key] = row



@app.get("/api/health")
def health():
    with connect(DB_PATH) as connection:
        counts = {
            table: connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in ("customers", "customer_snapshots", "analysis_runs", "predictions")
        }
    return {
        "status": "ok" if model is not None else "model_unavailable",
        "model_loaded": model is not None,
        "model_warning": model_error,
        "feature_count": len(FEATURES),
        "database": str(DB_PATH.name),
        "table_counts": counts,
    }


@app.get("/api/model-info")
def model_info():
    return {
        "features": FEATURES,
        "feature_count": len(FEATURES),
        "risk_thresholds": {"low": "<30%", "medium": "30–70%", "high": ">70%"},
        "time_horizon": "general",
        "warning": model_error,
    }


@app.get("/api/demo")
def demo():
    with connect(DB_PATH) as connection:
        count = connection.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
    if not count:
        raise HTTPException(status_code=503, detail="La base no contiene fichas de clientes.")
    return _current_customer_summary()


@app.get("/api/sample")
def download_sample():
    if not DEMO_PATH.exists():
        raise HTTPException(status_code=404, detail="No se encontró el archivo de ejemplo.")
    return FileResponse(DEMO_PATH, media_type="text/csv", filename="clientes_prueba_modelo.csv")


@app.get("/api/template")
def download_template():
    return StreamingResponse(
        io.BytesIO(_template_bytes()),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="plantilla_clientes_clientealerta.xlsx"'},
    )


async def _read_uploaded(file: UploadFile) -> tuple[pd.DataFrame, str]:
    filename = (file.filename or "").lower()
    if not (filename.endswith(".csv") or filename.endswith(".xlsx")):
        raise HTTPException(status_code=400, detail="Carga un archivo .xlsx o .csv.")
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="El archivo supera el límite de 10 MB.")
    if not content:
        raise HTTPException(status_code=400, detail="El archivo está vacío.")
    try:
        frame = pd.read_csv(io.BytesIO(content)) if filename.endswith(".csv") else pd.read_excel(io.BytesIO(content))
    except Exception as exc:
        raise HTTPException(status_code=400, detail="No se pudo leer el CSV o Excel. Comprueba el formato.") from exc
    return frame, filename


@app.post("/api/analyze/file")
async def analyze_file(
    file: UploadFile = File(...),
    confirm_matches: bool = Form(False),
):
    raw, filename = await _read_uploaded(file)
    records, model_frame = _prepare_frame(raw)
    profiles = _profiles_from_frame(records)
    company_numbers = [p["company_customer_number"] for p in profiles if p["identity_complete"]]
    _duplicate_file(company_numbers)
    source = "Archivo Excel" if filename.endswith(".xlsx") else "Archivo CSV"
    result = _analyze(records, model_frame, profiles, source, confirm_matches=confirm_matches)
    result["temporary_rows"] = result.get("temporary_rows", 0)
    return result


@app.post("/api/analyze/manual")
def analyze_manual(entry: ManualEntry):
    client = ManualClient.model_validate(entry.model_dump(exclude={"confirm_matches"}))
    model_frame = _features_from_manual(client)
    records = model_frame.copy()
    profile = _manual_profile(client, 0)
    result = _analyze(records, model_frame, [profile], "Entrada manual", confirm_matches=entry.confirm_matches, client_results=True)
    result["client_risk"] = result["client_results"][0]["risk_level"] if result["client_results"] else None
    return result


@app.post("/api/analyze/manual-batch")
def analyze_manual_batch(batch: ManualBatch):
    frames = [_features_from_manual(client) for client in batch.clients]
    model_frame = pd.concat(frames, ignore_index=True)
    profiles = [_manual_profile(client, index) for index, client in enumerate(batch.clients)]
    result = _analyze(model_frame, model_frame, profiles, "Entrada manual", confirm_matches=batch.confirm_matches, client_results=True)
    return result


@app.get("/api/customers")
def list_customers(
    risk_level: Literal["alto", "medio", "bajo"] = Query(...),
    analysis_id: int | None = Query(None, gt=0),
    search: str | None = None,
):
    level_en = {"alto": "high", "medio": "medium", "bajo": "low"}[risk_level]
    if analysis_id is None:
        with connect(DB_PATH) as connection:
            rows = _customer_search_rows(connection)
        selected = [
            row for row in rows
            if row["status"] == "active"
            and not row["risk_stale"]
            and row["current_level"] == level_en
        ]
        if search:
            needle = _search_text(search)
            selected = [
                row for row in selected
                if needle in _search_text(row["first_name"] + " " + row["last_name"])
                or needle in _search_text(row["company_customer_number"])
            ]
        return {
            "risk_level": risk_level,
            "saved_count": len(selected),
            "customers": [
                {
                    "customer_id": row["customer_id"],
                    "company_customer_number": row["company_customer_number"],
                    "first_name": row["first_name"],
                    "last_name": row["last_name"],
                    "phone": row["phone"],
                    "email": row["email"],
                    "status": row["status"],
                    "churn_date": row["churn_date"],
                    "risk_stale": bool(row["risk_stale"]),
                    "prediction_at": row["prediction_at"],
                    "service": {
                        key: row[key] for key in (
                            "account_length", "number_vmail_messages", "total_day_minutes",
                            "total_day_calls", "total_eve_minutes", "total_eve_calls",
                            "total_night_minutes", "total_night_calls", "total_intl_minutes",
                            "total_intl_calls", "customer_service_calls", "state",
                            "international_plan", "voice_mail_plan",
                        )
                    } if row["latest_snapshot_id"] is not None else None,
                    "risk_score": round(row["current_probability"] * 100, 1),
                    "risk_level": {"high": "alto", "medium": "medio", "low": "bajo"}[row["current_level"]],
                }
                for row in selected
            ],
        }

    query = """
        SELECT c.customer_id, c.company_customer_number, c.first_name, c.last_name,
               c.phone, c.email, c.status, c.churn_date, c.risk_stale,
               p.risk_probability, p.risk_level, r.created_at AS prediction_at,
               s.account_length, s.number_vmail_messages, s.total_day_minutes,
               s.total_day_calls, s.total_eve_minutes, s.total_eve_calls,
               s.total_night_minutes, s.total_night_calls, s.total_intl_minutes,
               s.total_intl_calls, s.customer_service_calls, s.state,
               s.international_plan, s.voice_mail_plan
        FROM predictions p
        JOIN analysis_runs r ON r.analysis_id = p.analysis_id
        JOIN customer_snapshots s ON s.snapshot_id = p.snapshot_id
        JOIN customers c ON c.customer_id = s.customer_id
        WHERE p.analysis_id = ? AND p.risk_level = ?
    """
    params: list[object] = [analysis_id, level_en]
    if search:
        query += " AND (lower(c.first_name || ' ' || c.last_name) LIKE ? OR lower(coalesce(c.company_customer_number,'')) LIKE ?)"
        params.extend([f"%{search.lower()}%", f"%{search.lower()}%"])
    query += " ORDER BY p.risk_probability DESC, c.last_name, c.first_name"
    with connect(DB_PATH) as connection:
        rows = connection.execute(query, params).fetchall()
    return {
        "analysis_id": analysis_id,
        "risk_level": risk_level,
        "saved_count": len(rows),
        "customers": [
            {
                "customer_id": row["customer_id"],
                "company_customer_number": row["company_customer_number"],
                "first_name": row["first_name"],
                "last_name": row["last_name"],
                "phone": row["phone"],
                "email": row["email"],
                "status": row["status"],
                "churn_date": row["churn_date"],
                "risk_stale": bool(row["risk_stale"]),
                "prediction_at": row["prediction_at"],
                "service": {
                    key: row[key] for key in (
                        "account_length", "number_vmail_messages", "total_day_minutes",
                        "total_day_calls", "total_eve_minutes", "total_eve_calls",
                        "total_night_minutes", "total_night_calls", "total_intl_minutes",
                        "total_intl_calls", "customer_service_calls", "state",
                        "international_plan", "voice_mail_plan",
                    )
                },
                "risk_score": round(row["risk_probability"] * 100, 1),
                "risk_level": {"high": "alto", "medium": "medio", "low": "bajo"}[row["risk_level"]],
            }
            for row in rows
        ],
    }


@app.get("/api/customers/search")
def search_customers(
    field: Literal["phone", "email", "first_name", "last_name", "company_customer_number", "full_name"] = Query(...),
    q: str = Query(..., min_length=1, max_length=120),
):
    needle = _search_text(q, phone=field == "phone")
    if not needle:
        return {
            "query": q, "field": field, "total_count": 0, "active_count": 0,
            "churned_count": 0, "scored_active_count": 0,
            "active_without_score_count": 0, "average_score": 0,
            "risk_distribution": {
                key: {"count": 0, "percentage": 0}
                for key in ("alto", "medio", "bajo")
            },
            "customers": [],
        }

    with connect(DB_PATH) as connection:
        rows = _customer_search_rows(connection)

    customers = []
    for row in rows:
        if field == "phone":
            haystack = _search_text(row["phone"], phone=True)
        elif field == "email":
            haystack = _search_text(row["email"])
        elif field == "first_name":
            haystack = _search_text(row["first_name"])
        elif field == "last_name":
            haystack = _search_text(row["last_name"])
        elif field == "company_customer_number":
            haystack = _search_text(row["company_customer_number"])
        else:
            haystack = _search_text(f"{row['first_name']} {row['last_name']}")
        if needle not in haystack:
            continue
        customers.append({
            "customer_id": row["customer_id"],
            "company_customer_number": row["company_customer_number"],
            "first_name": row["first_name"],
            "last_name": row["last_name"],
            "phone": row["phone"],
            "email": row["email"],
            "status": row["status"],
            "churn_date": row["churn_date"],
            "risk_score": round(row["current_probability"] * 100, 1)
                if row["current_probability"] is not None else None,
            "risk_level": {"high": "alto", "medium": "medio", "low": "bajo"}.get(row["current_level"]),
            "prediction_at": row["prediction_at"],
            "risk_stale": bool(row["risk_stale"]),
            "service": {
                key: row[key] for key in (
                    "account_length", "number_vmail_messages", "total_day_minutes",
                    "total_day_calls", "total_eve_minutes", "total_eve_calls",
                    "total_night_minutes", "total_night_calls", "total_intl_minutes",
                    "total_intl_calls", "customer_service_calls", "state",
                    "international_plan", "voice_mail_plan",
                )
            } if row["latest_snapshot_id"] is not None else None,
        })

    customers.sort(
        key=lambda item: (
            item["risk_score"] is None,
            -(item["risk_score"] or 0),
            item["last_name"].casefold(),
            item["first_name"].casefold(),
        )
    )
    active = [item for item in customers if item["status"] == "active"]
    scored = [item for item in active if item["risk_score"] is not None]
    distribution = {}
    for key in ("alto", "medio", "bajo"):
        quantity = sum(item["risk_level"] == key for item in scored)
        distribution[key] = {
            "count": quantity,
            "percentage": round(quantity / len(scored) * 100, 1) if scored else 0,
        }
    average = sum(item["risk_score"] for item in scored) / len(scored) if scored else 0
    return {
        "query": q,
        "field": field,
        "total_count": len(customers),
        "active_count": len(active),
        "churned_count": len(customers) - len(active),
        "scored_active_count": len(scored),
        "active_without_score_count": len(active) - len(scored),
        "average_score": round(average, 1),
        "risk_distribution": distribution,
        "customers": customers,
    }


@app.post("/api/customers/{customer_id}/preview")
def preview_customer_risk(customer_id: int, update: CustomerUpdate):
    with connect(DB_PATH) as connection:
        exists = connection.execute(
            "SELECT customer_id FROM customers WHERE customer_id = ?",
            (customer_id,),
        ).fetchone()
    if exists is None:
        raise HTTPException(status_code=404, detail="No se encontró la ficha.")
    _manual_profile(update, 0)
    if update.status != "active":
        return {"risk_score": None, "risk_level": None, "message": "Las bajas no reciben un riesgo activo."}
    model_frame = _features_from_manual(update)
    probabilities, levels = _score_frame(model_frame)
    return {
        "risk_score": round(probabilities[0] * 100, 1),
        "risk_level": {"high": "alto", "medium": "medio", "low": "bajo"}[levels[0]],
        "saved": False,
        "message": "Vista previa; se guardará al pulsar Guardar.",
    }


@app.put("/api/customers/{customer_id}")
def update_customer(customer_id: int, update: CustomerUpdate):
    client = ManualClient.model_validate(update.model_dump(exclude={"status", "churn_date"}))
    profile = _manual_profile(client, 0)
    if update.status == "churned":
        parsed = pd.to_datetime(update.churn_date, errors="coerce")
        if pd.isna(parsed):
            raise HTTPException(status_code=400, detail="Indica una fecha de baja válida.")
        churn_date = parsed.date().isoformat()
    else:
        churn_date = None

    model_frame = _features_from_manual(client)
    model_values = model_frame.iloc[0].to_dict()
    now = datetime.now(timezone.utc).isoformat(timespec="microseconds")
    connection = connect(DB_PATH)
    try:
        connection.execute("BEGIN IMMEDIATE")
        current = connection.execute(
            "SELECT * FROM customers WHERE customer_id = ?",
            (customer_id,),
        ).fetchone()
        if current is None:
            raise HTTPException(status_code=404, detail="No se encontró la ficha.")
        _validate_unique_customer(connection, customer_id, update)
        latest = connection.execute(
            """
            SELECT * FROM customer_snapshots
            WHERE customer_id = ?
            ORDER BY captured_at DESC, snapshot_id DESC LIMIT 1
            """,
            (customer_id,),
        ).fetchone()
        service_changed = latest is None or any(
            str(_model_values_from_snapshot(latest).get(key, "")).casefold()
            != str(model_values[key]).casefold()
            for key in FEATURES
        )
        previous_status = current["status"]
        if update.status == "active" and previous_status == "churned":
            connection.execute(
                """
                UPDATE customers
                SET company_customer_number = ?, first_name = ?, last_name = ?,
                    phone = ?, email = ?, status = 'active', churn_date = NULL,
                    risk_stale = 1
                WHERE customer_id = ?
                """,
                (
                    profile["company_customer_number"], profile["first_name"],
                    profile["last_name"], profile["phone"], profile["email"], customer_id,
                ),
            )
        else:
            stale = 1 if update.status == "churned" else current["risk_stale"]
            connection.execute(
                """
                UPDATE customers
                SET company_customer_number = ?, first_name = ?, last_name = ?,
                    phone = ?, email = ?, status = ?, churn_date = ?, risk_stale = ?
                WHERE customer_id = ?
                """,
                (
                    profile["company_customer_number"], profile["first_name"],
                    profile["last_name"], profile["phone"], profile["email"],
                    update.status, churn_date, stale, customer_id,
                ),
            )

        snapshot_id = None
        probability = None
        level = None
        if service_changed:
            snapshot_id = _insert_customer_snapshot(connection, customer_id, model_values, now)
            if update.status == "active":
                probabilities, levels = _score_frame(model_frame)
                probability, level = probabilities[0], levels[0]
                _insert_customer_prediction(
                    connection, snapshot_id, probability, level, "Edición de ficha", now
                )
                connection.execute(
                    "UPDATE customers SET risk_stale = 0 WHERE customer_id = ?",
                    (customer_id,),
                )
            else:
                connection.execute(
                    "UPDATE customers SET risk_stale = 1 WHERE customer_id = ?",
                    (customer_id,),
                )
        connection.commit()
        return {
            "customer_id": customer_id,
            "service_changed": service_changed,
            "risk_score": round(probability * 100, 1) if probability is not None else None,
            "risk_level": {"high": "alto", "medium": "medio", "low": "bajo"}.get(level),
            "message": "Ficha actualizada.",
        }
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


@app.post("/api/customers/{customer_id}/recalculate")
def recalculate_customer_risk(customer_id: int):
    now = datetime.now(timezone.utc).isoformat(timespec="microseconds")
    with connect(DB_PATH) as connection:
        connection.execute("BEGIN IMMEDIATE")
        customer = connection.execute(
            "SELECT status FROM customers WHERE customer_id = ?",
            (customer_id,),
        ).fetchone()
        if customer is None:
            raise HTTPException(status_code=404, detail="No se encontró la ficha.")
        if customer["status"] != "active":
            raise HTTPException(status_code=409, detail="Solo se calcula el riesgo de clientes activos.")
        snapshot = connection.execute(
            """
            SELECT * FROM customer_snapshots
            WHERE customer_id = ?
            ORDER BY captured_at DESC, snapshot_id DESC LIMIT 1
            """,
            (customer_id,),
        ).fetchone()
        if snapshot is None:
            raise HTTPException(status_code=400, detail="La ficha no tiene datos de servicio para calcular el riesgo.")
        values = _model_values_from_snapshot(snapshot)
        model_frame = pd.DataFrame([values], columns=FEATURES)
        probabilities, levels = _score_frame(model_frame)
        _insert_customer_prediction(
            connection, snapshot["snapshot_id"], probabilities[0], levels[0],
            "Recalcular ficha", now,
        )
        connection.execute(
            "UPDATE customers SET risk_stale = 0 WHERE customer_id = ?",
            (customer_id,),
        )
        return {
            "customer_id": customer_id,
            "risk_score": round(probabilities[0] * 100, 1),
            "risk_level": {"high": "alto", "medium": "medio", "low": "bajo"}[levels[0]],
        }


@app.get("/api/customers/{customer_id}")
def customer_detail(customer_id: int):
    with connect(DB_PATH) as connection:
        customer = connection.execute(
            "SELECT * FROM customers WHERE customer_id = ?",
            (customer_id,),
        ).fetchone()
        if customer is None:
            raise HTTPException(status_code=404, detail="No se encontró la ficha.")
        snapshots = connection.execute(
            """
            SELECT * FROM customer_snapshots
            WHERE customer_id = ?
            ORDER BY captured_at DESC, snapshot_id DESC
            """,
            (customer_id,),
        ).fetchall()
        history = connection.execute(
            """
            SELECT s.snapshot_id, s.captured_at, p.risk_probability, p.risk_level,
                   r.analysis_id, r.created_at AS analysis_date, r.model_artifact, r.horizon
            FROM customer_snapshots s
            LEFT JOIN predictions p ON p.snapshot_id = s.snapshot_id
            LEFT JOIN analysis_runs r ON r.analysis_id = p.analysis_id
            WHERE s.customer_id = ?
            ORDER BY s.captured_at DESC, r.analysis_id DESC
            """,
            (customer_id,),
        ).fetchall()
    return {
        "customer": dict(customer),
        "snapshots": [dict(row) for row in snapshots],
        "history": [
            {
                "snapshot_id": row["snapshot_id"],
                "captured_at": row["captured_at"],
                "analysis_id": row["analysis_id"],
                "analysis_date": row["analysis_date"],
                "risk_score": round(row["risk_probability"] * 100, 1) if row["risk_probability"] is not None else None,
                "risk_level": {"high": "alto", "medium": "medio", "low": "bajo"}.get(row["risk_level"]) if row["risk_level"] else None,
                "model_artifact": row["model_artifact"],
                "horizon": row["horizon"],
            }
            for row in history
        ],
    }


@app.patch("/api/customers/{customer_id}/status")
def update_customer_status(customer_id: int, update: CustomerStatusUpdate):
    churn_date = None
    if update.status == "churned":
        parsed = pd.to_datetime(update.churn_date, errors="coerce")
        if pd.isna(parsed):
            raise HTTPException(status_code=400, detail="Indica una fecha de baja válida.")
        churn_date = parsed.date().isoformat()
    with connect(DB_PATH) as connection:
        cursor = connection.execute(
            "UPDATE customers SET status = ?, churn_date = ?, risk_stale = ? WHERE customer_id = ?",
            (update.status, churn_date, 1 if update.status == "active" else 1, customer_id),
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="No se encontró la ficha.")
    return {"customer_id": customer_id, "status": update.status, "churn_date": churn_date}


@app.delete("/api/customers/{customer_id}")
def delete_customer(customer_id: int):
    with connect(DB_PATH) as connection:
        cursor = connection.execute("DELETE FROM customers WHERE customer_id = ?", (customer_id,))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="No se encontró la ficha.")
    return {"deleted": True, "customer_id": customer_id}


@app.get("/", include_in_schema=False)
@app.get("/analisis", include_in_schema=False)
@app.get("/estadisticas", include_in_schema=False)
def frontend():
    return FileResponse(STATIC_DIR / "index.html")
