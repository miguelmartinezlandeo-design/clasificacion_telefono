"""Pruebas del recálculo con repositorios falsos y UnitOfWork temporal."""

from datetime import date, datetime, timezone

import pytest

from app.application.dto import PredictorMetadataDTO
from app.application.exceptions import (
    CustomerNotFoundError,
    InactiveCustomerError,
    PredictionFailedError,
    ServiceSnapshotNotFoundError,
)
from app.application.use_cases.customer_analysis.recalculate_risk import RecalculateRisk
from app.domain.entities.analysis_run import AnalysisRun
from app.domain.entities.customer import Customer
from app.domain.entities.prediction import Prediction
from app.domain.entities.service_snapshot import ServiceSnapshot
from app.domain.value_objects.customer_status import CustomerStatus
from app.domain.value_objects.risk_level import RiskLevel
from app.domain.value_objects.risk_probability import RiskProbability


AHORA = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)


def _customer(status=CustomerStatus.ACTIVE, risk_stale=True):
    """Devuelve un cliente válido, stale por defecto para comprobar su actualización."""
    return Customer(
        customer_id=17,
        first_name="Ada",
        last_name="Lovelace",
        phone="+1-415-555-9801",
        email="ada@example.com",
        status=status,
        churn_date=date(2026, 12, 1) if status is CustomerStatus.CHURNED else None,
        risk_stale=risk_stale,
    )


def _snapshot(snapshot_id=27):
    """Crea una captura persistida con las catorce variables del modelo."""
    return ServiceSnapshot(
        customer_id=17,
        captured_at=AHORA,
        account_length=120,
        number_vmail_messages=12,
        total_day_minutes=180.5,
        total_day_calls=90,
        total_eve_minutes=200.0,
        total_eve_calls=100,
        total_night_minutes=210.0,
        total_night_calls=80,
        total_intl_minutes=10.5,
        total_intl_calls=4,
        customer_service_calls=2,
        state="KS",
        international_plan="no",
        voice_mail_plan="yes",
        snapshot_id=snapshot_id,
    )


class FakeCustomers:
    """Fake de clientes que permite observar las escrituras y simular fallos."""

    def __init__(self, customer=None, snapshot=None):
        self.customer = customer
        self.snapshot = snapshot
        self.lookups = []
        self.snapshot_lookups = []
        self.saved = []
        self.fail_on_save = False

    def get_by_id(self, customer_id):
        self.lookups.append(customer_id)
        return self.customer

    def get_latest_snapshot(self, customer_id):
        self.snapshot_lookups.append(customer_id)
        return self.snapshot

    def save(self, customer):
        if self.fail_on_save:
            raise RuntimeError("fallo simulado al guardar cliente")
        self.saved.append(customer)
        self.customer = customer
        return customer


class FakeAnalyses:
    """Fake que asigna IDs y conserva las predicciones previas."""

    def __init__(self):
        self.runs = [
            AnalysisRun(
                created_at=AHORA,
                source="Análisis anterior",
                model_artifact="modelo-anterior.joblib",
                sklearn_version="anterior",
                analysis_id=40,
            )
        ]
        self.predictions = [
            Prediction(
                customer_id=17,
                snapshot_id=27,
                analysis_id=40,
                probability=RiskProbability(0.25),
                level=RiskLevel.LOW,
                prediction_id=50,
            )
        ]
        self.create_calls = []
        self.save_calls = []
        self.fail_on_predictions = False

    def create_run(self, run):
        self.create_calls.append(run)
        saved = AnalysisRun(
            created_at=run.created_at,
            source=run.source,
            model_artifact=run.model_artifact,
            sklearn_version=run.sklearn_version,
            analysis_id=41,
        )
        self.runs.append(saved)
        return saved

    def save_predictions(self, predictions):
        if self.fail_on_predictions:
            raise RuntimeError("fallo simulado al guardar predicción")
        saved = tuple(
            Prediction(
                customer_id=item.customer_id,
                snapshot_id=item.snapshot_id,
                analysis_id=item.analysis_id,
                probability=item.probability,
                level=item.level,
                prediction_id=51 + index,
            )
            for index, item in enumerate(predictions)
        )
        self.save_calls.extend(saved)
        self.predictions.extend(saved)
        return saved


class FakeUnitOfWork:
    """Fake de transacción que revierte sus listas al salir con un error."""

    def __init__(self, customers=None, analyses=None):
        self.customers = customers or FakeCustomers(_customer(), _snapshot())
        self.analyses = analyses or FakeAnalyses()
        self.commits = 0
        self.rollbacks = 0
        self.entered = 0
        self.before = None
        self.original_customer = None

    def __enter__(self):
        self.entered += 1
        self.before = (
            len(self.customers.saved),
            len(self.analyses.runs),
            len(self.analyses.predictions),
        )
        self.original_customer = self.customers.customer
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        if exc_type is not None:
            self.rollbacks += 1
            customer_count, run_count, prediction_count = self.before
            del self.customers.saved[customer_count:]
            self.customers.customer = self.original_customer
            del self.analyses.runs[run_count:]
            del self.analyses.predictions[prediction_count:]
        return False

    def commit(self):
        self.commits += 1


