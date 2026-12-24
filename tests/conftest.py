"""Fixtures de referencia con una base de datos temporal aislada."""

from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.application.dto import PredictorMetadataDTO
from app.domain.entities.service_snapshot import MODEL_FEATURES
from app.domain.value_objects.risk_probability import RiskProbability
from app.presentation.dependencies import get_predictor


class _PredictorParaPrueba:
    """Adapta ModeloProbabilidadFija al contrato Predictor sin tocar Infrastructure."""

    def __init__(self, model: ModeloProbabilidadFija) -> None:
        self._model = model
        self.metadata = PredictorMetadataDTO("modelo_prueba.joblib", "1.9.0")

    def validate_features(self, features) -> None:
        return None

    def predict_many(self, features):
        if not features:
            return ()
        rows = [
            {
                "account length": item.account_length,
                "number vmail messages": item.number_vmail_messages,
                "total day minutes": item.total_day_minutes,
                "total day calls": item.total_day_calls,
                "total eve minutes": item.total_eve_minutes,
                "total eve calls": item.total_eve_calls,
                "total night minutes": item.total_night_minutes,
                "total night calls": item.total_night_calls,
                "total intl minutes": item.total_intl_minutes,
                "total intl calls": item.total_intl_calls,
                "customer service calls": item.customer_service_calls,
                "state": item.state,
                "international plan": item.international_plan,
                "voice mail plan": item.voice_mail_plan,
            }
            for item in features
        ]
        frame = pd.DataFrame(rows, columns=list(MODEL_FEATURES))
        positive_index = list(self._model.classes_).index(1)
        probs = self._model.predict_proba(frame)[:, positive_index]
        return tuple(RiskProbability(float(value)) for value in probs)

class ModeloProbabilidadFija:
    """Doble del modelo que permite verificar el contrato de entrada."""

    classes_ = np.array([0, 1])

    def __init__(self, probability: float = 0.65) -> None:
        self.probability = probability
        self.columnas_recibidas: list[str] | None = None

    def predict_proba(self, frame):
        self.columnas_recibidas = list(frame.columns)
        churn = np.full(len(frame), self.probability)
        return np.column_stack((1 - churn, churn))


@pytest.fixture(scope="session")
def base_demo_temporal(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Crea una base temporal sembrada; nunca usa la base de datos local real."""
    # La app y el modelo solo se importan cuando una prueba de integración lo pide.
    from app import database, main

    path = tmp_path_factory.mktemp("clientealerta-seed") / "demo.db"
    database.initialize_database(
        db_path=path,
        model_path=main.MODEL_PATH,
        sample_path=main.DEMO_PATH,
    )
    return path


@pytest.fixture
def base_temporal(base_demo_temporal: Path, tmp_path: Path) -> Path:
    """Entrega una copia independiente para cada prueba que persiste datos."""
    from app import main

    path = tmp_path / "clientealerta_test.db"
    shutil.copyfile(base_demo_temporal, path)
    assert path.resolve() != main.DB_PATH.resolve()
    return path


@pytest.fixture
def modelo_fijo(monkeypatch: pytest.MonkeyPatch) -> ModeloProbabilidadFija:
    from app import main

    model = ModeloProbabilidadFija()
    monkeypatch.setattr(main, "model", model)
    monkeypatch.setattr(main, "model_error", None)
    return model


@pytest.fixture
def cliente_api(base_temporal: Path, monkeypatch: pytest.MonkeyPatch, modelo_fijo):
    """Conecta FastAPI exclusivamente a una copia temporal de SQLite."""
    from app import database, main

    def conectar_temporal(path=None):
        return database.connect(Path(path) if path is not None else base_temporal)

    monkeypatch.setattr(main, "DB_PATH", base_temporal)
    monkeypatch.setattr(main, "connect", conectar_temporal)
    # La base temporal ya está inicializada; el lifespan no debe tocar la DB real.
    monkeypatch.setattr(main, "initialize_database", lambda: None)
    main.app.dependency_overrides[get_predictor] = lambda: _PredictorParaPrueba(modelo_fijo)

    try:
        with TestClient(main.app) as client:
            yield client
    finally:
        main.app.dependency_overrides.pop(get_predictor, None)


@pytest.fixture
def payload_cliente() -> dict:
    return {
        "first_name": "Ada",
        "last_name": "Lovelace",
        "phone": "+1-415-555-9801",
        "email": "ada.lovelace.test@example.com",
        "company_customer_number": "TEST-REF-001",
        "account_length": 120,
        "number_vmail_messages": 12,
        "total_day_minutes": 180.5,
        "total_day_calls": 90,
        "total_eve_minutes": 200.0,
        "total_eve_calls": 100,
        "total_night_minutes": 210.0,
        "total_night_calls": 80,
        "total_intl_minutes": 10.5,
        "total_intl_calls": 4,
        "customer_service_calls": 2,
        "state": "KS",
        "international_plan": "no",
        "voice_mail_plan": "yes",
    }
