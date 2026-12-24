"""Pruebas de AnalyzeCustomers con Ports falsos y sin SQLite."""

from dataclasses import replace
from datetime import date, datetime, timezone

import pytest

from app.application.dto import (
    AnalyzeCustomersDTO,
    CustomerAnalysisInputDTO,
    CustomerProfileDTO,
    PredictorMetadataDTO,
    ServiceFeaturesDTO,
)
from app.application.exceptions import (
    AmbiguousCustomerMatchError,
    BatchAnalysisError,
    InvalidAnalysisInputError,
    MatchConfirmationRequiredError,
    PredictionFailedError,
)
from app.application.ports.predictor import PredictorInputError
from app.application.use_cases.customer_analysis.analyze_customers import AnalyzeCustomers
from app.domain.entities.analysis_run import AnalysisRun
from app.domain.entities.customer import Customer
from app.domain.entities.prediction import Prediction
from app.domain.entities.service_snapshot import ServiceSnapshot
from app.domain.value_objects.customer_status import CustomerStatus
from app.domain.value_objects.risk_level import RiskLevel
from app.domain.value_objects.risk_probability import RiskProbability


AHORA = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)


def _service(account_length: int = 120) -> ServiceFeaturesDTO:
    """Devuelve un servicio válido y reconocible en la llamada al predictor."""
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


def _profile(
    *,
    customer_id: int = 1,
    first_name: str | None = "Ada",
    last_name: str | None = "Lovelace",
    phone: str | None = "+1-415-555-9801",
    email: str | None = "ada@example.com",
    company_number: str | None = "EXT-1",
    status: CustomerStatus = CustomerStatus.ACTIVE,
) -> CustomerProfileDTO:
    """Construye un perfil normal o una fila intencionalmente incompleta."""
    return CustomerProfileDTO(
        first_name=first_name,
        last_name=last_name,
        phone=phone,
        email=email,
        company_customer_number=company_number,
        status=status,
        churn_date=date(2026, 12, 1) if status is CustomerStatus.CHURNED else None,
    )


def _record(
    row_number: int,
    profile: CustomerProfileDTO | None = None,
    service: ServiceFeaturesDTO | None = None,
) -> CustomerAnalysisInputDTO:
    """Compone una fila de entrada del formato que ya define Application."""
    return CustomerAnalysisInputDTO(
        row_number=row_number,
        profile=profile or _profile(),
        service=service or _service(row_number),
    )


def _request(*records: CustomerAnalysisInputDTO, confirm_matches: bool = False):
    """Crea una solicitud normalizada de lote."""
    return AnalyzeCustomersDTO(
        source_label="Prueba manual",
        records=tuple(records),
        confirm_matches=confirm_matches,
    )


def _customer(customer_id: int = 1, company_number: str | None = None) -> Customer:
    """Crea una ficha Domain válida para las coincidencias falsas."""
    return Customer(
        customer_id=customer_id,
        first_name="Cliente",
        last_name="Existente",
        phone="+1-415-555-9801",
        email="ada@example.com",
        status=CustomerStatus.ACTIVE,
        company_customer_number=company_number,
    )


class FakePredictor:
    """Predictor falso que conserva exactamente las filas que recibe."""

    def __init__(self, values=(0.65,), error: Exception | None = None):
        # El Port del predictor devuelve el objeto de valor del Domain.
        self.values = tuple(
            value if isinstance(value, RiskProbability) else RiskProbability(value)
            for value in values
        )
        self.error = error
        self.received = None
        self.validated = []

    @property
    def metadata(self):
        return PredictorMetadataDTO("modelo-prueba.joblib", "prueba")

    def predict_many(self, features):
        self.received = tuple(features)
        if self.error is not None:
            raise self.error
        return self.values[: len(self.received)]

    def validate_features(self, features):
        self.validated.append(features)


