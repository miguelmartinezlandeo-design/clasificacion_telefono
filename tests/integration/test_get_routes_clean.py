"""Pruebas específicas de las cuatro rutas GET migradas a Clean Architecture."""

from __future__ import annotations

import ast
import inspect

import pytest
from fastapi.testclient import TestClient

from app import database, main


def test_demo_devuelve_503_cuando_la_base_esta_vacia(tmp_path, monkeypatch):
    empty_db = tmp_path / "vacia.db"
    with database.connect(empty_db) as connection:
        connection.executescript(database.SCHEMA)

    monkeypatch.setattr(main, "DB_PATH", empty_db)
    monkeypatch.setattr(main, "initialize_database", lambda: None)

    with TestClient(main.app) as client:
        response = client.get("/api/demo")

    assert response.status_code == 503
    assert "no contiene fichas" in response.json()["detail"].lower()


def test_detalle_cliente_inexistente_devuelve_404(cliente_api):
    response = cliente_api.get("/api/customers/999999")

    assert response.status_code == 404


def test_busqueda_sin_resultados_devuelve_metricas_en_cero(cliente_api):
    response = cliente_api.get(
        "/api/customers/search",
        params={"field": "email", "q": "no-existe-nadie-aqui@example.com"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body == {
        "query": "no-existe-nadie-aqui@example.com",
        "field": "email",
        "total_count": 0,
        "active_count": 0,
        "churned_count": 0,
        "scored_active_count": 0,
        "active_without_score_count": 0,
        "average_score": 0,
        "risk_distribution": {
            "alto": {"count": 0, "percentage": 0},
            "medio": {"count": 0, "percentage": 0},
            "bajo": {"count": 0, "percentage": 0},
        },
        "customers": [],
    }


@pytest.mark.parametrize("risk_level", ["alto", "medio", "bajo"])
def test_listado_por_nivel_filtra_correctamente_y_admite_analysis_id(
    cliente_api, risk_level: str
):
    current = cliente_api.get("/api/customers", params={"risk_level": risk_level})
    by_run = cliente_api.get(
        "/api/customers",
        params={"risk_level": risk_level, "analysis_id": 1, "search": "Demo"},
    )

    assert current.status_code == 200
    current_body = current.json()
    assert current_body["risk_level"] == risk_level
    assert current_body["saved_count"] == len(current_body["customers"])
    assert all(item["risk_level"] == risk_level for item in current_body["customers"])

    assert by_run.status_code == 200
    by_run_body = by_run.json()
    assert by_run_body["analysis_id"] == 1
    assert by_run_body["risk_level"] == risk_level
    assert all(item["risk_level"] == risk_level for item in by_run_body["customers"])


def test_formatos_json_de_las_cuatro_rutas_get_conservan_contrato(cliente_api):
    demo = cliente_api.get("/api/demo").json()
    assert {
        "source",
        "total_clients",
        "risk_distribution",
        "high_risk_count",
        "high_risk_percentage",
        "average_score",
        "risk_levels",
        "time_horizon",
        "model_warning",
        "analysis_id",
        "active_count",
        "churned_count",
        "active_without_score_count",
        "scored_active_count",
        "persistence",
    }.issubset(demo.keys())

    detail = cliente_api.get("/api/customers/1").json()
    assert set(detail.keys()) == {"customer", "snapshots", "history"}
    assert {
        "customer_id",
        "company_customer_number",
        "first_name",
        "last_name",
        "phone",
        "email",
        "status",
        "churn_date",
        "risk_stale",
    }.issubset(detail["customer"].keys())
    assert {
        "snapshot_id",
        "captured_at",
        "analysis_id",
        "analysis_date",
        "risk_score",
        "risk_level",
        "model_artifact",
        "horizon",
    }.issubset(detail["history"][0].keys())


@pytest.mark.parametrize(
    "handler",
    [
        main.demo,
        main.list_customers,
        main.search_customers,
        main.customer_detail,
    ],
)
def test_rutas_get_migradas_no_contienen_sql_directo(handler):
    source = inspect.getsource(handler)
    tree = ast.parse(source)
    called_names = {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    called_attrs = {
        node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }

    assert "connect" not in called_names
    assert "execute" in called_attrs
    assert "SELECT " not in source.upper()
