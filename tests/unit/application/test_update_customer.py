"""Pruebas del caso de uso de actualización con dependencias falsas."""

from dataclasses import replace
from datetime import date, datetime, timezone

import pytest

from app.application.dto import CustomerProfileDTO, PredictorMetadataDTO, ServiceFeaturesDTO
from app.application.exceptions import (
    CustomerNotFoundError,
    InvalidAnalysisInputError,
    PredictionFailedError,
)
from app.application.use_cases.customer_management.update_customer import UpdateCustomer
from app.domain.entities.analysis_run import AnalysisRun
from app.domain.entities.customer import Customer
from app.domain.entities.prediction import Prediction
from app.domain.entities.service_snapshot import ServiceSnapshot
from app.domain.exceptions import DomainError
from app.domain.value_objects.customer_status import CustomerStatus
from app.domain.value_objects.risk_level import RiskLevel
from app.domain.value_objects.risk_probability import RiskProbability


AHORA = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)


def _customer(customer_id=7, status=CustomerStatus.ACTIVE, stale=True):
    """Construye una ficha válida para los dobles de prueba."""
    return Customer(
        customer_id=customer_id,
        first_name="Ada",
        last_name="Lovelace",
        phone="+1-415-555-9801",
        email="ada@example.com",
        status=status,
        churn_date=date(2026, 11, 1) if status is CustomerStatus.CHURNED else None,
        company_customer_number="EXT-7",
        risk_stale=stale,
    )


def _service(account_length=120):
    """Devuelve las catorce variables del servicio."""
    return ServiceFeaturesDTO(
        account_length=account_length,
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
    )


def _snapshot(service=None, snapshot_id=18):
    """Crea una captura histórica coherente con el servicio indicado."""
    values = service or _service()
    return ServiceSnapshot(
        customer_id=7,
        captured_at=AHORA,
        account_length=values.account_length,
        number_vmail_messages=values.number_vmail_messages,
        total_day_minutes=values.total_day_minutes,
        total_day_calls=values.total_day_calls,
        total_eve_minutes=values.total_eve_minutes,
        total_eve_calls=values.total_eve_calls,
        total_night_minutes=values.total_night_minutes,
        total_night_calls=values.total_night_calls,
        total_intl_minutes=values.total_intl_minutes,
        total_intl_calls=values.total_intl_calls,
        customer_service_calls=values.customer_service_calls,
        state=values.state,
        international_plan=values.international_plan,
        voice_mail_plan=values.voice_mail_plan,
        snapshot_id=snapshot_id,
    )


def _profile(**changes):
    """Construye perfil parcial: None conserva el dato actual."""
    values = {
        "first_name": " Grace ",
        "last_name": None,
        "phone": None,
        "email": None,
        "company_customer_number": None,
        "status": CustomerStatus.ACTIVE,
        "churn_date": None,
    }
    values.update(changes)
    return CustomerProfileDTO(**values)


class FakeCustomers:
    """Repositorio falso con lookup, duplicados y escrituras observables."""

    def __init__(self, customer=None, latest=None):
        self.customer = customer
        self.latest = latest
        self.other_contacts = ()
        self.other_company = None
        self.save_calls = []
        self.snapshots = []

    def get_by_id(self, customer_id):
        return self.customer if self.customer and self.customer.customer_id == customer_id else None

    def get_latest_snapshot(self, customer_id):
        return self.latest

    def find_by_company_number(self, number):
        return self.other_company

    def find_by_contact(self, phone, email):
        return self.other_contacts

    def save(self, customer):
        self.save_calls.append(customer)
        self.customer = customer
        return customer

    def add_snapshot(self, customer_id, service, captured_at):
        saved = _snapshot(service, 90 + len(self.snapshots))
        self.snapshots.append(saved)
        self.latest = saved
        return saved


class FakeAnalyses:
    """Repositorio que añade ejecuciones y predicciones sin borrar historial."""

    def __init__(self):
        self.runs = [
            AnalysisRun(
                created_at=AHORA,
                source="histórico",
                model_artifact="modelo-anterior.joblib",
                sklearn_version="anterior",
                analysis_id=30,
            )
        ]
        self.predictions = []
        self.saved_predictions = []

    def create_run(self, run):
        saved = replace(run, analysis_id=31)
        self.runs.append(saved)
        return saved

    def save_predictions(self, predictions):
        self.saved_predictions.extend(predictions)
        self.predictions.extend(predictions)
        return tuple(predictions)


