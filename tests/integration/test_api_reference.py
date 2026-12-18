"""Pruebas de API y persistencia sobre copias temporales de SQLite."""

from __future__ import annotations

import io

import pandas as pd
import pytest

from app import database


def _fila_archivo(payload: dict) -> dict:
    nombres = {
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
    row = {
        "nombre": payload["first_name"],
        "apellidos": payload["last_name"],
        "telefono": payload["phone"],
        "correo electronico": payload["email"],
        "numero de cliente": payload["company_customer_number"],
    }
    row.update({name: payload[key] for name, key in nombres.items()})
    return row


def test_endpoints_get_informacion_del_modelo_y_la_demo(cliente_api):
    health = cliente_api.get("/api/health")
    info = cliente_api.get("/api/model-info")
    summary = cliente_api.get("/api/demo")

    assert health.status_code == 200
    assert health.json()["model_loaded"] is True
    assert health.json()["feature_count"] == 14
    assert info.status_code == 200
    assert info.json()["features"] == [
        "account length", "number vmail messages", "total day minutes",
        "total day calls", "total eve minutes", "total eve calls",
        "total night minutes", "total night calls", "total intl minutes",
        "total intl calls", "customer service calls", "state",
        "international plan", "voice mail plan",
    ]
    assert info.json()["time_horizon"] == "general"
    assert info.json()["risk_thresholds"] == {
        "low": "<30%", "medium": "30–70%", "high": ">70%"
    }
    assert summary.status_code == 200
    assert summary.json()["total_clients"] == 500
    assert summary.json()["time_horizon"].startswith("Riesgo general")


def test_busqueda_grupal_y_detalle_conservan_historial(cliente_api):
    found = cliente_api.get("/api/customers/search", params={"field": "last_name", "q": "Demo"})
    detail = cliente_api.get("/api/customers/1")

    assert found.status_code == 200
    assert found.json()["total_count"] == 20
    assert found.json()["active_count"] == 20
    assert sum(item["count"] for item in found.json()["risk_distribution"].values()) == 20
    assert detail.status_code == 200
    assert detail.json()["customer"]["customer_id"] == 1
    assert len(detail.json()["snapshots"]) == 1
    assert len(detail.json()["history"]) == 1


def test_lista_por_nivel_devuelve_clientes_guardados(cliente_api):
    response = cliente_api.get("/api/customers", params={"risk_level": "alto"})

    assert response.status_code == 200
    assert response.json()["risk_level"] == "alto"
    assert response.json()["saved_count"] == len(response.json()["customers"])
    assert all(customer["risk_level"] == "alto" for customer in response.json()["customers"])


def test_alta_actualizacion_recalculo_y_borrado_conservan_relaciones(
    cliente_api, payload_cliente, base_temporal, modelo_fijo
):
    created = cliente_api.post("/api/analyze/manual", json=payload_cliente)
    assert created.status_code == 200
    assert created.json()["created_customers"] == 1
    assert created.json()["saved_snapshots"] == 1
    assert created.json()["saved_predictions"] == 1
    assert modelo_fijo.columnas_recibidas == [
        "account length", "number vmail messages", "total day minutes",
        "total day calls", "total eve minutes", "total eve calls",
        "total night minutes", "total night calls", "total intl minutes",
        "total intl calls", "customer service calls", "state",
        "international plan", "voice mail plan",
    ]

    search = cliente_api.get(
        "/api/customers/search",
        params={"field": "email", "q": payload_cliente["email"]},
    ).json()
    assert search["total_count"] == 1
    customer_id = search["customers"][0]["customer_id"]

    changed = {**payload_cliente, "status": "active", "total_day_minutes": 181.5}
    updated = cliente_api.put(f"/api/customers/{customer_id}", json=changed)
    assert updated.status_code == 200
    assert updated.json()["service_changed"] is True

    after_update = cliente_api.get(f"/api/customers/{customer_id}").json()
    assert len(after_update["snapshots"]) == 2
    assert len(after_update["history"]) == 2

    profile_only = {**changed, "first_name": "Augusta"}
    profile_update = cliente_api.put(f"/api/customers/{customer_id}", json=profile_only)
    assert profile_update.status_code == 200
    assert profile_update.json()["service_changed"] is False
    after_profile_update = cliente_api.get(f"/api/customers/{customer_id}").json()
    assert len(after_profile_update["snapshots"]) == 2
    assert len(after_profile_update["history"]) == 2

    recalculated = cliente_api.post(f"/api/customers/{customer_id}/recalculate")
    assert recalculated.status_code == 200
    after_recalculation = cliente_api.get(f"/api/customers/{customer_id}").json()
    assert len(after_recalculation["snapshots"]) == 2
    assert len(after_recalculation["history"]) == 3

    with database.connect(base_temporal) as connection:
        before_delete = {
            "customer": connection.execute("SELECT COUNT(*) FROM customers WHERE customer_id = ?", (customer_id,)).fetchone()[0],
            "snapshots": connection.execute("SELECT COUNT(*) FROM customer_snapshots WHERE customer_id = ?", (customer_id,)).fetchone()[0],
            "predictions": connection.execute(
                "SELECT COUNT(*) FROM predictions p JOIN customer_snapshots s ON s.snapshot_id=p.snapshot_id WHERE s.customer_id=?",
                (customer_id,),
            ).fetchone()[0],
        }
    assert before_delete == {"customer": 1, "snapshots": 2, "predictions": 3}

    deleted = cliente_api.delete(f"/api/customers/{customer_id}")
    assert deleted.status_code == 200
    assert cliente_api.get(f"/api/customers/{customer_id}").status_code == 404
    with database.connect(base_temporal) as connection:
        assert connection.execute("SELECT COUNT(*) FROM customer_snapshots WHERE customer_id = ?", (customer_id,)).fetchone()[0] == 0
        assert connection.execute(
            "SELECT COUNT(*) FROM predictions p JOIN customer_snapshots s ON s.snapshot_id=p.snapshot_id WHERE s.customer_id=?",
            (customer_id,),
        ).fetchone()[0] == 0


@pytest.mark.parametrize("extension", ["csv", "xlsx"])
def test_importacion_csv_y_excel_persiste_perfil_y_prediccion(
    cliente_api, payload_cliente, extension
):
    frame = pd.DataFrame([_fila_archivo(payload_cliente)])
    content = io.BytesIO()
    if extension == "csv":
        content.write(frame.to_csv(index=False).encode("utf-8"))
        media_type = "text/csv"
    else:
        frame.to_excel(content, index=False)
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    content.seek(0)

    response = cliente_api.post(
        "/api/analyze/file",
        files={"file": (f"clientes.{extension}", content, media_type)},
    )

    assert response.status_code == 200, response.text
    assert response.json()["created_customers"] == 1
    assert response.json()["saved_snapshots"] == 1
    assert response.json()["saved_predictions"] == 1
    search = cliente_api.get(
        "/api/customers/search",
        params={"field": "email", "q": payload_cliente["email"]},
    ).json()
    assert search["total_count"] == 1


def test_importacion_con_identidad_incompleta_se_analiza_sin_guardar(
    cliente_api, payload_cliente, base_temporal
):
    row = _fila_archivo(payload_cliente)
    row.pop("nombre")
    content = pd.DataFrame([row]).to_csv(index=False).encode("utf-8")

    response = cliente_api.post(
        "/api/analyze/file",
        files={"file": ("temporal.csv", content, "text/csv")},
    )

    assert response.status_code == 200
    assert response.json()["temporary_rows"] == 1
    assert response.json()["persistent"] is False
    with database.connect(base_temporal) as connection:
        assert connection.execute("SELECT COUNT(*) FROM customers").fetchone()[0] == 500


def test_importacion_rechaza_valores_invalidos_sin_escrituras_parciales(
    cliente_api, payload_cliente, base_temporal
):
    row = _fila_archivo(payload_cliente)
    row["total day minutes"] = "no es un número"
    content = pd.DataFrame([row]).to_csv(index=False).encode("utf-8")

    response = cliente_api.post(
        "/api/analyze/file",
        files={"file": ("invalido.csv", content, "text/csv")},
    )

    assert response.status_code == 400
    with database.connect(base_temporal) as connection:
        assert connection.execute("SELECT COUNT(*) FROM customers").fetchone()[0] == 500
        assert connection.execute("SELECT COUNT(*) FROM customer_snapshots").fetchone()[0] == 500
        assert connection.execute("SELECT COUNT(*) FROM predictions").fetchone()[0] == 500


def test_coincidencia_por_contacto_pide_confirmacion_y_no_duplica(
    cliente_api, payload_cliente, base_temporal
):
    payload_cliente["company_customer_number"] = None
    first = cliente_api.post("/api/analyze/manual", json=payload_cliente)
    assert first.status_code == 200

    updated_profile = {**payload_cliente, "first_name": "Augusta"}
    needs_confirmation = cliente_api.post("/api/analyze/manual", json=updated_profile)
    assert needs_confirmation.status_code == 409
    assert needs_confirmation.json()["detail"]["code"] == "MATCH_CONFIRMATION_REQUIRED"
    with database.connect(base_temporal) as connection:
        assert connection.execute("SELECT COUNT(*) FROM customers").fetchone()[0] == 501

    confirmed = cliente_api.post(
        "/api/analyze/manual", json={**updated_profile, "confirm_matches": True}
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["created_customers"] == 0
    assert confirmed.json()["updated_customers"] == 1
    with database.connect(base_temporal) as connection:
        assert connection.execute("SELECT COUNT(*) FROM customers").fetchone()[0] == 501
        assert connection.execute(
            "SELECT first_name FROM customers WHERE email = ?", (payload_cliente["email"],)
        ).fetchone()[0] == "Augusta"


def test_contacto_ambiguo_se_rechaza_sin_guardar(cliente_api, payload_cliente, base_temporal):
    with database.connect(base_temporal) as connection:
        connection.executemany(
            """INSERT INTO customers
               (company_customer_number, first_name, last_name, phone, email,
                status, churn_date, created_at)
               VALUES (NULL, ?, ?, ?, ?, 'active', NULL, '2026-01-01T00:00:00+00:00')""",
            [
                ("Cliente", "Uno", "+1-415-555-1010", "uno@example.com"),
                ("Cliente", "Dos", "+1-415-555-2020", "dos@example.com"),
            ],
        )

    ambiguous = {
        **payload_cliente,
        "company_customer_number": None,
        "phone": "+1-415-555-1010",
        "email": "dos@example.com",
    }
    response = cliente_api.post("/api/analyze/manual", json=ambiguous)

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "AMBIGUOUS_CONTACT"
    with database.connect(base_temporal) as connection:
        assert connection.execute("SELECT COUNT(*) FROM customers").fetchone()[0] == 502
        assert connection.execute("SELECT COUNT(*) FROM customer_snapshots").fetchone()[0] == 500


def test_baja_y_reactivacion_dejan_el_riesgo_desactualizado_hasta_recalcular(
    cliente_api, payload_cliente
):
    created = cliente_api.post("/api/analyze/manual", json=payload_cliente)
    assert created.status_code == 200
    result = cliente_api.get(
        "/api/customers/search",
        params={"field": "email", "q": payload_cliente["email"]},
    ).json()
    customer_id = result["customers"][0]["customer_id"]

    churned = cliente_api.patch(
        f"/api/customers/{customer_id}/status",
        json={"status": "churned", "churn_date": "2026-12-01"},
    )
    assert churned.status_code == 200
    inactive = cliente_api.get(
        "/api/customers/search",
        params={"field": "email", "q": payload_cliente["email"]},
    ).json()["customers"][0]
    assert inactive["status"] == "churned"
    assert inactive["risk_score"] is None

    active = cliente_api.patch(
        f"/api/customers/{customer_id}/status", json={"status": "active"}
    )
    assert active.status_code == 200
    stale = cliente_api.get(
        "/api/customers/search",
        params={"field": "email", "q": payload_cliente["email"]},
    ).json()["customers"][0]
    assert stale["status"] == "active"
    assert stale["risk_stale"] is True
    assert stale["risk_score"] is None

    recalculated = cliente_api.post(f"/api/customers/{customer_id}/recalculate")
    assert recalculated.status_code == 200
    current = cliente_api.get(
        "/api/customers/search",
        params={"field": "email", "q": payload_cliente["email"]},
    ).json()["customers"][0]
    assert current["risk_stale"] is False
    assert current["risk_score"] == 65.0
