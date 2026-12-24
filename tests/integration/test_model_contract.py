"""Comprueba el contrato del artefacto Random Forest existente mediante SklearnPredictor."""

from __future__ import annotations

import pandas as pd

from app import main
from app.application.dto import ServiceFeaturesDTO
from app.domain.entities.service_snapshot import MODEL_FEATURES
from app.domain.value_objects.risk_level import RiskLevel
from app.infrastructure.ml.sklearn_predictor import SklearnPredictor


def test_modelo_real_acepta_14_variables_y_devuelve_probabilidad_valida():
    predictor = SklearnPredictor(main.MODEL_PATH)
    sample = pd.read_csv(main.DEMO_PATH)
    row = sample.loc[0, list(MODEL_FEATURES)]

    service = ServiceFeaturesDTO(
        account_length=int(row["account length"]),
        number_vmail_messages=int(row["number vmail messages"]),
        total_day_minutes=float(row["total day minutes"]),
        total_day_calls=int(row["total day calls"]),
        total_eve_minutes=float(row["total eve minutes"]),
        total_eve_calls=int(row["total eve calls"]),
        total_night_minutes=float(row["total night minutes"]),
        total_night_calls=int(row["total night calls"]),
        total_intl_minutes=float(row["total intl minutes"]),
        total_intl_calls=int(row["total intl calls"]),
        customer_service_calls=int(row["customer service calls"]),
        state=str(row["state"]),
        international_plan=str(row["international plan"]),
        voice_mail_plan=str(row["voice mail plan"]),
    )

    probabilities = predictor.predict_many((service,))
    level = RiskLevel.from_probability(probabilities[0])

    assert list(MODEL_FEATURES) == main.FEATURES
    assert len(MODEL_FEATURES) == 14
    assert len(probabilities) == 1
    assert 0 <= probabilities[0].value <= 1
    assert level.value in {"low", "medium", "high"}
    assert predictor.metadata.model_artifact == main.MODEL_PATH.name