class FakeUnitOfWork:
    """Fake transaccional que restaura listas y ficha ante cualquier excepción."""

    def __init__(self, customers=None, analyses=None):
        self.customers = customers or FakeCustomers(_customer(), _snapshot())
        self.analyses = analyses or FakeAnalyses()
        self.commits = 0
        self.rollbacks = 0

    def __enter__(self):
        self.before = (
            self.customers.customer,
            self.customers.latest,
            len(self.customers.save_calls),
            len(self.customers.snapshots),
            len(self.analyses.runs),
            len(self.analyses.predictions),
        )
        return self

    def __exit__(self, error_type, error, traceback):
        if error_type is not None:
            self.rollbacks += 1
            customer, latest, saves, snapshots, runs, predictions = self.before
            self.customers.customer = customer
            self.customers.latest = latest
            del self.customers.save_calls[saves:]
            del self.customers.snapshots[snapshots:]
            del self.analyses.runs[runs:]
            del self.analyses.predictions[predictions:]
            del self.analyses.saved_predictions[predictions:]
        return False

    def commit(self):
        self.commits += 1


class FakePredictor:
    """Predictor falso que registra el contrato recibido."""

    def __init__(self, error=None):
        self.error = error
        self.received = None

    @property
    def metadata(self):
        return PredictorMetadataDTO("random_forest.joblib", "prueba")

    def predict_many(self, services):
        self.received = tuple(services)
        if self.error:
            raise self.error
        return (RiskProbability(0.82),)


def test_actualizacion_de_servicio_crea_captura_y_prediccion_relacionadas():
    unit_of_work = FakeUnitOfWork()
    predictor = FakePredictor()

    result = UpdateCustomer(unit_of_work, predictor).execute(
        7, _profile(company_customer_number=None), _service(account_length=121)
    )

    assert result.customer.first_name == "Grace"
    assert result.customer.last_name == "Lovelace"
    assert result.customer.phone == "+1-415-555-9801"
    assert result.customer.company_customer_number == "EXT-7"
    assert result.service_changed is True
    assert result.probability == RiskProbability(0.82)
    assert result.level is RiskLevel.HIGH
    assert result.customer.risk_stale is False
    assert len(predictor.received[0].__dataclass_fields__) == 14
    assert unit_of_work.customers.snapshots[0].snapshot_id == 90
    assert unit_of_work.analyses.runs[-1].source == "Edición de ficha"
    prediction = unit_of_work.analyses.predictions[-1]
    assert (prediction.customer_id, prediction.snapshot_id, prediction.analysis_id) == (7, 90, 31)
    assert unit_of_work.commits == 1


def test_cambio_solo_de_identidad_conserva_servicio_y_riesgo_vigente():
    unit_of_work = FakeUnitOfWork()
    unit_of_work.customers.customer = _customer(stale=True)

    result = UpdateCustomer(unit_of_work, FakePredictor()).execute(
        7, _profile(), _service()
    )

    assert result.customer.first_name == "Grace"
    assert result.customer.last_name == "Lovelace"
    assert result.service_changed is False
    assert result.customer.risk_stale is True
    assert unit_of_work.customers.snapshots == []
    assert unit_of_work.analyses.runs == unit_of_work.analyses.runs[:1]
    assert unit_of_work.analyses.predictions == []


def test_none_conserva_campos_omitidos_y_cadena_vacia_borra_numero_externo():
    unit_of_work = FakeUnitOfWork()

    result = UpdateCustomer(unit_of_work, FakePredictor()).execute(
        7, _profile(company_customer_number="   "), _service()
    )

    assert result.customer.first_name == "Grace"
    assert result.customer.last_name == "Lovelace"
    assert result.customer.phone == "+1-415-555-9801"
    assert result.customer.email == "ada@example.com"
    assert result.customer.company_customer_number is None
    assert result.service_changed is False


def test_cadena_vacia_borra_nombre_y_none_conserva_los_campos_omitidos():
    unit_of_work = FakeUnitOfWork()

    result = UpdateCustomer(unit_of_work, FakePredictor()).execute(
        7, _profile(first_name="   "), _service()
    )

    assert result.customer.first_name == ""
    assert result.customer.last_name == "Lovelace"
    assert result.customer.phone == "+1-415-555-9801"
    assert result.customer.email == "ada@example.com"
    assert result.customer.company_customer_number == "EXT-7"


@pytest.mark.parametrize("field", ["phone", "email"])
def test_no_se_puede_borrar_telefono_ni_correo_requeridos(field):
    unit_of_work = FakeUnitOfWork()

    with pytest.raises(InvalidAnalysisInputError):
        UpdateCustomer(unit_of_work, FakePredictor()).execute(
            7, _profile(**{field: "   "}), _service()
        )

    assert unit_of_work.customers.save_calls == []
    assert unit_of_work.commits == 0


