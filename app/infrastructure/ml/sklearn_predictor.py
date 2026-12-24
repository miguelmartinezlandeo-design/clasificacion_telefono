"""Adaptador del pipeline Random Forest serializado con Joblib."""

from pathlib import Path
from collections.abc import Sequence

import joblib
import pandas as pd
import sklearn

from app.application.dto import PredictorMetadataDTO, ServiceFeaturesDTO
from app.application.ports.predictor import PredictorInputError
from app.domain.entities.service_snapshot import MODEL_FEATURES
from app.domain.value_objects.risk_probability import RiskProbability


_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_MODEL_PATH = _PROJECT_ROOT / "random_forest_churn.joblib"

# Estos nombres corresponden a los atributos del DTO y siguen el orden del pipeline.
_FEATURE_ATTRIBUTES = (
    "account_length",
    "number_vmail_messages",
    "total_day_minutes",
    "total_day_calls",
    "total_eve_minutes",
    "total_eve_calls",
    "total_night_minutes",
    "total_night_calls",
    "total_intl_minutes",
    "total_intl_calls",
    "customer_service_calls",
    "state",
    "international_plan",
    "voice_mail_plan",
)


class SklearnPredictor:
    """Implementa Predictor y adapta DTO de servicio al pipeline existente."""

    def __init__(self, model_path: str | Path | None = None) -> None:
        self._model_path = Path(model_path) if model_path is not None else _DEFAULT_MODEL_PATH
        try:
            # Joblib restaura el pipeline entrenado; aquí no se entrena un modelo nuevo.
            self._model = joblib.load(self._model_path)
        except Exception as error:
            raise RuntimeError(
                f"No se pudo cargar el modelo Random Forest: {self._model_path}"
            ) from error

        # Se leen las categorías del encoder ya entrenado, sin mantener otra lista.
        self._state_categories = self._load_categories_for("state")

        self._metadata = PredictorMetadataDTO(
            model_artifact=self._model_path.name,
            sklearn_version=sklearn.__version__,
        )

    @property
    def metadata(self) -> PredictorMetadataDTO:
        """Devuelve el artefacto y la versión de Scikit-learn utilizados."""
        return self._metadata

    def validate_features(self, features: ServiceFeaturesDTO) -> None:
        """Rechaza categorías que el pipeline cargado no aprendió para state."""
        if features.state not in self._state_categories:
            raise PredictorInputError(
                f"El estado geográfico {features.state!r} no existe en las categorías del modelo.",
                field="state",
            )

    def predict_many(
        self, features: Sequence[ServiceFeaturesDTO]
    ) -> Sequence[RiskProbability]:
        """Predice abandono y devuelve una probabilidad por fila, en el mismo orden."""
        batch = tuple(features)
        if not batch:
            return ()

        frame = self._features_frame(batch)
        classes = tuple(self._model.classes_)
        try:
            # predict_proba devuelve una columna por clase en el orden de classes_.
            positive_index = classes.index(1)
        except ValueError as error:
            raise RuntimeError("El modelo no contiene la clase positiva 1.") from error

        try:
            probabilities = self._model.predict_proba(frame)
        except Exception as error:
            raise RuntimeError("Falló predict_proba al calcular el riesgo.") from error

        if probabilities.ndim != 2 or probabilities.shape != (len(batch), len(classes)):
            raise RuntimeError("El modelo devolvió una matriz de probabilidades inesperada.")

        # La clase 1 representa abandono; cada valor se valida como probabilidad de Domain.
        return tuple(
            RiskProbability(float(row[positive_index])) for row in probabilities
        )

    def _load_categories_for(self, column_name: str) -> frozenset[object]:
        """Busca la columna en los transformadores ajustados y lee su categories_."""
        matches: list[frozenset[object]] = []
        for step in getattr(self._model, "named_steps", {}).values():
            for transformer, columns in self._column_transformers(step):
                if isinstance(columns, str):
                    selected_columns = (columns,)
                elif isinstance(columns, (list, tuple)):
                    selected_columns = tuple(columns)
                else:
                    continue

                if column_name not in selected_columns:
                    continue
                for encoder in self._encoders(transformer):
                    categories = getattr(encoder, "categories_", None)
                    if categories is None or len(categories) != len(selected_columns):
                        continue
                    index = selected_columns.index(column_name)
                    matches.append(frozenset(categories[index].tolist()))

        if len(matches) != 1:
            raise RuntimeError(
                f"No se pudo identificar de forma única el encoder de {column_name!r}."
            )
        return matches[0]

    @staticmethod
    def _column_transformers(transformer):
        """Entrega las ramas ajustadas de un ColumnTransformer."""
        for _, child, columns in getattr(transformer, "transformers_", ()):
            if not (isinstance(child, str) and child in {"drop", "passthrough"}):
                yield child, columns

    @classmethod
    def _encoders(cls, transformer):
        """Busca encoders dentro de Pipelines o ColumnTransformers anidados."""
        if hasattr(transformer, "categories_"):
            yield transformer
            return
        for child in getattr(transformer, "named_steps", {}).values():
            yield from cls._encoders(child)
        for child, _ in cls._column_transformers(transformer):
            yield from cls._encoders(child)

    @staticmethod
    def _features_frame(features: Sequence[ServiceFeaturesDTO]) -> pd.DataFrame:
        """Crea una tabla con las 14 columnas del modelo y en su orden original."""
        rows = [
            {
                model_name: getattr(item, attribute_name)
                for model_name, attribute_name in zip(
                    MODEL_FEATURES, _FEATURE_ATTRIBUTES, strict=True
                )
            }
            for item in features
        ]
        # El DataFrame no recibe CustomerProfileDTO ni otros datos personales.
        return pd.DataFrame(rows, columns=MODEL_FEATURES)
