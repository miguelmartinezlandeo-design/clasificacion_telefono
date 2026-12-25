"""Pruebas unitarias de las reglas que hoy viven en app.main."""

from __future__ import annotations

import pandas as pd
import numpy as np
import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app import main

class ModeloProbabilidadFija:
    classes_ = np.array([0, 1])

    def __init__(self, probability):
        self.probability = probability
        self.columnas_recibidas = None

    def predict_proba(self, frame):
        self.columnas_recibidas = list(frame.columns)
        churn = np.full(len(frame), self.probability)
        return np.column_stack((1 - churn, churn))


def test_clasificacion_riesgo_respeta_los_limites_definitivos():
    assert main._risk_level(0.2999) == "low"
    assert main._risk_level(0.30) == "medium"
    assert main._risk_level(0.70) == "medium"
    assert main._risk_level(0.7001) == "high"


def test_resumen_declara_horizonte_general():
    summary = main._summary([0.30, 0.70, 0.71], ["medium", "medium", "high"], "prueba")

    assert summary["time_horizon"] == "Riesgo general; el modelo no predice cuándo ocurrirá la baja."
    assert summary["risk_levels"] == {"low_below": 30, "high_above": 70}
    assert summary["risk_distribution"]["medio"]["count"] == 2
    assert summary["risk_distribution"]["alto"]["count"] == 1


def test_preparacion_manual_mantiene_exactamente_las_14_variables(payload_cliente):
    client = main.ManualClient.model_validate(payload_cliente)

    frame = main._features_from_manual(client)

    assert frame.columns.tolist() == main.FEATURES
    assert len(frame.columns) == 14
    assert frame.iloc[0]["account length"] == 120
    assert frame.iloc[0]["state"] == "KS"
    assert frame.iloc[0]["international plan"] == "no"
    assert frame.iloc[0]["voice mail plan"] == "yes"
    assert not {"first_name", "last_name", "phone", "email"}.intersection(frame.columns)


def test_inferencia_envia_al_modelo_solo_el_contrato_de_14_variables(monkeypatch):
    model = ModeloProbabilidadFija(0.70)
    monkeypatch.setattr(main, "model", model)
    frame = pd.DataFrame([{**{name: 1 for name in main.FEATURES}, "email": "privado@example.com", "phone": "5550000000"}])

    scores, levels = main._score_frame(frame)

    assert model.columnas_recibidas == main.FEATURES
    assert len(model.columnas_recibidas) == 14
    assert scores == [pytest.approx(0.70)]
    assert levels == ["medium"]


def test_encabezados_espanoles_se_convierten_al_contrato_del_modelo():
    aliases = {
        "account length": "antiguedad de la cuenta",
        "number vmail messages": "mensajes de buzon de voz",
        "total day minutes": "minutos dia",
        "total day calls": "llamadas dia",
        "total eve minutes": "minutos tarde",
        "total eve calls": "llamadas tarde",
        "total night minutes": "minutos noche",
        "total night calls": "llamadas noche",
        "total intl minutes": "minutos internacionales",
        "total intl calls": "llamadas internacionales",
        "customer service calls": "llamadas a atencion al cliente",
        "state": "codigo estado",
        "international plan": "plan internacional",
        "voice mail plan": "plan buzon de voz",
    }
    values = {name: 1 for name in main.NUMERIC_FEATURES}
    values.update({"state": "ks", "international plan": "sí", "voice mail plan": "no"})
    frame = pd.DataFrame([{aliases[name]: value for name, value in values.items()}])

    _, model_frame = main._prepare_frame(frame)

    assert model_frame.columns.tolist() == main.FEATURES
    assert model_frame.loc[0, "international plan"] == "yes"
    assert model_frame.loc[0, "voice mail plan"] == "no"


def test_preparacion_rechaza_variables_del_modelo_ausentes():
    frame = pd.DataFrame([{name: 1 for name in main.FEATURES[:-1]}])

    with pytest.raises(HTTPException) as error:
        main._prepare_frame(frame)

    assert error.value.status_code == 400
    assert "voice mail plan" in error.value.detail


@pytest.mark.parametrize("field,value", [("total_day_minutes", -1), ("customer_service_calls", -1)])
def test_esquema_manual_rechaza_variables_negativas(payload_cliente, field, value):
    payload_cliente[field] = value

    with pytest.raises(ValidationError):
        main.ManualClient.model_validate(payload_cliente)


def test_validacion_manual_rechaza_telefono_sin_digitos_suficientes(payload_cliente):
    payload_cliente["phone"] = "abcdef"
    client = main.ManualClient.model_validate(payload_cliente)

    with pytest.raises(HTTPException) as error:
        main._manual_profile(client, 0)

    assert error.value.status_code == 400
    assert "seis dígitos" in error.value.detail


def test_validacion_manual_rechaza_correo_invalido(payload_cliente):
    payload_cliente["email"] = "correo-invalido"
    client = main.ManualClient.model_validate(payload_cliente)

    with pytest.raises(HTTPException) as error:
        main._manual_profile(client, 0)

    assert error.value.status_code == 400
    assert "correo" in error.value.detail.lower()


def test_archivo_rechaza_numeros_de_cliente_duplicados():
    profiles = [
        {"company_customer_number": "EXT-1", "row_index": 0},
        {"company_customer_number": "EXT-1", "row_index": 2},
    ]

    with pytest.raises(HTTPException) as error:
        main._check_duplicate_ids(profiles)

    assert error.value.status_code == 400
    assert "duplicado" in error.value.detail