class FakeCustomerRepository:
    """Repositorio falso con registros para búsquedas y escrituras."""

    def __init__(self):
        self.by_company_number = {}
        self.by_contact = {}
        self.customers = []
        self.snapshots = []
        self.lookup_calls = []
        self.create_calls = []
        self.save_calls = []
        self.fail_on_snapshot = False
        self.next_customer_id = 100
        self.next_snapshot_id = 200

    def find_by_company_number(self, number):
        self.lookup_calls.append(("company", number))
        return self.by_company_number.get(number)

    def find_by_contact(self, phone, email):
        self.lookup_calls.append(("contact", phone, email))
        return self.by_contact.get((phone, email), ())

    def create(self, profile):
        self.create_calls.append(profile)
        customer = Customer(
            customer_id=self.next_customer_id,
            first_name=profile.first_name or "",
            last_name=profile.last_name or "",
            phone=profile.phone or "",
            email=profile.email or "",
            status=profile.status,
            churn_date=profile.churn_date,
            company_customer_number=profile.company_customer_number,
        )
        self.next_customer_id += 1
        self.customers.append(customer)
        return customer

    def save(self, customer):
        self.save_calls.append(customer)
        self.customers.append(customer)
        return customer

    def add_snapshot(self, customer_id, service, captured_at):
        if self.fail_on_snapshot:
            raise RuntimeError("fallo simulado al guardar una captura")
        snapshot = ServiceSnapshot(
            customer_id=customer_id,
            captured_at=captured_at,
            account_length=service.account_length,
            number_vmail_messages=service.number_vmail_messages,
            total_day_minutes=service.total_day_minutes,
            total_day_calls=service.total_day_calls,
            total_eve_minutes=service.total_eve_minutes,
            total_eve_calls=service.total_eve_calls,
            total_night_minutes=service.total_night_minutes,
            total_night_calls=service.total_night_calls,
            total_intl_minutes=service.total_intl_minutes,
            total_intl_calls=service.total_intl_calls,
            customer_service_calls=service.customer_service_calls,
            state=service.state,
            international_plan=service.international_plan,
            voice_mail_plan=service.voice_mail_plan,
            snapshot_id=self.next_snapshot_id,
        )
        self.next_snapshot_id += 1
        self.snapshots.append(snapshot)
        return snapshot


class FakeAnalysisRepository:
    """Repositorio falso que asigna IDs y conserva las relaciones."""

    def __init__(self):
        self.runs = []
        self.predictions = []
        self.next_analysis_id = 300

    def create_run(self, analysis_run: AnalysisRun):
        saved = replace(analysis_run, analysis_id=self.next_analysis_id)
        self.next_analysis_id += 1
        self.runs.append(saved)
        return saved

    def save_predictions(self, predictions):
        saved = tuple(
            replace(prediction, prediction_id=index + 1)
            for index, prediction in enumerate(predictions)
        )
        self.predictions.extend(saved)
        return saved


class FakeUnitOfWork:
    """Unidad de trabajo falsa que revierte sus listas ante una excepción."""

    def __init__(self, customers=None, analyses=None):
        self.customers = customers or FakeCustomerRepository()
        self.analyses = analyses or FakeAnalysisRepository()
        self.entered = 0
        self.commit_count = 0
        self.rollback_count = 0
        self._before = None

    def __enter__(self):
        self.entered += 1
        self._before = (
            len(self.customers.customers),
            len(self.customers.snapshots),
            len(self.analyses.runs),
            len(self.analyses.predictions),
        )
        return self

    def __exit__(self, error_type, error, traceback):
        if error_type is not None:
            self.rollback_count += 1
            customers, snapshots, runs, predictions = self._before
            del self.customers.customers[customers:]
            del self.customers.snapshots[snapshots:]
            del self.analyses.runs[runs:]
            del self.analyses.predictions[predictions:]
        return False

    def commit(self):
        self.commit_count += 1


