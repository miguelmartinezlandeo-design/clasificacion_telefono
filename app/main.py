from __future__ import annotations

import io
import re
import unicodedata
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Literal

import pandas as pd
from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from openpyxl import Workbook
from pydantic import BaseModel, Field

from app.application.dto import (
    AnalyzeCustomersDTO,
    CustomerAnalysisInputDTO,
    CustomerProfileDTO,
    CustomerSearchCriteriaDTO,
    PreviewRiskRequestDTO,
    ServiceFeaturesDTO,
)
from app.application.ports.tabular_file_reader import TabularFileReader
from app.application.use_cases import (
    GetCustomerDetail,
    GetCustomerSummary,
    ListCustomersByRisk,
    SearchCustomers,
)
from app.application.use_cases.customer_analysis import (
    AnalyzeCustomers,
    PreviewRisk,
    RecalculateRisk,
)
from app.application.use_cases.customer_management import (
    ChangeCustomerStatus,
    DeleteCustomer,
    UpdateCustomer,
)
from app.database import DB_PATH, connect, initialize_database
from app.domain.value_objects.customer_status import CustomerStatus
from app.domain.value_objects.risk_level import RiskLevel
from app.presentation import (
    PresentationContainer,
    init_presentation,
    register_exception_handlers,
)
from app.presentation.dependencies import (
    get_analyze_customers_use_case,
    get_change_customer_status_use_case,
    get_customer_detail_use_case,
    get_customer_summary_use_case,
    get_delete_customer_use_case,
    get_file_reader,
    get_list_customers_by_risk_use_case,
    get_presentation_container,
    get_preview_risk_use_case,
    get_recalculate_risk_use_case,
    get_search_customers_use_case,
    get_update_customer_use_case,
)
from app.presentation.presenters import (
    present_analysis_result,
    present_customer_detail,
    present_customer_list_by_risk,
    present_customer_search_result,
    present_customer_status_update,
    present_customer_summary,
    present_customer_update,
    present_risk_assessment,
)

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

# Referencias conservadas para pruebas unitarias aisladas; el modelo real se carga en lifespan.
model = None
model_error: str | None = None


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database()
    init_presentation(app, database_path=DB_PATH, model_path=MODEL_PATH)
    yield


app = FastAPI(title="ClienteAlerta", version="0.2.0", lifespan=lifespan)
register_exception_handlers(app)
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


@app.get("/api/health")
def health(
    container: PresentationContainer = Depends(get_presentation_container),
):
    with connect(DB_PATH) as connection:
        counts = {
            table: connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in ("customers", "customer_snapshots", "analysis_runs", "predictions")
        }
    model_loaded = container.predictor is not None
    return {
        "status": "ok" if model_loaded else "model_unavailable",
        "model_loaded": model_loaded,
        "model_warning": container.model_warning,
        "feature_count": len(FEATURES),
        "database": str(DB_PATH.name),
        "table_counts": counts,
    }


@app.get("/api/model-info")
def model_info(
    container: PresentationContainer = Depends(get_presentation_container),
):
    return {
        "features": FEATURES,
        "feature_count": len(FEATURES),
        "risk_thresholds": {"low": "<30%", "medium": "30–70%", "high": ">70%"},
        "time_horizon": "general",
        "warning": container.model_warning,
    }


@app.get("/api/demo")
def demo(
    use_case: GetCustomerSummary = Depends(get_customer_summary_use_case),
    container: PresentationContainer = Depends(get_presentation_container),
):
    summary = use_case.execute()
    if summary.total_count == 0:
        raise HTTPException(status_code=503, detail="La base no contiene fichas de clientes.")
    return present_customer_summary(summary, model_warning=container.model_warning)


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


