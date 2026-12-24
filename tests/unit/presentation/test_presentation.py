"""Pruebas unitarias de la capa Presentation sin usar la base de datos real."""

from __future__ import annotations

from datetime import date, datetime, timezone

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
import pytest

from app.application.dto import (
    AnalysisResultDTO,
    CustomerDetailDTO,
    CustomerRiskResultDTO,
    CustomerSearchCriteriaDTO,
    CustomerSearchItemDTO,
    CustomerSearchResultDTO,
    CustomerSummaryDTO,
    PredictionHistoryItemDTO,
    PredictorMetadataDTO,
    RiskAssessmentDTO,
    RiskCountDTO,
)
from app.application.exceptions import (
    AmbiguousCustomerMatchError,
    BatchAnalysisError,
    CustomerNotFoundError,
    InactiveCustomerError,
    InvalidAnalysisInputError,
    MatchConfirmationRequiredError,
    PredictionFailedError,
    ServiceSnapshotNotFoundError,
)
from app.application.ports.predictor import PredictorInputError
from app.domain.entities.analysis_run import AnalysisRun
from app.domain.entities.customer import Customer
from app.domain.entities.prediction import Prediction
from app.domain.entities.service_snapshot import ServiceSnapshot
from app.domain.exceptions import DomainError
from app.domain.value_objects.customer_status import CustomerStatus
from app.domain.value_objects.risk_level import RiskLevel
from app.domain.value_objects.risk_probability import RiskProbability
from app.infrastructure.database.unit_of_work import SQLiteUnitOfWork
from app.presentation.dependencies import (
    build_presentation_container,
    get_file_reader,
    get_predictor,
    get_query_unit_of_work,
    get_unit_of_work,
    init_presentation,
)
from app.presentation.error_handlers import (
    http_exception_from_error,
    register_exception_handlers,
)
from app.presentation.presenters import (
    present_analysis_result,
    present_customer_detail,
    present_customer_list_by_risk,
    present_customer_search_result,
    present_customer_summary,
    present_risk_assessment,
)

AHORA = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)


class FakePredictor:
    def __init__(self) -> None:
        self.metadata = PredictorMetadataDTO("fake.joblib", "1.9.0")

    def validate_features(self, features) -> None:
        return None

    def predict_many(self, features):
        return tuple(RiskProbability(0.5) for _ in features)


class FakeReader:
    def read(self, content: bytes, filename: str):
        raise NotImplementedError


def _sample_customer(customer_id: int = 1) -> Customer:
    return Customer(
        customer_id=customer_id,
        first_name="Ada",
        last_name="Lovelace",
        phone="+1-415-555-0101",
        email="ada@example.com",
        status=CustomerStatus.ACTIVE,
        company_customer_number="EXT-1",
    )