def test_servicio_numericamente_equivalente_no_crea_otra_captura():
    unit_of_work = FakeUnitOfWork()
    integer_capture = replace(_snapshot(), total_day_minutes=180)
    unit_of_work.customers.latest = integer_capture
    equivalent_service = replace(_service(), total_day_minutes=180.0)

    result = UpdateCustomer(unit_of_work, FakePredictor()).execute(
        7, _profile(), equivalent_service
    )

    assert result.service_changed is False
    assert unit_of_work.customers.snapshots == []


def test_cliente_inexistente_devuelve_error_sin_escrituras():
    unit_of_work = FakeUnitOfWork(customers=FakeCustomers())

    with pytest.raises(CustomerNotFoundError):
        UpdateCustomer(unit_of_work, FakePredictor()).execute(7, _profile(), _service())

    assert unit_of_work.customers.save_calls == []
    assert unit_of_work.commits == 0


def test_estado_y_fecha_incoherentes_se_rechazan_por_domain():
    unit_of_work = FakeUnitOfWork()

    with pytest.raises(DomainError):
        UpdateCustomer(unit_of_work, FakePredictor()).execute(
            7,
            _profile(status=CustomerStatus.CHURNED, churn_date=None),
            _service(),
        )

    assert unit_of_work.customers.save_calls == []
    assert unit_of_work.commits == 0


@pytest.mark.parametrize("field", ["phone", "email", "company_customer_number"])
def test_identidad_duplicada_en_otra_ficha_se_rechaza(field):
    unit_of_work = FakeUnitOfWork()
    other = _customer(customer_id=8)
    if field == "company_customer_number":
        unit_of_work.customers.other_company = other
    else:
        unit_of_work.customers.other_contacts = (other,)
    profile = _profile(
        phone=other.phone if field == "phone" else None,
        email=other.email if field == "email" else None,
        company_customer_number=other.company_customer_number
        if field == "company_customer_number"
        else None,
    )

    with pytest.raises(InvalidAnalysisInputError) as error:
        UpdateCustomer(unit_of_work, FakePredictor()).execute(7, profile, _service())

    assert error.value.context["field"] == field
    assert unit_of_work.customers.save_calls == []
    assert unit_of_work.commits == 0


def test_error_del_predictor_revierte_actualizacion_y_nueva_captura():
    unit_of_work = FakeUnitOfWork()
    original_customer = unit_of_work.customers.customer
    predictor = FakePredictor(error=RuntimeError("modelo no disponible"))

    with pytest.raises(PredictionFailedError):
        UpdateCustomer(unit_of_work, predictor).execute(
            7, _profile(), _service(account_length=121)
        )

    assert unit_of_work.rollbacks == 1
    assert unit_of_work.commits == 0
    assert unit_of_work.customers.customer is original_customer
    assert unit_of_work.customers.snapshots == []
    assert len(unit_of_work.analyses.runs) == 1


def test_baja_con_cambio_de_servicio_guarda_captura_sin_predecir_y_deja_stale():
    unit_of_work = FakeUnitOfWork()
    predictor = FakePredictor()

    result = UpdateCustomer(unit_of_work, predictor).execute(
        7,
        _profile(status=CustomerStatus.CHURNED, churn_date=date(2026, 12, 1)),
        _service(account_length=121),
    )

    assert result.customer.risk_stale is True
    assert result.service_changed is True
    assert len(unit_of_work.customers.snapshots) == 1
    assert predictor.received is None
    assert unit_of_work.analyses.runs == unit_of_work.analyses.runs[:1]


def test_reactivacion_sin_cambio_de_servicio_conserva_riesgo_stale():
    unit_of_work = FakeUnitOfWork(
        customers=FakeCustomers(
            _customer(status=CustomerStatus.CHURNED), _snapshot()
        )
    )

    result = UpdateCustomer(unit_of_work, FakePredictor()).execute(
        7, _profile(status=CustomerStatus.ACTIVE), _service()
    )

    assert result.service_changed is False
    assert result.customer.risk_stale is True
    assert unit_of_work.customers.snapshots == []


def test_reactivacion_con_cambio_de_servicio_recalcula_y_limpia_stale():
    unit_of_work = FakeUnitOfWork(
        customers=FakeCustomers(
            _customer(status=CustomerStatus.CHURNED), _snapshot()
        )
    )

    result = UpdateCustomer(unit_of_work, FakePredictor()).execute(
        7, _profile(status=CustomerStatus.ACTIVE), _service(account_length=121)
    )

    assert result.service_changed is True
    assert result.customer.risk_stale is False
    assert result.probability == RiskProbability(0.82)