@app.post("/api/analyze/file")
async def analyze_file(
    file: UploadFile = File(...),
    confirm_matches: bool = Form(False),
    file_reader: TabularFileReader = Depends(get_file_reader),
    use_case: AnalyzeCustomers = Depends(get_analyze_customers_use_case),
    container: PresentationContainer = Depends(get_presentation_container),
):
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="El archivo supera el límite de 10 MB.")
    try:
        parsed = file_reader.read(content, file.filename or "")
    except ValueError as error:
        if "tamaño máximo" in str(error).lower():
            raise HTTPException(status_code=413, detail=str(error)) from error
        raise HTTPException(status_code=400, detail=str(error)) from error

    result = use_case.execute(
        AnalyzeCustomersDTO(
            source_label=parsed.source_label,
            records=parsed.records,
            confirm_matches=confirm_matches,
        )
    )
    return present_analysis_result(result, model_warning=container.model_warning)


def _service_dto_from_manual(client: ManualClient) -> ServiceFeaturesDTO:
    return ServiceFeaturesDTO(
        account_length=client.account_length,
        number_vmail_messages=client.number_vmail_messages,
        total_day_minutes=client.total_day_minutes,
        total_day_calls=client.total_day_calls,
        total_eve_minutes=client.total_eve_minutes,
        total_eve_calls=client.total_eve_calls,
        total_night_minutes=client.total_night_minutes,
        total_night_calls=client.total_night_calls,
        total_intl_minutes=client.total_intl_minutes,
        total_intl_calls=client.total_intl_calls,
        customer_service_calls=client.customer_service_calls,
        state=client.state.strip(),
        international_plan=client.international_plan,
        voice_mail_plan=client.voice_mail_plan,
    )


def _profile_dto_from_manual(
    client: ManualClient,
    *,
    status: CustomerStatus = CustomerStatus.ACTIVE,
    churn_date: date | None = None,
) -> CustomerProfileDTO:
    return CustomerProfileDTO(
        first_name=client.first_name,
        last_name=client.last_name,
        phone=client.phone,
        email=client.email,
        company_customer_number=client.company_customer_number,
        status=status,
        churn_date=churn_date,
    )


@app.post("/api/analyze/manual")
def analyze_manual(
    entry: ManualEntry,
    use_case: AnalyzeCustomers = Depends(get_analyze_customers_use_case),
    container: PresentationContainer = Depends(get_presentation_container),
):
    record = CustomerAnalysisInputDTO(
        row_number=1,
        profile=_profile_dto_from_manual(entry),
        service=_service_dto_from_manual(entry),
    )
    result = use_case.execute(
        AnalyzeCustomersDTO(
            source_label="Entrada manual",
            records=(record,),
            confirm_matches=entry.confirm_matches,
        )
    )
    payload = present_analysis_result(result, model_warning=container.model_warning)
    payload["client_risk"] = (
        payload["client_results"][0]["risk_level"] if payload["client_results"] else None
    )
    return payload


@app.post("/api/analyze/manual-batch")
def analyze_manual_batch(
    batch: ManualBatch,
    use_case: AnalyzeCustomers = Depends(get_analyze_customers_use_case),
    container: PresentationContainer = Depends(get_presentation_container),
):
    records = tuple(
        CustomerAnalysisInputDTO(
            row_number=index + 1,
            profile=_profile_dto_from_manual(client),
            service=_service_dto_from_manual(client),
        )
        for index, client in enumerate(batch.clients)
    )
    result = use_case.execute(
        AnalyzeCustomersDTO(
            source_label="Entrada manual",
            records=records,
            confirm_matches=batch.confirm_matches,
        )
    )
    return present_analysis_result(result, model_warning=container.model_warning)


@app.get("/api/customers")
def list_customers(
    risk_level: Literal["alto", "medio", "bajo"] = Query(...),
    analysis_id: int | None = Query(None, gt=0),
    search: str | None = None,
    use_case: ListCustomersByRisk = Depends(get_list_customers_by_risk_use_case),
):
    level = {"alto": RiskLevel.HIGH, "medio": RiskLevel.MEDIUM, "bajo": RiskLevel.LOW}[risk_level]
    items = use_case.execute(level=level, analysis_id=analysis_id, query=search)
    return present_customer_list_by_risk(risk_level, items, analysis_id=analysis_id)


