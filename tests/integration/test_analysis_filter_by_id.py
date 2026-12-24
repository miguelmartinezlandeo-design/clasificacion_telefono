"""Pruebas de filtrado por analysis_id tras importar Excel y vista global."""

from __future__ import annotations

import io
from pathlib import Path

import pandas as pd

from app import main
from app.application.dto import PredictorMetadataDTO
from app.domain.value_objects.risk_probability import RiskProbability
from app.presentation.dependencies import get_predictor


def _excel_row(index: int, payload: dict) -> dict:
    return {
        "nombre": f"Excel{index}",
        "apellidos": "PruebaFiltro",
        "telefono": f"+1-415-555-{8000 + index:04d}",
        "correo electronico": f"excel.filtro.{index}@example.com",
        "numero de cliente": f"XLS-FILTRO-{index:03d}",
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


def test_importacion_excel_30_clientes_filtra_por_analysis_id_sin_mezclar_global(
    cliente_api, payload_cliente
):
    # Otro análisis previo en la misma base temporal para verificar que no contamina.
    prior_batch = cliente_api.post(
        "/api/analyze/manual",
        json={
            **payload_cliente,
            "email": "previo.aislado@example.com",
            "phone": "+1-415-555-7999",
            "company_customer_number": "PREV-001",
        },
    )
    assert prior_batch.status_code == 200
    prior_id = prior_batch.json()["analysis_id"]

    # 4 alto (>0.70), 6 medio (0.30-0.70), 20 bajo (<0.30).
    scores = [0.85] * 4 + [0.50] * 6 + [0.15] * 20

    class SequencedPredictor:
        metadata = PredictorMetadataDTO("fake-excel.joblib", "1.9.0")

        def validate_features(self, features) -> None:
            return None

        def predict_many(self, features):
            assert len(features) == 30
            return tuple(RiskProbability(value) for value in scores)

    previous_override = main.app.dependency_overrides.get(get_predictor)
    main.app.dependency_overrides[get_predictor] = lambda: SequencedPredictor()
    try:
        frame = pd.DataFrame([_excel_row(i, payload_cliente) for i in range(1, 31)])
        buffer = io.BytesIO()
        frame.to_excel(buffer, index=False)
        buffer.seek(0)

        upload = cliente_api.post(
            "/api/analyze/file",
            files={
                "file": (
                    "clientes_30.xlsx",
                    buffer,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )
    finally:
        if previous_override is not None:
            main.app.dependency_overrides[get_predictor] = previous_override
        else:
            main.app.dependency_overrides.pop(get_predictor, None)

    assert upload.status_code == 200, upload.text
    summary = upload.json()
    analysis_id = summary["analysis_id"]
    assert analysis_id is not None
    assert analysis_id != prior_id
    assert summary["total_clients"] == 30
    assert summary["risk_distribution"]["alto"]["count"] == 4
    assert summary["risk_distribution"]["medio"]["count"] == 6
    assert summary["risk_distribution"]["bajo"]["count"] == 20

    alto = cliente_api.get(
        "/api/customers",
        params={"risk_level": "alto", "analysis_id": analysis_id},
    )
    medio = cliente_api.get(
        "/api/customers",
        params={"risk_level": "medio", "analysis_id": analysis_id},
    )
    bajo = cliente_api.get(
        "/api/customers",
        params={"risk_level": "bajo", "analysis_id": analysis_id},
    )

    assert alto.status_code == 200
    assert medio.status_code == 200
    assert bajo.status_code == 200

    assert alto.json()["saved_count"] == 4
    assert len(alto.json()["customers"]) == 4
    assert all(
        item["company_customer_number"].startswith("XLS-FILTRO-")
        for item in alto.json()["customers"]
    )

    assert medio.json()["saved_count"] == 6
    assert len(medio.json()["customers"]) == 6
    assert all(
        item["company_customer_number"].startswith("XLS-FILTRO-")
        for item in medio.json()["customers"]
    )

    assert bajo.json()["saved_count"] == 20
    assert len(bajo.json()["customers"]) == 20
    assert all(
        item["company_customer_number"].startswith("XLS-FILTRO-")
        for item in bajo.json()["customers"]
    )

    # La vista global (sin analysis_id) sigue devolviendo toda la cartera, no solo los 4 del Excel.
    global_alto = cliente_api.get("/api/customers", params={"risk_level": "alto"})
    assert global_alto.status_code == 200
    assert global_alto.json()["saved_count"] > 4


def test_frontend_conserva_analysis_id_y_ofrece_boton_cartera_global():
    js_path = Path("app/static/app.js")
    content = js_path.read_text(encoding="utf-8")

    assert "async function loadCustomers(riskLevel,analysisId=null,page=1)" in content
    assert 'params.set("analysis_id",String(normalizedAnalysisId))' in content
    assert "loadCustomers(risk.riskLevel,risk.analysisId,page)" in content
    assert 'id="view-global-button"' in content
    assert "clearSummary()" in content
    assert "const PAGE_SIZE=10;" in content
    assert 'id="customer-pagination"' in content
    assert "renderCustomerPagination(" in content
    assert "sortCustomersByRisk(" in content