def _sample_snapshot(customer_id: int = 1, snapshot_id: int = 10) -> ServiceSnapshot:
    return ServiceSnapshot(
        customer_id=customer_id,
        captured_at=AHORA,
        account_length=100,
        number_vmail_messages=10,
        total_day_minutes=180.0,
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


def test_build_presentation_container_comparte_predictor_y_crea_uow_distintos(tmp_path):
    predictor = FakePredictor()
    reader = FakeReader()
    container = build_presentation_container(
        database_path=tmp_path / "temp.db",
        predictor=predictor,
        file_reader=reader,
    )

    uow_1 = container.create_unit_of_work()
    uow_2 = container.create_unit_of_work()

    assert container.predictor is predictor
    assert container.file_reader is reader
    assert container.model_warning is None
    assert isinstance(uow_1, SQLiteUnitOfWork)
    assert isinstance(uow_2, SQLiteUnitOfWork)
    assert uow_1 is not uow_2


def test_init_presentation_reutiliza_predictor_y_aisla_uow_por_peticion(tmp_path):
    app = FastAPI()
    predictor = FakePredictor()
    init_presentation(
        app,
        database_path=tmp_path / "temp.db",
        predictor=predictor,
        file_reader=FakeReader(),
    )

    seen_predictors = []
    seen_uow_ids = []

    @app.get("/probe")
    def probe(
        pred=Depends(get_predictor),
        uow=Depends(get_unit_of_work),
        reader=Depends(get_file_reader),
    ):
        seen_predictors.append(id(pred))
        seen_uow_ids.append(id(uow))
        return {"ok": reader is not None}

    with TestClient(app) as client:
        assert client.get("/probe").status_code == 200
        assert client.get("/probe").status_code == 200

    assert len(set(seen_predictors)) == 1
    assert len(set(seen_uow_ids)) == 2


def test_sustitucion_de_dependencias_en_pruebas_con_dependency_overrides(tmp_path):
    app = FastAPI()
    init_presentation(
        app,
        database_path=tmp_path / "temp.db",
        predictor=FakePredictor(),
        file_reader=FakeReader(),
    )

    class OverridePredictor(FakePredictor):
        pass

    override_predictor = OverridePredictor()
    app.dependency_overrides[get_predictor] = lambda: override_predictor

    @app.get("/override-check")
    def check(pred=Depends(get_predictor)):
        return {"is_override": pred is override_predictor}

    with TestClient(app) as client:
        response = client.get("/override-check")

    assert response.status_code == 200
    assert response.json() == {"is_override": True}


def test_get_predictor_devuelve_503_si_el_modelo_no_se_cargo(tmp_path):
    app = FastAPI()
    init_presentation(
        app,
        database_path=tmp_path / "temp.db",
        model_path=tmp_path / "inexistente.joblib",
        file_reader=FakeReader(),
    )

    @app.get("/need-model")
    def need_model(pred=Depends(get_predictor)):
        return {"ok": True}

    with TestClient(app) as client:
        response = client.get("/need-model")

    assert response.status_code == 503


def test_get_query_unit_of_work_abre_y_cierra_contexto_por_peticion(tmp_path):
    events = []

    class SpyUOW:
        customers = object()
        analyses = object()

        def __enter__(self):
            events.append("enter")
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            events.append("exit")

        def commit(self):
            events.append("commit")

        def rollback(self):
            events.append("rollback")

    app = FastAPI()
    init_presentation(
        app,
        database_path=tmp_path / "temp.db",
        predictor=FakePredictor(),
        file_reader=FakeReader(),
        unit_of_work_factory=SpyUOW,
    )

    @app.get("/query")
    def query(uow=Depends(get_query_unit_of_work)):
        return {"has_customers": uow.customers is not None}

    with TestClient(app) as client:
        response = client.get("/query")

    assert response.status_code == 200
    assert events == ["enter", "exit"]


def test_presenters_convierten_dtos_al_formato_http_actual():
    customer = _sample_customer()
    snapshot = _sample_snapshot()
    prob = RiskProbability(0.752)
    level = RiskLevel.from_probability(prob)
    distribution = (
        RiskCountDTO(RiskLevel.HIGH, 1, 100.0),
        RiskCountDTO(RiskLevel.MEDIUM, 0, 0.0),
        RiskCountDTO(RiskLevel.LOW, 0, 0.0),
    )

    summary_json = present_customer_summary(
        CustomerSummaryDTO(
            total_count=2,
            active_count=1,
            churned_count=1,
            scored_active_count=1,
            active_without_score_count=0,
            average_probability=prob,
            risk_distribution=distribution,
        )
    )
    assert summary_json["total_clients"] == 2
    assert summary_json["average_score"] == 75.2
    assert summary_json["risk_distribution"]["alto"] == {"count": 1, "percentage": 100.0}
    assert summary_json["risk_levels"] == {"low_below": 30, "high_above": 70}

    item = CustomerSearchItemDTO(
        customer=customer,
        latest_snapshot=snapshot,
        probability=prob,
        level=level,
        predicted_at=AHORA,
    )
    search_json = present_customer_search_result(
        CustomerSearchResultDTO(
            criteria=CustomerSearchCriteriaDTO(field="email", query="ada"),
            total_count=1,
            active_count=1,
            churned_count=0,
            scored_active_count=1,
            active_without_score_count=0,
            average_probability=prob,
            risk_distribution=distribution,
            customers=(item,),
        )
    )
    assert search_json["average_score"] == 75.2
    assert search_json["customers"][0]["risk_level"] == "alto"
    assert search_json["customers"][0]["service"]["state"] == "KS"

    list_json = present_customer_list_by_risk("alto", (item,))
    assert list_json["risk_level"] == "alto"
    assert list_json["saved_count"] == 1

    detail_json = present_customer_detail(
        CustomerDetailDTO(
            customer=customer,
            snapshots=(snapshot,),
            history=(
                PredictionHistoryItemDTO(
                    prediction=Prediction(
                        customer_id=1,
                        snapshot_id=10,
                        analysis_id=5,
                        probability=prob,
                        level=level,
                        prediction_id=9,
                    ),
                    snapshot_at=AHORA,
                    analysis_run=AnalysisRun(
                        created_at=AHORA,
                        source="Entrada manual",
                        model_artifact="random_forest_churn.joblib",
                        sklearn_version="1.9.0",
                        analysis_id=5,
                    ),
                ),
            ),
        )
    )
    assert detail_json["customer"]["customer_id"] == 1
    assert detail_json["history"][0]["risk_score"] == 75.2
    assert detail_json["history"][0]["risk_level"] == "alto"

    preview_json = present_risk_assessment(
        RiskAssessmentDTO(customer_id=1, probability=prob, level=level),
        saved=False,
        message="Vista previa",
    )
    assert preview_json == {
        "customer_id": 1,
        "risk_score": 75.2,
        "risk_level": "alto",
        "saved": False,
        "message": "Vista previa",
    }

    analysis_json = present_analysis_result(
        AnalysisResultDTO(
            analysis_id=5,
            source_label="Entrada manual",
            total_clients=1,
            risk_distribution=distribution,
            high_risk_count=1,
            high_risk_percentage=100.0,
            average_probability=prob,
            created_customers=1,
            updated_customers=0,
            saved_snapshots=1,
            saved_predictions=1,
            temporary_rows=0,
            churned_saved=0,
            persistent=True,
            client_results=(CustomerRiskResultDTO(row_number=2, probability=prob, level=level, customer_id=1),),
        )
    )
    assert analysis_json["average_score"] == 75.2
    assert analysis_json["client_results"] == [
        {"row": 2, "risk_score": 75.2, "risk_level": "alto", "customer_id": 1}
    ]


@pytest.mark.parametrize(
    ("error", "expected_status"),
    [
        (CustomerNotFoundError("No existe."), 404),
        (AmbiguousCustomerMatchError("Ambiguo."), 409),
        (MatchConfirmationRequiredError("Confirmar.", context={"matches": [{"row": 2}]}), 409),
        (InactiveCustomerError("Solo activos."), 409),
        (
            InvalidAnalysisInputError(
                "El teléfono ya pertenece a otra ficha.",
                context={"field": "phone"},
            ),
            409,
        ),
        (InvalidAnalysisInputError("Dato inválido."), 400),
        (ServiceSnapshotNotFoundError("Sin captura."), 400),
        (BatchAnalysisError("Lote inválido."), 400),
        (DomainError("Regla incumplida."), 400),
        (PredictorInputError("Estado desconocido.", field="state"), 400),
        (PredictionFailedError("Fallo al predecir."), 500),
    ],
)
def test_traduccion_de_excepciones_a_codigos_http(error, expected_status):
    http_error = http_exception_from_error(error)
    assert http_error.status_code == expected_status


def test_register_exception_handlers_responde_con_formato_fastapi():
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/ambiguous")
    def ambiguous():
        raise AmbiguousCustomerMatchError("Coincidencia múltiple.")

    with TestClient(app) as client:
        response = client.get("/ambiguous")

    assert response.status_code == 409
    assert response.json() == {
        "detail": {
            "code": "AMBIGUOUS_CONTACT",
            "message": "Coincidencia múltiple.",
        }
    }
