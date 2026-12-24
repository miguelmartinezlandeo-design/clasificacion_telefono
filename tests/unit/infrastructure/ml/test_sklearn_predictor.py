"""Pruebas del adaptador de predicción con un modelo falso y el artefacto real."""

from pathlib import Path

import numpy as np
import pytest
import sklearn

from app.application.dto import ServiceFeaturesDTO
from app.application.ports.predictor import PredictorInputError
from app.domain.entities.service_snapshot import MODEL_FEATURES
from app.domain.exceptions import DomainError
from app.domain.value_objects.risk_probability import RiskProbability
from app.infrastructure.ml import sklearn_predictor
from app.infrastructure.ml.sklearn_predictor import SklearnPredictor


def features(*, account_length: int = 120, state: str = "CA") -> ServiceFeaturesDTO:
    return ServiceFeaturesDTO(
        account_length=account_length,
        number_vmail_messages=5,
        total_day_minutes=180.0,
        total_day_calls=100,
        total_eve_minutes=200.0,
        total_eve_calls=90,
        total_night_minutes=150.0,
        total_night_calls=80,
        total_intl_minutes=12.0,
        total_intl_calls=4,
        customer_service_calls=1,
        state=state,
        international_plan="no",
        voice_mail_plan="yes",
    )


class FakeModel:
    """Modelo pequeño que registra la tabla recibida por predict_proba."""

    def __init__(self, probabilities, classes=(0, 1), error: Exception | None = None):
        self.classes_ = classes
        # Simula el ColumnTransformer con un OneHotEncoder ajustado para tres columnas.
        class FakeEncoder:
            categories_ = [
                np.asarray(["CA", "KS"]),
                np.asarray(["no", "yes"]),
                np.asarray(["no", "yes"]),
            ]

        class FakePreprocessor:
            transformers_ = [
                ("categorical", FakeEncoder(), ["state", "international plan", "voice mail plan"])
            ]

        self.named_steps = {"preprocesador": FakePreprocessor()}
        self.probabilities = probabilities
        self.error = error
        self.received_frame = None
        self.calls = 0

    def predict_proba(self, frame):
        self.calls += 1
        self.received_frame = frame.copy()
        if self.error is not None:
            raise self.error
        return np.asarray(self.probabilities)


def predictor_with_fake(monkeypatch, model: FakeModel, model_path="fake_model.joblib"):
    loaded_paths = []

    def fake_load(path):
        loaded_paths.append(Path(path))
        return model

    monkeypatch.setattr(sklearn_predictor.joblib, "load", fake_load)
    predictor = SklearnPredictor(model_path)
    return predictor, loaded_paths


def test_constructor_carga_modelo_y_devuelve_metadatos(monkeypatch) -> None:
    model = FakeModel([[0.2, 0.8]])
    predictor, loaded_paths = predictor_with_fake(monkeypatch, model, "model-demo.joblib")

    assert loaded_paths == [Path("model-demo.joblib")]
    assert predictor.metadata.model_artifact == "model-demo.joblib"
    assert predictor.metadata.sklearn_version == sklearn.__version__


def test_validate_features_acepta_categoria_aprendida_y_rechaza_otra(monkeypatch) -> None:
    model = FakeModel([[0.2, 0.8]])
    predictor, _ = predictor_with_fake(monkeypatch, model)

    predictor.validate_features(features(state="KS"))
    with pytest.raises(PredictorInputError) as error:
        predictor.validate_features(features(state="ZZ"))

    assert error.value.field == "state"
    assert model.calls == 0


def test_predict_many_respeta_las_14_columnas_y_el_orden_de_las_filas(
    monkeypatch,
) -> None:
    model = FakeModel([[0.9, 0.1], [0.2, 0.8]])
    predictor, _ = predictor_with_fake(monkeypatch, model)

    result = predictor.predict_many((features(account_length=111), features(account_length=222)))

    assert tuple(result) == (RiskProbability(0.1), RiskProbability(0.8))
    assert list(model.received_frame.columns) == list(MODEL_FEATURES)
    assert model.received_frame.shape == (2, 14)
    assert model.received_frame["account length"].tolist() == [111, 222]
    assert model.received_frame["state"].tolist() == ["CA", "CA"]


def test_selecciona_columna_de_clase_positiva_aunque_no_sea_la_ultima(
    monkeypatch,
) -> None:
    model = FakeModel([[0.73, 0.27]], classes=(1, 0))
    predictor, _ = predictor_with_fake(monkeypatch, model)

    result = predictor.predict_many((features(),))

    assert result == (RiskProbability(0.73),)


def test_entrada_vacia_no_invoca_predict_proba(monkeypatch) -> None:
    model = FakeModel([])
    predictor, _ = predictor_with_fake(monkeypatch, model)

    assert predictor.predict_many(()) == ()
    assert model.calls == 0


def test_probabilidad_invalida_es_rechazada_por_domain(monkeypatch) -> None:
    model = FakeModel([[0.1, 1.2]])
    predictor, _ = predictor_with_fake(monkeypatch, model)

    with pytest.raises(DomainError, match="entre 0 y 1"):
        predictor.predict_many((features(),))


def test_error_de_carga_se_explica_y_conserva_causa(monkeypatch) -> None:
    def failed_load(path):
        raise OSError("archivo ilegible")

    monkeypatch.setattr(sklearn_predictor.joblib, "load", failed_load)

    with pytest.raises(RuntimeError, match="No se pudo cargar") as error:
        SklearnPredictor("broken.joblib")

    assert isinstance(error.value.__cause__, OSError)


def test_error_del_modelo_se_traduce_a_error_del_adaptador(monkeypatch) -> None:
    model = FakeModel([], error=ValueError("entrada incompatible"))
    predictor, _ = predictor_with_fake(monkeypatch, model)

    with pytest.raises(RuntimeError, match="Falló predict_proba") as error:
        predictor.predict_many((features(),))

    assert isinstance(error.value.__cause__, ValueError)


def test_falla_si_el_modelo_no_contiene_clase_positiva(monkeypatch) -> None:
    model = FakeModel([[0.3, 0.7]], classes=(0, 2))
    predictor, _ = predictor_with_fake(monkeypatch, model)

    with pytest.raises(RuntimeError, match="clase positiva 1"):
        predictor.predict_many((features(),))

    assert model.calls == 0


def test_artefacto_real_se_carga_y_predice_una_fila() -> None:
    model_path = Path(__file__).resolve().parents[4] / "random_forest_churn.joblib"
    predictor = SklearnPredictor()

    result = predictor.predict_many((features(),))

    assert model_path.is_file()
    assert predictor.metadata.model_artifact == "random_forest_churn.joblib"
    assert len(result) == 1
    assert isinstance(result[0], RiskProbability)
    predictor.validate_features(features(state="KS"))
    with pytest.raises(PredictorInputError):
        predictor.validate_features(features(state="ZZ"))