def _use_case(predictor=None, unit_of_work=None):
    """Crea el caso con dobles configurables."""
    return AnalyzeCustomers(predictor or FakePredictor(), unit_of_work or FakeUnitOfWork())


def test_analisis_individual_predice_solo_las_14_variables_y_persiste_relaciones():
    predictor = FakePredictor((0.71,))
    unit_of_work = FakeUnitOfWork()
    request = _request(_record(2, _profile(first_name=" Ada ", company_number=" ext-1 ")))

    result = AnalyzeCustomers(predictor, unit_of_work).execute(request)

    assert len(predictor.received) == 1
    assert predictor.received[0] == request.records[0].service
    assert len(predictor.received[0].__dataclass_fields__) == 14
    assert not hasattr(predictor.received[0], "email")
    assert result.total_clients == 1
    assert result.created_customers == 1
    assert result.saved_snapshots == 1
    assert result.saved_predictions == 1
    assert result.client_results[0].level is RiskLevel.HIGH
    assert result.client_results[0].customer_id == 100
    assert result.analysis_id == 300
    prediction = unit_of_work.analyses.predictions[0]
    assert prediction.analysis_id == unit_of_work.analyses.runs[0].analysis_id
    assert prediction.snapshot_id == unit_of_work.customers.snapshots[0].snapshot_id
    assert prediction.customer_id == unit_of_work.customers.customers[0].customer_id
    assert unit_of_work.commit_count == 1


def test_lote_analiza_activos_y_separa_temporales_guardados_y_predichos():
    predictor = FakePredictor((0.8, 0.3))
    unit_of_work = FakeUnitOfWork()
    request = _request(
        _record(2, _profile(company_number="EXT-A")),
        _record(3, _profile(status=CustomerStatus.CHURNED, company_number="EXT-B")),
        _record(4, _profile(first_name=None, company_number=None)),
    )

    result = AnalyzeCustomers(predictor, unit_of_work).execute(request)

    assert [item.account_length for item in predictor.received] == [2, 4]
    assert result.total_clients == 2  # Activos analizados, incluso la fila temporal.
    assert result.created_customers == 2
    assert result.updated_customers == 0
    assert result.saved_snapshots == 2
    assert result.saved_predictions == 1  # Solo el cliente activo con identidad completa.
    assert result.temporary_rows == 1
    assert result.churned_saved == 1
    assert result.persistent is True
    assert [item.level for item in result.client_results] == [
        RiskLevel.HIGH,
        RiskLevel.MEDIUM,
    ]
    assert result.client_results[1].customer_id is None
    assert len(unit_of_work.analyses.runs) == 1


def test_risk_level_usa_domain_para_bajo_medio_y_alto():
    predictor = FakePredictor((0.10, 0.30, 0.80))
    unit_of_work = FakeUnitOfWork()
    incomplete = _profile(first_name=None, company_number=None)
    request = _request(
        _record(1, incomplete),
        _record(2, incomplete),
        _record(3, incomplete),
    )

    result = AnalyzeCustomers(predictor, unit_of_work).execute(request)

    assert [item.level for item in result.client_results] == [
        RiskLevel.LOW,
        RiskLevel.MEDIUM,
        RiskLevel.HIGH,
    ]
    assert result.risk_distribution[0].count == 1
    assert result.risk_distribution[1].count == 1
    assert result.risk_distribution[2].count == 1
    assert unit_of_work.entered == 0


def test_clientes_dados_de_baja_se_guardan_sin_prediccion():
    predictor = FakePredictor(())
    unit_of_work = FakeUnitOfWork()

    result = AnalyzeCustomers(predictor, unit_of_work).execute(
        _request(_record(2, _profile(status=CustomerStatus.CHURNED)))
    )

    assert predictor.received is None
    assert result.total_clients == 0
    assert result.created_customers == 1
    assert result.saved_snapshots == 1
    assert result.saved_predictions == 0
    assert result.analysis_id is None
    assert result.churned_saved == 1
    assert unit_of_work.analyses.runs == []


