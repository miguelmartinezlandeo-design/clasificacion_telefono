"""Pruebas de integración HTTP para las cinco rutas migradas de análisis y predicción."""

from __future__ import annotations

import ast
import inspect
import io

import pandas as pd
import pytest

from app import database, main
from app.presentation.dependencies import get_predictor


def _fila_archivo(payload: dict) -> dict:
    return {
        "nombre": payload["first_name"],
        "apellidos": payload["last_name"],
        "telefono": payload["phone"],
        "correo electronico": payload["email"],
        "numero de cliente": payload["company_customer_number"],
        "account length": payload["account_length"],
        "number vmail messages": payload["number_vmail_messages"],
        "total day minutes": payload["total_day_minutes"],
        "total day calls": payload["total_day_calls"],
        "total eve minutes": payload["total_eve_minutes"],
        "total eve calls": payload["total_eve_calls"],
        "total night minutes": payload["total_night_minutes"],
        "total night calls": payload["total_night_calls"],
        "total intl minutes": payload["total_intl_minutes"],
        "total intl calls": payload["total_intl_calls"],
        "customer service calls": payload["customer_service_calls"],
        "state": payload["state"],
        "international plan": payload["international_plan"],
        "voice mail plan": payload["voice_mail_plan"],
    }


def test_preview_valido_no_persiste_y_cliente_inexistente_devuelve_404(
    cliente_api, payload_cliente, base_temporal
):
    cliente_api.post("/api/analyze/manual", json=payload_cliente)
    found = cliente_api.get(
        "/api/customers/search",
        params={"field": "email", "q": payload_cliente["email"]},
    ).json()
    customer_id = found["customers"][0]["customer_id"]

    preview = cliente_api.post(
        f"/api/customers/{customer_id}/preview",
        json={**payload_cliente, "total_day_minutes": 300.0, "status": "active"},
    )
    assert preview.status_code == 200
    body = preview.json()
    assert body["saved"] is False
    assert body["risk_score"] == 65.0
    assert body["risk_level"] == "medio"

    churned_preview = cliente_api.post(
        f"/api/customers/{customer_id}/preview",
        json={**payload_cliente, "status": "churned"},
    )
    assert churned_preview.status_code == 200
    assert churned_preview.json()["risk_score"] is None
    assert churned_preview.json()["risk_level"] is None

    with database.connect(base_temporal) as connection:
        snapshots = connection.execute(
            "SELECT COUNT(*) FROM customer_snapshots WHERE customer_id = ?",
            (customer_id,),
        ).fetchone()[0]
    assert snapshots == 1

    not_found = cliente_api.post(
        "/api/customers/999999/preview",
        json={**payload_cliente, "status": "active"},
    )
    assert not_found.status_code == 404


def test_recalculate_persiste_prediccion_y_rechaza_inexistente_o_baja(
    cliente_api, payload_cliente
):
    cliente_api.post("/api/analyze/manual", json=payload_cliente)
    found = cliente_api.get(
        "/api/customers/search",
        params={"field": "email", "q": payload_cliente["email"]},
    ).json()
    customer_id = found["customers"][0]["customer_id"]

    recalculated = cliente_api.post(f"/api/customers/{customer_id}/recalculate")
    assert recalculated.status_code == 200
    assert recalculated.json() == {
        "customer_id": customer_id,
        "risk_score": 65.0,
        "risk_level": "medio",
    }

    detail = cliente_api.get(f"/api/customers/{customer_id}").json()
    assert len(detail["snapshots"]) == 1
    assert len(detail["history"]) == 2

    assert cliente_api.post("/api/customers/999999/recalculate").status_code == 404

    cliente_api.patch(
        f"/api/customers/{customer_id}/status",
        json={"status": "churned", "churn_date": "2026-12-10"},
    )
    inactive = cliente_api.post(f"/api/customers/{customer_id}/recalculate")
    assert inactive.status_code == 409