@app.get("/api/customers/search")
def search_customers(
    field: Literal["phone", "email", "first_name", "last_name", "company_customer_number", "full_name"] = Query(...),
    q: str = Query(..., min_length=1, max_length=120),
    use_case: SearchCustomers = Depends(get_search_customers_use_case),
):
    result = use_case.execute(CustomerSearchCriteriaDTO(field=field, query=q))
    return present_customer_search_result(result)


@app.post("/api/customers/{customer_id}/preview")
def preview_customer_risk(
    customer_id: int,
    update: CustomerUpdate,
    use_case: PreviewRisk = Depends(get_preview_risk_use_case),
):
    assessment = use_case.execute(
        PreviewRiskRequestDTO(
            customer_id=customer_id,
            service=_service_dto_from_manual(update),
            proposed_status=CustomerStatus(update.status),
        )
    )
    if assessment.probability is None:
        return {
            "risk_score": None,
            "risk_level": None,
            "message": "Las bajas no reciben un riesgo activo.",
        }
    return present_risk_assessment(
        assessment,
        saved=False,
        message="Vista previa; se guardará al pulsar Guardar.",
    )


def _parse_optional_date(raw_date: str | None) -> date | None:
    if raw_date is None:
        return None
    text = raw_date.strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError as error:
        raise HTTPException(status_code=400, detail="Indica una fecha de baja válida.") from error


@app.put("/api/customers/{customer_id}")
def update_customer(
    customer_id: int,
    update: CustomerUpdate,
    use_case: UpdateCustomer = Depends(get_update_customer_use_case),
):
    parsed_date = _parse_optional_date(update.churn_date)
    profile = CustomerProfileDTO(
        first_name=update.first_name,
        last_name=update.last_name,
        phone=update.phone,
        email=update.email,
        company_customer_number=(
            update.company_customer_number
            if update.company_customer_number is not None
            else ""
        ),
        status=CustomerStatus(update.status),
        churn_date=parsed_date,
    )
    service = ServiceFeaturesDTO(
        account_length=update.account_length,
        number_vmail_messages=update.number_vmail_messages,
        total_day_minutes=update.total_day_minutes,
        total_day_calls=update.total_day_calls,
        total_eve_minutes=update.total_eve_minutes,
        total_eve_calls=update.total_eve_calls,
        total_night_minutes=update.total_night_minutes,
        total_night_calls=update.total_night_calls,
        total_intl_minutes=update.total_intl_minutes,
        total_intl_calls=update.total_intl_calls,
        customer_service_calls=update.customer_service_calls,
        state=update.state.strip(),
        international_plan=update.international_plan,
        voice_mail_plan=update.voice_mail_plan,
    )
    result = use_case.execute(customer_id, profile, service)
    return present_customer_update(result)


@app.post("/api/customers/{customer_id}/recalculate")
def recalculate_customer_risk(
    customer_id: int,
    use_case: RecalculateRisk = Depends(get_recalculate_risk_use_case),
):
    assessment = use_case.execute(customer_id)
    return present_risk_assessment(assessment)


@app.get("/api/customers/{customer_id}")
def customer_detail(
    customer_id: int,
    use_case: GetCustomerDetail = Depends(get_customer_detail_use_case),
):
    detail = use_case.execute(customer_id)
    return present_customer_detail(detail)


@app.patch("/api/customers/{customer_id}/status")
def update_customer_status(
    customer_id: int,
    update: CustomerStatusUpdate,
    use_case: ChangeCustomerStatus = Depends(get_change_customer_status_use_case),
):
    parsed_date = _parse_optional_date(update.churn_date)
    saved = use_case.execute(customer_id, CustomerStatus(update.status), churn_date=parsed_date)
    return present_customer_status_update(saved)


@app.delete("/api/customers/{customer_id}")
def delete_customer(
    customer_id: int,
    use_case: DeleteCustomer = Depends(get_delete_customer_use_case),
):
    use_case.execute(customer_id)
    return {"deleted": True, "customer_id": customer_id}


@app.get("/", include_in_schema=False)
@app.get("/analisis", include_in_schema=False)
@app.get("/estadisticas", include_in_schema=False)
def frontend():
    return FileResponse(STATIC_DIR / "index.html")