def test_todas_las_filas_incompletas_se_analizan_sin_abrir_transaccion():
    predictor = FakePredictor((0.65,))
    unit_of_work = FakeUnitOfWork()
    request = _request(_record(2, _profile(email=None, company_number=None)))

    result = AnalyzeCustomers(predictor, unit_of_work).execute(request)

    assert result.total_clients == 1
    assert result.temporary_rows == 1
    assert result.persistent is False
    assert result.analysis_id is None
    assert result.saved_snapshots == result.saved_predictions == 0
    assert result.client_results[0].customer_id is None
    assert unit_of_work.entered == 0


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("account_length", -1),
        ("total_day_minutes", -0.1),
        ("number_vmail_messages", float("nan")),
        ("total_eve_minutes", float("nan")),
        ("total_night_minutes", float("inf")),
        ("total_intl_minutes", -float("inf")),
        ("state", " "),
        ("international_plan", "maybe"),
        ("voice_mail_plan", "unknown"),
    ],
)
def test_servicio_invalido_se_rechaza_antes_de_invocar_predictor(field, value):
    predictor = FakePredictor()
    unit_of_work = FakeUnitOfWork()
    service = replace(_service(), **{field: value})

    with pytest.raises(InvalidAnalysisInputError) as error:
        _use_case(predictor, unit_of_work).execute(
            _request(_record(17, service=service))
        )

    assert error.value.context == {"row_number": 17, "field": field}
    assert predictor.received is None
    assert unit_of_work.entered == 0
    assert unit_of_work.commit_count == 0
    assert unit_of_work.rollback_count == 0


def test_categoria_incompatible_se_rechaza_antes_de_predecir_y_abrir_uow():
    class RejectingPredictor(FakePredictor):
        def validate_features(self, features):
            self.validated.append(features)
            if features.state == "ZZ":
                raise PredictorInputError("categoría no aprendida", field="state")

    predictor = RejectingPredictor()
    unit_of_work = FakeUnitOfWork()

    with pytest.raises(InvalidAnalysisInputError) as error:
        _use_case(predictor, unit_of_work).execute(
            _request(_record(31, service=replace(_service(), state="ZZ")))
        )

    assert error.value.context == {"row_number": 31, "field": "state"}
    assert predictor.received is None
    assert len(predictor.validated) == 1
    assert unit_of_work.entered == 0
    assert unit_of_work.commit_count == 0


def test_categoria_incompatible_en_lote_invalido_no_predice_ninguna_fila():
    class RejectingPredictor(FakePredictor):
        def validate_features(self, features):
            self.validated.append(features)
            if features.state == "ZZ":
                raise PredictorInputError("categoría no aprendida", field="state")

    predictor = RejectingPredictor((0.4, 0.6))
    unit_of_work = FakeUnitOfWork()
    request = _request(
        _record(8, _profile(company_number="EXT-8")),
        _record(
            9,
            _profile(company_number="EXT-9"),
            replace(_service(9), state="ZZ"),
        ),
    )

    with pytest.raises(InvalidAnalysisInputError) as error:
        _use_case(predictor, unit_of_work).execute(request)

    assert error.value.context == {"row_number": 9, "field": "state"}
    assert predictor.received is None
    assert len(predictor.validated) == 2
    assert unit_of_work.entered == 0


def test_lote_valido_valida_categoria_y_predice_las_14_variables():
    predictor = FakePredictor((0.65,))
    result = _use_case(predictor).execute(_request(_record(10)))

    assert len(predictor.validated) == 1
    assert predictor.received == ( _service(10), )
    assert result.total_clients == 1


