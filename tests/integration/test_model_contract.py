"""Comprueba el contrato del artefacto Random Forest existente."""

from __future__ import annotations

import pandas as pd

from app import main


def test_modelo_real_acepta_14_variables_y_devuelve_probabilidad_valida():
    model = main._load_model()
    sample = pd.read_csv(main.DEMO_PATH)
    model_frame = sample.loc[[0], main.FEATURES]

    probabilities, levels = main._score_frame(model_frame)

    assert model_frame.columns.tolist() == main.FEATURES
    assert len(model_frame.columns) == 14
    assert len(probabilities) == 1
    assert 0 <= probabilities[0] <= 1
    assert levels[0] in {"low", "medium", "high"}
    assert model is not None
