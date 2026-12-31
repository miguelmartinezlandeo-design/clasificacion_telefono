"""Pruebas del cálculo temporal de riesgo mediante Ports falsos."""

import pytest

from app.application.dto import (
    PreviewRiskRequestDTO,
    ServiceFeaturesDTO,
)
from app.application.exceptions import CustomerNotFoundError, PredictionFailedError
from app.application.use_cases.customer_analysis.preview_risk import PreviewRisk
from app.domain.entities.customer import Customer
from app.domain.value_objects.customer_status import CustomerStatus
from app.domain.value_objects.risk_level import RiskLevel
from app.domain.value_objects.risk_probability import RiskProbability


def _service() -> ServiceFeaturesDTO:
    """Construye las catorce variables del contrato del predictor."""
    return ServiceFeaturesDTO(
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
    )


def _customer(customer_id: int = 17) -> Customer:
    """Devuelve una ficha de Domain válida para el Fake."""
    return Customer(
        customer_id=customer_id,
        first_name="Ada",
        last_name="Lovelace",
        phone="+1-415-555-9801",
        email="ada@example.com",
        status=CustomerStatus.ACTIVE,
    )


class FakeCustomers:
    """Fake de consulta que falla si el caso intenta escribir."""

    def __init__(self, customer: Customer | None = None):
        self.customer = customer
        self.lookups = []
        self.write_attempts = []

    def get_by_id(self, customer_id):
        self.lookups.append(customer_id)
        return self.customer

    def save(self, customer):
        self.write_attempts.append(("save", customer))
        raise AssertionError("PreviewRisk no debe guardar clientes")

    def create(self, profile):
        self.write_attempts.append(("create", profile))
        raise AssertionError("PreviewRisk no debe crear clientes")

    def add_snapshot(self, *args, **kwargs):
        self.write_attempts.append(("snapshot", args, kwargs))
        raise AssertionError("PreviewRisk no debe crear capturas")


class FakePredictor:
    """Fake predictor que registra el único payload recibido."""

    def __init__(self, result=(RiskProbability(0.71),), error=None):
        self.result = tuple(result)
        self.error = error
        self.received = None

    @property
    def metadata(self):
        raise AssertionError("PreviewRisk no necesita metadatos de análisis")

    def predict_many(self, features):
        self.received = tuple(features)
        if self.error is not None:
            raise self.error
        return self.result


def _request(status=CustomerStatus.ACTIVE):
    """Crea una solicitud con estado y servicio propuestos."""
    return PreviewRiskRequestDTO(
        customer_id=17,
        service=_service(),
        proposed_status=status,
    )


def test_cliente_activo_devuelve_probabilidad_y_nivel_sin_escrituras():
    customers = FakeCustomers(_customer())
    predictor = FakePredictor((RiskProbability(0.71),))

    result = PreviewRisk(customers, predictor).execute(_request())

    assert result.customer_id == 17
    assert result.probability == RiskProbability(0.71)
    assert result.level is RiskLevel.HIGH
    assert result.analysis_id is None
    assert result.snapshot_id is None
    assert predictor.received == (_service(),)
    assert len(predictor.received[0].__dataclass_fields__) == 14
    assert not hasattr(predictor.received[0], "email")
    assert customers.lookups == [17]
    assert customers.write_attempts == []


def test_cliente_inexistente_devuelve_error_sin_llamar_al_predictor():
    customers = FakeCustomers(None)
    predictor = FakePredictor()

    with pytest.raises(CustomerNotFoundError):
        PreviewRisk(customers, predictor).execute(_request())

    assert predictor.received is None
    assert customers.write_attempts == []


def test_cliente_propuesto_como_baja_no_recibe_prediccion():
    customers = FakeCustomers(_customer())
    predictor = FakePredictor()

    result = PreviewRisk(customers, predictor).execute(
        _request(CustomerStatus.CHURNED)
    )

    assert result.probability is None
    assert result.level is None
    assert result.analysis_id is None
    assert result.snapshot_id is None
    assert predictor.received is None
    assert customers.write_attempts == []


@pytest.mark.parametrize(
    ("probability", "expected"),
    [
        (0.20, RiskLevel.LOW),
        (0.30, RiskLevel.MEDIUM),
        (0.70, RiskLevel.MEDIUM),
        (0.80, RiskLevel.HIGH),
    ],
)
def test_clasifica_con_los_limites_del_domain(probability, expected):
    result = PreviewRisk(
        FakeCustomers(_customer()),
        FakePredictor((RiskProbability(probability),)),
    ).execute(_request())

    assert result.level is expected


def test_error_del_predictor_se_traduce_a_error_de_application():
    customers = FakeCustomers(_customer())
    predictor = FakePredictor(error=RuntimeError("modelo no disponible"))

    with pytest.raises(PredictionFailedError) as error:
        PreviewRisk(customers, predictor).execute(_request())

    assert isinstance(error.value.__cause__, RuntimeError)
    assert customers.write_attempts == []


def test_respuesta_no_conserva_identificadores_de_analisis_ni_captura():
    result = PreviewRisk(
        FakeCustomers(_customer()),
        FakePredictor((RiskProbability(0.42),)),
    ).execute(_request())

    assert result.analysis_id is None
    assert result.snapshot_id is None