@pytest.mark.parametrize(
    ("status", "churn_date", "field"),
    [
        (CustomerStatus.CHURNED, None, "churn_date"),
        (CustomerStatus.CHURNED, "no-es-fecha", "churn_date"),
        (CustomerStatus.ACTIVE, date(2026, 12, 1), "churn_date"),
    ],
)
def test_estado_y_fecha_incoherentes_se_rechazan_antes_de_predecir(
    status, churn_date, field
):
    predictor = FakePredictor()
    unit_of_work = FakeUnitOfWork()
    profile = replace(
        _profile(status=status),
        churn_date=churn_date,
        first_name=None,  # La validación también cubre perfiles temporales.
        email=None,
        company_customer_number=None,
    )

    with pytest.raises(InvalidAnalysisInputError) as error:
        _use_case(predictor, unit_of_work).execute(
            _request(_record(23, profile=profile))
        )

    assert error.value.context == {"row_number": 23, "field": field}
    assert predictor.received is None
    assert unit_of_work.entered == 0
    assert unit_of_work.commit_count == 0


def test_un_lote_con_una_fila_invalida_no_predice_ni_persiste_la_fila_valida():
    predictor = FakePredictor()
    unit_of_work = FakeUnitOfWork()
    valid_record = _record(3)
    invalid_record = _record(
        4,
        _profile(first_name=None, email=None, company_number=None),
        replace(_service(), customer_service_calls=-1),
    )

    with pytest.raises(InvalidAnalysisInputError) as error:
        _use_case(predictor, unit_of_work).execute(
            _request(valid_record, invalid_record)
        )

    assert error.value.context == {
        "row_number": 4,
        "field": "customer_service_calls",
    }
    assert predictor.received is None
    assert unit_of_work.entered == 0
    assert unit_of_work.commit_count == 0


def test_duplicados_del_lote_se_validan_antes_de_invocar_predictor():
    predictor = FakePredictor((0.4, 0.4))
    unit_of_work = FakeUnitOfWork()
    request = _request(
        _record(2, _profile(company_number="ext-9")),
        _record(5, _profile(company_number=" EXT-9 ")),
    )

    with pytest.raises(BatchAnalysisError):
        _use_case(predictor, unit_of_work).execute(request)

    assert predictor.received is None
    assert unit_of_work.entered == 0
    assert unit_of_work.commit_count == 0


def test_estado_en_minusculas_se_normaliza_y_lote_valido_predice_las_14_variables():
    predictor = FakePredictor((0.65,))
    service = replace(_service(), state=" ks ")
    request = _request(
        _record(9, _profile(first_name=None, email=None, company_number=None), service)
    )

    result = _use_case(predictor, FakeUnitOfWork()).execute(request)

    assert predictor.received is not None
    assert len(predictor.received) == 1
    assert len(predictor.received[0].__dataclass_fields__) == 14
    assert predictor.received[0].state == "KS"
    assert result.total_clients == 1


def test_coincidencia_por_numero_externo_actualiza_sin_confirmacion():
    existing = _customer(51, "EXT-1")
    customers = FakeCustomerRepository()
    customers.by_company_number["EXT-1"] = existing
    unit_of_work = FakeUnitOfWork(customers=customers)

    result = _use_case(FakePredictor((0.4,)), unit_of_work).execute(
        _request(_record(2, _profile(first_name="Grace", company_number="ext-1")))
    )

    assert result.created_customers == 0
    assert result.updated_customers == 1
    assert customers.create_calls == []
    assert customers.save_calls[0].customer_id == 51
    assert customers.save_calls[0].first_name == "Grace"
    assert customers.lookup_calls == [("company", "EXT-1")]


def test_coincidencia_por_contacto_pide_confirmacion_antes_de_escribir():
    existing = _customer(52)
    customers = FakeCustomerRepository()
    customers.by_contact[(existing.phone, existing.email)] = (existing,)
    unit_of_work = FakeUnitOfWork(customers=customers)

    with pytest.raises(MatchConfirmationRequiredError) as error:
        _use_case(FakePredictor((0.5,)), unit_of_work).execute(
            _request(_record(2, _profile(company_number=None)))
        )

    assert error.value.context["matches"][0]["customer_id"] == 52
    assert customers.create_calls == customers.save_calls == []
    assert customers.snapshots == []
    assert unit_of_work.commit_count == 0
    assert unit_of_work.rollback_count == 1