def test_analyze_manual_y_manual_batch_conservan_orden_y_rechazan_lote_con_fila_invalida(
    cliente_api, payload_cliente, base_temporal
):
    manual = cliente_api.post("/api/analyze/manual", json=payload_cliente)
    assert manual.status_code == 200
    manual_body = manual.json()
    assert manual_body["client_risk"] == "medio"
    assert manual_body["created_customers"] == 1

    batch_ok = cliente_api.post(
        "/api/analyze/manual-batch",
        json={
            "clients": [
                {
                    **payload_cliente,
                    "email": "uno.lote@example.com",
                    "phone": "+1-415-555-7001",
                    "company_customer_number": "LOTE-1",
                },
                {
                    **payload_cliente,
                    "email": "dos.lote@example.com",
                    "phone": "+1-415-555-7002",
                    "company_customer_number": "LOTE-2",
                },
            ]
        },
    )
    assert batch_ok.status_code == 200
    batch_body = batch_ok.json()
    assert batch_body["total_clients"] == 2
    assert batch_body["created_customers"] == 2
    assert [item["row"] for item in batch_body["client_results"]] == [1, 2]

    batch_invalid = cliente_api.post(
        "/api/analyze/manual-batch",
        json={
            "clients": [
                {
                    **payload_cliente,
                    "email": "tres.lote@example.com",
                    "phone": "+1-415-555-7003",
                    "company_customer_number": "LOTE-3",
                },
                {
                    **payload_cliente,
                    "email": "cuatro.lote@example.com",
                    "phone": "+1-415-555-7004",
                    "company_customer_number": "LOTE-4",
                    "state": "   ",
                },
            ]
        },
    )
    assert batch_invalid.status_code == 400
    with database.connect(base_temporal) as connection:
        assert connection.execute("SELECT COUNT(*) FROM customers").fetchone()[0] == 503


@pytest.mark.parametrize("extension", ["csv", "xlsx"])
def test_analyze_file_csv_y_xlsx_validos_persisten_y_devuelven_resumen(
    cliente_api, payload_cliente, extension: str
):
    frame = pd.DataFrame([_fila_archivo(payload_cliente)])
    buffer = io.BytesIO()
    if extension == "csv":
        buffer.write(frame.to_csv(index=False).encode("utf-8"))
        media_type = "text/csv"
    else:
        frame.to_excel(buffer, index=False)
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    buffer.seek(0)

    response = cliente_api.post(
        "/api/analyze/file",
        files={"file": (f"valido.{extension}", buffer, media_type)},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["created_customers"] == 1
    assert body["saved_predictions"] == 1
    assert body["average_score"] == 65.0
    assert body["risk_levels"] == {"low_below": 30, "high_above": 70}


def test_analyze_file_rechaza_archivo_corrupto_y_demasiado_grande(
    cliente_api, base_temporal
):
    corrupt = cliente_api.post(
        "/api/analyze/file",
        files={"file": ("corrupto.xlsx", b"esto-no-es-un-excel", "application/octet-stream")},
    )
    assert corrupt.status_code == 400

    oversized = b"a" * (main.MAX_UPLOAD_BYTES + 1)
    too_large = cliente_api.post(
        "/api/analyze/file",
        files={"file": ("grande.csv", oversized, "text/csv")},
    )
    assert too_large.status_code == 413

    with database.connect(base_temporal) as connection:
        assert connection.execute("SELECT COUNT(*) FROM customers").fetchone()[0] == 500


def test_fallo_del_predictor_devuelve_500_y_no_deja_escrituras(
    cliente_api, payload_cliente, base_temporal
):
    class BrokenPredictor:
        metadata = None

        def validate_features(self, features):
            return None

        def predict_many(self, features):
            raise RuntimeError("Fallo simulado de inferencia")

    previous_override = main.app.dependency_overrides.get(get_predictor)
    main.app.dependency_overrides[get_predictor] = lambda: BrokenPredictor()
    try:
        response = cliente_api.post("/api/analyze/manual", json=payload_cliente)
    finally:
        if previous_override is not None:
            main.app.dependency_overrides[get_predictor] = previous_override
        else:
            main.app.dependency_overrides.pop(get_predictor, None)

    assert response.status_code == 500
    with database.connect(base_temporal) as connection:
        assert connection.execute("SELECT COUNT(*) FROM customers").fetchone()[0] == 500
        assert connection.execute("SELECT COUNT(*) FROM analysis_runs").fetchone()[0] == 1


@pytest.mark.parametrize(
    "handler",
    [
        main.preview_customer_risk,
        main.recalculate_customer_risk,
        main.analyze_manual,
        main.analyze_manual_batch,
        main.analyze_file,
    ],
)
def test_rutas_de_analisis_migradas_no_contienen_sql_ni_pandas(handler):
    source = inspect.getsource(handler)
    tree = ast.parse(source)
    called_names = {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }

    assert "connect" not in called_names
    assert "pd." not in source
    for keyword in ("SELECT ", "INSERT ", "UPDATE ", "DELETE "):
        assert keyword not in source.upper()