class FakePredictor:
    """Predictor falso que registra el payload exacto recibido."""

    def __init__(self, result=(RiskProbability(0.82),), error=None):
        self.result = tuple(result)
        self.error = error
        self.received = None

    @property
    def metadata(self):
        return PredictorMetadataDTO("random_forest_churn.joblib", "1.5.2")

    def predict_many(self, features):
        self.received = tuple(features)
        if self.error is not None:
            raise self.error
        return self.result


def _use_case(unit_of_work=None, predictor=None):
    """Construye el caso de uso con dependencias configurables."""
    return RecalculateRisk(unit_of_work or FakeUnitOfWork(), predictor or FakePredictor())


def test_recalcula_cliente_activo_y_asocia_la_nueva_prediccion():
    unit_of_work = FakeUnitOfWork()
    predictor = FakePredictor((RiskProbability(0.82),))

    result = RecalculateRisk(unit_of_work, predictor).execute(17)

    assert result.customer_id == 17
    assert result.probability == RiskProbability(0.82)
    assert result.level is RiskLevel.HIGH
    assert result.analysis_id == 41
    assert result.snapshot_id == 27
    assert predictor.received is not None
    assert len(predictor.received[0].__dataclass_fields__) == 14
    assert predictor.received[0].account_length == 120
    assert not hasattr(predictor.received[0], "email")
    assert unit_of_work.analyses.runs[-1].source == "Recalcular ficha"
    prediction = unit_of_work.analyses.predictions[-1]
    assert prediction.customer_id == result.customer_id
    assert prediction.snapshot_id == result.snapshot_id
    assert prediction.analysis_id == result.analysis_id
    assert unit_of_work.customers.customer.risk_stale is False
    assert len(unit_of_work.customers.saved) == 1
    assert unit_of_work.commits == 1
    assert unit_of_work.rollbacks == 0


def test_cliente_inexistente_devuelve_error_de_application():
    unit_of_work = FakeUnitOfWork(customers=FakeCustomers(None, None))

    with pytest.raises(CustomerNotFoundError):
        _use_case(unit_of_work).execute(17)

    assert unit_of_work.analyses.create_calls == []
    assert unit_of_work.commits == 0


def test_cliente_dado_de_baja_no_se_recalcula():
    unit_of_work = FakeUnitOfWork(
        customers=FakeCustomers(_customer(CustomerStatus.CHURNED), _snapshot())
    )

    with pytest.raises(InactiveCustomerError):
        _use_case(unit_of_work).execute(17)

    assert unit_of_work.customers.snapshot_lookups == []
    assert unit_of_work.analyses.create_calls == []
    assert unit_of_work.commits == 0


def test_cliente_sin_captura_devuelve_error_sin_escrituras():
    unit_of_work = FakeUnitOfWork(customers=FakeCustomers(_customer(), None))

    with pytest.raises(ServiceSnapshotNotFoundError):
        _use_case(unit_of_work).execute(17)

    assert unit_of_work.analyses.create_calls == []
    assert unit_of_work.customers.saved == []
    assert unit_of_work.commits == 0


def test_error_del_predictor_no_crea_ejecucion_ni_prediccion():
    unit_of_work = FakeUnitOfWork()
    predictor = FakePredictor(error=RuntimeError("modelo no disponible"))

    with pytest.raises(PredictionFailedError) as error:
        _use_case(unit_of_work, predictor).execute(17)

    assert isinstance(error.value.__cause__, RuntimeError)
    assert unit_of_work.analyses.create_calls == []
    assert len(unit_of_work.analyses.predictions) == 1  # Historial previo intacto.
    assert unit_of_work.customers.saved == []
    assert unit_of_work.commits == 0


def test_nueva_prediccion_conserva_el_historial_previo():
    unit_of_work = FakeUnitOfWork()
    prior_prediction = unit_of_work.analyses.predictions[0]
    prior_run = unit_of_work.analyses.runs[0]

    _use_case(unit_of_work).execute(17)

    assert unit_of_work.analyses.predictions[0] is prior_prediction
    assert unit_of_work.analyses.runs[0] is prior_run
    assert len(unit_of_work.analyses.runs) == 2
    assert len(unit_of_work.analyses.predictions) == 2
    assert unit_of_work.analyses.predictions[1].snapshot_id == 27


def test_si_falla_una_escritura_se_revierte_todo():
    unit_of_work = FakeUnitOfWork()
    unit_of_work.analyses.fail_on_predictions = True

    with pytest.raises(RuntimeError, match="fallo simulado"):
        _use_case(unit_of_work).execute(17)

    assert unit_of_work.commits == 0
    assert unit_of_work.rollbacks == 1
    assert unit_of_work.customers.saved == []
    assert unit_of_work.customers.customer.risk_stale is True
    assert len(unit_of_work.analyses.runs) == 1
    assert len(unit_of_work.analyses.predictions) == 1
