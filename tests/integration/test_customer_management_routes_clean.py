"""Pruebas de integración HTTP para las rutas migradas de gestión de clientes."""

from __future__ import annotations

import ast
import inspect

import pytest

from app import database, main
from app.presentation.dependencies import get_predictor


def test_put_actualiza_ficha_y_persiste_cambios_en_sqlite(
    cliente_api, payload_cliente
):
    created = cliente_api.post("/api/analyze/manual", json=payload_cliente)
    assert created.status_code == 200

    found = cliente_api.get(
        "/api/customers/search",
        params={"field": "email", "q": payload_cliente["email"]},
    ).json()
    customer_id = found["customers"][0]["customer_id"]

    updated_payload = {
        **payload_cliente,
        "first_name": "Augusta",
        "total_day_minutes": 195.0,
        "status": "active",
    }
    response = cliente_api.put(f"/api/customers/{customer_id}", json=updated_payload)

    assert response.status_code == 200
    body = response.json()
    assert body["customer_id"] == customer_id
    assert body["service_changed"] is True
    assert body["risk_level"] in {"alto", "medio", "bajo"}
    assert body["message"] == "Ficha actualizada."

    detail = cliente_api.get(f"/api/customers/{customer_id}").json()
    assert detail["customer"]["first_name"] == "Augusta"
    assert len(detail["snapshots"]) == 2
    assert len(detail["history"]) == 2


def test_put_cliente_inexistente_devuelve_404(cliente_api, payload_cliente):
    response = cliente_api.put(
        "/api/customers/999999",
        json={**payload_cliente, "status": "active"},
    )

    assert response.status_code == 404


def test_put_datos_invalidos_y_duplicados_devuelven_400_y_409(
    cliente_api, payload_cliente
):
    cliente_api.post("/api/analyze/manual", json=payload_cliente)
    second = {
        **payload_cliente,
        "phone": "+1-415-555-9999",
        "email": "otra.persona@example.com",
        "company_customer_number": "TEST-REF-002",
    }
    cliente_api.post("/api/analyze/manual", json=second)

    found = cliente_api.get(
        "/api/customers/search",
        params={"field": "email", "q": second["email"]},
    ).json()
    second_id = found["customers"][0]["customer_id"]

    invalid_email = cliente_api.put(
        f"/api/customers/{second_id}",
        json={**second, "email": "correo-invalido", "status": "active"},
    )
    assert invalid_email.status_code == 400

    duplicate_phone = cliente_api.put(
        f"/api/customers/{second_id}",
        json={**second, "phone": payload_cliente["phone"], "status": "active"},
    )
    assert duplicate_phone.status_code == 409


def test_patch_status_cambia_estado_y_persiste_risk_stale(cliente_api, payload_cliente):
    cliente_api.post("/api/analyze/manual", json=payload_cliente)
    found = cliente_api.get(
        "/api/customers/search",
        params={"field": "email", "q": payload_cliente["email"]},
    ).json()
    customer_id = found["customers"][0]["customer_id"]

    to_churned = cliente_api.patch(
        f"/api/customers/{customer_id}/status",
        json={"status": "churned", "churn_date": "2026-12-10"},
    )
    assert to_churned.status_code == 200
    assert to_churned.json() == {
        "customer_id": customer_id,
        "status": "churned",
        "churn_date": "2026-12-10",
    }

    detail_churned = cliente_api.get(f"/api/customers/{customer_id}").json()
    assert detail_churned["customer"]["status"] == "churned"
    assert detail_churned["customer"]["churn_date"] == "2026-12-10"
    assert detail_churned["customer"]["risk_stale"] is True

    to_active = cliente_api.patch(
        f"/api/customers/{customer_id}/status",
        json={"status": "active"},
    )
    assert to_active.status_code == 200
    assert to_active.json() == {
        "customer_id": customer_id,
        "status": "active",
        "churn_date": None,
    }

    detail_active = cliente_api.get(f"/api/customers/{customer_id}").json()
    assert detail_active["customer"]["status"] == "active"
    assert detail_active["customer"]["churn_date"] is None
    assert detail_active["customer"]["risk_stale"] is True


@pytest.mark.parametrize(
    "body",
    [
        {"status": "churned"},
        {"status": "churned", "churn_date": "fecha-mala"},
        {"status": "active", "churn_date": "2026-12-10"},
    ],
)
def test_patch_status_rechaza_fecha_de_baja_incoherente_o_invalida(
    cliente_api, payload_cliente, body
):
    cliente_api.post("/api/analyze/manual", json=payload_cliente)
    found = cliente_api.get(
        "/api/customers/search",
        params={"field": "email", "q": payload_cliente["email"]},
    ).json()
    customer_id = found["customers"][0]["customer_id"]

    response = cliente_api.patch(f"/api/customers/{customer_id}/status", json=body)

    assert response.status_code == 400


def test_delete_elimina_cliente_y_devuelve_404_si_no_existe(
    cliente_api, payload_cliente
):
    cliente_api.post("/api/analyze/manual", json=payload_cliente)
    found = cliente_api.get(
        "/api/customers/search",
        params={"field": "email", "q": payload_cliente["email"]},
    ).json()
    customer_id = found["customers"][0]["customer_id"]

    deleted = cliente_api.delete(f"/api/customers/{customer_id}")
    assert deleted.status_code == 200
    assert deleted.json() == {"deleted": True, "customer_id": customer_id}

    assert cliente_api.get(f"/api/customers/{customer_id}").status_code == 404
    assert cliente_api.delete(f"/api/customers/{customer_id}").status_code == 404


def test_put_revierte_transaccion_si_falla_el_predictor(
    cliente_api, payload_cliente, base_temporal
):
    cliente_api.post("/api/analyze/manual", json=payload_cliente)
    found = cliente_api.get(
        "/api/customers/search",
        params={"field": "email", "q": payload_cliente["email"]},
    ).json()
    customer_id = found["customers"][0]["customer_id"]

    class BrokenPredictor:
        metadata = None

        def validate_features(self, features):
            return None

        def predict_many(self, features):
            raise RuntimeError("Fallo simulado del modelo")

    main.app.dependency_overrides[get_predictor] = lambda: BrokenPredictor()
    try:
        response = cliente_api.put(
            f"/api/customers/{customer_id}",
            json={
                **payload_cliente,
                "first_name": "NoDebePersistir",
                "total_day_minutes": 250.0,
                "status": "active",
            },
        )
    finally:
        main.app.dependency_overrides.clear()

    assert response.status_code == 500
    with database.connect(base_temporal) as connection:
        row = connection.execute(
            "SELECT first_name FROM customers WHERE customer_id = ?",
            (customer_id,),
        ).fetchone()
        snapshots = connection.execute(
            "SELECT COUNT(*) FROM customer_snapshots WHERE customer_id = ?",
            (customer_id,),
        ).fetchone()[0]
    assert row["first_name"] == payload_cliente["first_name"]
    assert snapshots == 1


@pytest.mark.parametrize(
    "handler",
    [
        main.update_customer,
        main.update_customer_status,
        main.delete_customer,
    ],
)
def test_rutas_de_gestion_migradas_no_contienen_sql_directo(handler):
    source = inspect.getsource(handler)
    tree = ast.parse(source)
    called_names = {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }

    assert "connect" not in called_names
    for keyword in ("SELECT ", "UPDATE ", "DELETE ", "INSERT "):
        assert keyword not in source.upper()
