"""Pruebas de los DTO y contratos de Application sin infraestructura real."""

from __future__ import annotations

import ast
from dataclasses import fields
from datetime import date
from pathlib import Path

from app.application.dto import (
    AnalysisResultDTO,
    AnalyzeCustomersDTO,
    CustomerAnalysisInputDTO,
    CustomerProfileDTO,
    ParsedCustomerFileDTO,
    PredictorMetadataDTO,
    ServiceFeaturesDTO,
)
from app.application.ports.analysis_repository import AnalysisRepository
from app.application.ports.customer_repository import CustomerRepository
from app.application.ports.predictor import Predictor
from app.application.ports.tabular_file_reader import TabularFileReader
from app.application.ports.unit_of_work import UnitOfWork
from app.domain.value_objects.customer_status import CustomerStatus
from app.domain.value_objects.risk_level import RiskLevel
from app.domain.value_objects.risk_probability import RiskProbability


def _service_features() -> ServiceFeaturesDTO:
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


def test_dto_de_servicio_contiene_solo_las_14_variables_del_modelo():
    names = [item.name for item in fields(ServiceFeaturesDTO)]
    service = _service_features()

    assert len(names) == 14
    assert names == [
        "account_length", "number_vmail_messages", "total_day_minutes", "total_day_calls",
        "total_eve_minutes", "total_eve_calls", "total_night_minutes", "total_night_calls",
        "total_intl_minutes", "total_intl_calls", "customer_service_calls", "state",
        "international_plan", "voice_mail_plan",
    ]
    assert not {"first_name", "last_name", "phone", "email"}.intersection(names)
    assert service.state == "KS"


def test_dto_de_ficha_permite_identidad_incompleta_de_archivo():
    profile = CustomerProfileDTO(
        first_name="Ada",
        status=CustomerStatus.ACTIVE,
        churn_date=None,
    )

    assert profile.first_name == "Ada"
    assert profile.last_name is None
    assert profile.status is CustomerStatus.ACTIVE


def test_dto_de_archivo_y_solicitud_de_analisis_comparten_filas():
    record = CustomerAnalysisInputDTO(
        row_number=2,
        profile=CustomerProfileDTO(email="ada@example.com"),
        service=_service_features(),
    )
    parsed = ParsedCustomerFileDTO("Archivo CSV", (record,))
    request = AnalyzeCustomersDTO(
        source_label=parsed.source_label,
        records=parsed.records,
        confirm_matches=True,
    )

    assert request.records[0].row_number == 2
    assert request.confirm_matches is True


class FakeCustomerRepository:
    def get_by_id(self, customer_id): return None
    def find_by_company_number(self, number): return None
    def find_by_contact(self, phone, email): return ()
    def create(self, profile): return None
    def save(self, customer): return customer
    def add_snapshot(self, customer_id, service, captured_at): return None
    def get_latest_snapshot(self, customer_id): return None
    def search(self, criteria): return ()
    def list_by_risk(self, level, analysis_id=None, query=None): return ()
    def get_detail(self, customer_id): return None
    def delete(self, customer_id): return False


class FakeAnalysisRepository:
    def create_run(self, analysis_run): return analysis_run
    def save_predictions(self, predictions): return predictions
    def get_run(self, analysis_id): return None
    def get_current_summary(self): return None
    def get_run_summary(self, analysis_id): return None
    def get_customer_history(self, customer_id): return ()


class FakePredictor:
    @property
    def metadata(self):
        return PredictorMetadataDTO("modelo-falso.joblib", "prueba")

    def predict_many(self, features):
        return tuple(RiskProbability(0.42) for _ in features)

    def validate_features(self, features):
        return None


class FakeTabularFileReader:
    def read(self, content, filename):
        return ParsedCustomerFileDTO("Archivo CSV", ())


class FakeUnitOfWork:
    def __init__(self):
        self.customers = FakeCustomerRepository()
        self.analyses = FakeAnalysisRepository()

    def __enter__(self): return self
    def __exit__(self, exc_type, exc_value, traceback): return None
    def commit(self): return None
    def rollback(self): return None


def test_fakes_pueden_satisfacer_los_contratos_por_estructura():
    assert isinstance(FakeCustomerRepository(), CustomerRepository)
    assert isinstance(FakeAnalysisRepository(), AnalysisRepository)
    assert isinstance(FakePredictor(), Predictor)
    assert isinstance(FakeTabularFileReader(), TabularFileReader)
    assert isinstance(FakeUnitOfWork(), UnitOfWork)


def test_predictor_falso_recibe_servicio_y_devuelve_probabilidad():
    predictor = FakePredictor()
    result = predictor.predict_many((_service_features(), _service_features()))

    assert predictor.metadata.model_artifact == "modelo-falso.joblib"
    assert result == (RiskProbability(0.42), RiskProbability(0.42))


def test_dto_de_salida_conserva_niveles_y_contadores():
    # El DTO transporta valores; la clasificación ya pertenece a RiskLevel.
    summary = AnalysisResultDTO(
        analysis_id=None,
        source_label="Entrada manual",
        total_clients=1,
        risk_distribution=(),
        high_risk_count=0,
        high_risk_percentage=0.0,
        average_probability=RiskProbability(0.30),
        created_customers=1,
        updated_customers=0,
        saved_snapshots=1,
        saved_predictions=1,
        temporary_rows=0,
        churned_saved=0,
        persistent=True,
    )

    assert summary.average_probability == RiskProbability(0.30)
    assert RiskLevel.from_probability(summary.average_probability) is RiskLevel.MEDIUM


def test_ports_no_importan_librerias_de_infraestructura():
    project_root = Path(__file__).parents[3]
    ports_dir = project_root / "app" / "application" / "ports"
    forbidden = {"sqlite3", "fastapi", "pandas", "sklearn", "joblib"}

    for source_path in ports_dir.rglob("*.py"):
        tree = ast.parse(source_path.read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        assert not imported.intersection(forbidden), source_path