def test_coincidencia_confirmada_por_contacto_actualiza_la_ficha():
    existing = _customer(53)
    customers = FakeCustomerRepository()
    customers.by_contact[(existing.phone, existing.email)] = (existing,)
    unit_of_work = FakeUnitOfWork(customers=customers)

    result = _use_case(FakePredictor((0.5,)), unit_of_work).execute(
        _request(_record(2, _profile(first_name="Augusta", company_number=None)), confirm_matches=True)
    )

    assert result.updated_customers == 1
    assert result.created_customers == 0
    assert customers.save_calls[0].customer_id == 53
    assert customers.save_calls[0].first_name == "Augusta"
    assert unit_of_work.commit_count == 1


def test_contacto_ambiguo_lanza_error_y_no_escribe():
    customers = FakeCustomerRepository()
    customers.by_contact[("+1-415-555-9801", "ada@example.com")] = (
        _customer(54),
        _customer(55),
    )
    unit_of_work = FakeUnitOfWork(customers=customers)

    with pytest.raises(AmbiguousCustomerMatchError) as error:
        _use_case(FakePredictor((0.5,)), unit_of_work).execute(
            _request(_record(7, _profile(company_number=None)))
        )

    assert error.value.context["row_number"] == 7
    assert customers.create_calls == customers.save_calls == []
    assert customers.snapshots == []
    assert unit_of_work.rollback_count == 1


def test_identificadores_externos_duplicados_rechazan_el_lote():
    unit_of_work = FakeUnitOfWork()
    request = _request(
        _record(2, _profile(company_number="ext-9")),
        _record(5, _profile(company_number=" EXT-9 ")),
    )

    with pytest.raises(BatchAnalysisError) as error:
        _use_case(FakePredictor((0.4, 0.4)), unit_of_work).execute(request)

    assert error.value.context["company_customer_number"] == "EXT-9"
    assert error.value.context["row_numbers"] == (2, 5)
    assert unit_of_work.entered == 0
    assert unit_of_work.customers.create_calls == []


def test_error_del_predictor_no_inicia_persistencia():
    unit_of_work = FakeUnitOfWork()
    predictor = FakePredictor(error=RuntimeError("modelo no disponible"))

    with pytest.raises(PredictionFailedError) as error:
        _use_case(predictor, unit_of_work).execute(_request(_record(2)))

    assert isinstance(error.value.__cause__, RuntimeError)
    assert unit_of_work.entered == 0


def test_error_en_escritura_revierte_toda_la_transaccion():
    customers = FakeCustomerRepository()
    customers.fail_on_snapshot = True
    unit_of_work = FakeUnitOfWork(customers=customers)

    with pytest.raises(RuntimeError, match="fallo simulado"):
        _use_case(FakePredictor((0.5,)), unit_of_work).execute(
            _request(_record(2, _profile(company_number="EXT-2")))
        )

    assert unit_of_work.commit_count == 0
    assert unit_of_work.rollback_count == 1
    assert customers.customers == []
    assert customers.snapshots == []
    assert unit_of_work.analyses.runs == []
    assert unit_of_work.analyses.predictions == []


def test_lote_sin_filas_se_rechaza_como_entrada_invalida():
    from app.application.exceptions import InvalidAnalysisInputError

    unit_of_work = FakeUnitOfWork()
    request = AnalyzeCustomersDTO(source_label="vacío", records=())

    with pytest.raises(InvalidAnalysisInputError):
        _use_case(FakePredictor(()), unit_of_work).execute(request)

    assert unit_of_work.entered == 0
