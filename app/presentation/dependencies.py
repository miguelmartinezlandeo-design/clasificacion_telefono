"""Composition Root y dependencias FastAPI de la capa Presentation."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request

from app.application.ports.predictor import Predictor
from app.application.ports.tabular_file_reader import TabularFileReader
from app.application.ports.unit_of_work import UnitOfWork
from app.application.use_cases.customer_analysis.analyze_customers import AnalyzeCustomers
from app.application.use_cases.customer_analysis.preview_risk import PreviewRisk
from app.application.use_cases.customer_analysis.recalculate_risk import RecalculateRisk
from app.application.use_cases.customer_management.change_customer_status import (
    ChangeCustomerStatus,
)
from app.application.use_cases.customer_management.delete_customer import DeleteCustomer
from app.application.use_cases.customer_management.update_customer import UpdateCustomer
from app.application.use_cases.customer_queries.get_customer_detail import GetCustomerDetail
from app.application.use_cases.customer_queries.get_customer_summary import (
    GetCustomerSummary,
)
from app.application.use_cases.customer_queries.list_customers_by_risk import (
    ListCustomersByRisk,
)
from app.application.use_cases.customer_queries.search_customers import SearchCustomers
from app.database import DB_PATH, MODEL_PATH
from app.infrastructure.database.repositories.analysis_sqlite_repository import (
    AnalysisSQLiteRepository,
)
from app.infrastructure.database.repositories.customer_sqlite_repository import (
    CustomerSQLiteRepository,
)
from app.infrastructure.database.unit_of_work import SQLiteUnitOfWork
from app.infrastructure.files.pandas_tabular_file_reader import PandasTabularFileReader
from app.infrastructure.ml.sklearn_predictor import SklearnPredictor


@dataclass
class PresentationContainer:
    """Agrupa recursos compartidos de aplicación y fábricas por petición."""

    database_path: Path
    predictor: Predictor | None
    model_warning: str | None
    file_reader: TabularFileReader
    unit_of_work_factory: Callable[[], UnitOfWork]

    def create_unit_of_work(self) -> UnitOfWork:
        """Crea una unidad de trabajo independiente para una petición."""
        return self.unit_of_work_factory()


def _default_uow_factory(database_path: Path) -> Callable[[], UnitOfWork]:
    def _factory() -> UnitOfWork:
        return SQLiteUnitOfWork(
            database_path=database_path,
            customer_repository_factory=CustomerSQLiteRepository,
            analysis_repository_factory=AnalysisSQLiteRepository,
        )

    return _factory


def build_presentation_container(
    *,
    database_path: Path = DB_PATH,
    model_path: Path = MODEL_PATH,
    predictor: Predictor | None = None,
    file_reader: TabularFileReader | None = None,
    unit_of_work_factory: Callable[[], UnitOfWork] | None = None,
) -> PresentationContainer:
    """Construye los adaptadores compartidos sin abrir conexiones SQLite globales."""
    loaded_predictor = predictor
    model_warning: str | None = None
    if loaded_predictor is None:
        try:
            loaded_predictor = SklearnPredictor(model_path=model_path)
        except Exception as error:
            model_warning = str(error)

    return PresentationContainer(
        database_path=Path(database_path),
        predictor=loaded_predictor,
        model_warning=model_warning,
        file_reader=file_reader or PandasTabularFileReader(),
        unit_of_work_factory=unit_of_work_factory or _default_uow_factory(Path(database_path)),
    )


def init_presentation(
    app: FastAPI,
    *,
    database_path: Path = DB_PATH,
    model_path: Path = MODEL_PATH,
    predictor: Predictor | None = None,
    file_reader: TabularFileReader | None = None,
    unit_of_work_factory: Callable[[], UnitOfWork] | None = None,
) -> PresentationContainer:
    """Inicializa el Composition Root en app.state una sola vez por instancia."""
    container = build_presentation_container(
        database_path=database_path,
        model_path=model_path,
        predictor=predictor,
        file_reader=file_reader,
        unit_of_work_factory=unit_of_work_factory,
    )
    app.state.presentation = container
    return container


def get_presentation_container(request: Request) -> PresentationContainer:
    """Obtiene el contenedor compartido desde el estado de FastAPI."""
    container = getattr(request.app.state, "presentation", None)
    if container is None:
        container = build_presentation_container()
        request.app.state.presentation = container
    return container


def get_predictor(
    container: PresentationContainer = Depends(get_presentation_container),
) -> Predictor:
    """Devuelve el predictor compartido o informa indisponibilidad (503)."""
    if container.predictor is None:
        raise HTTPException(
            status_code=503,
            detail=container.model_warning or "El modelo no está disponible.",
        )
    return container.predictor


def get_file_reader(
    container: PresentationContainer = Depends(get_presentation_container),
) -> TabularFileReader:
    """Devuelve el lector tabular compartido."""
    return container.file_reader


def get_unit_of_work(
    container: PresentationContainer = Depends(get_presentation_container),
) -> UnitOfWork:
    """Entrega un UnitOfWork nuevo para casos de uso que abren su propia transacción."""
    return container.create_unit_of_work()


def get_query_unit_of_work(
    container: PresentationContainer = Depends(get_presentation_container),
) -> Iterator[UnitOfWork]:
    """Abre y cierra un UnitOfWork de lectura para la petición actual."""
    with container.create_unit_of_work() as unit_of_work:
        yield unit_of_work


def get_customer_summary_use_case(
    unit_of_work: UnitOfWork = Depends(get_query_unit_of_work),
) -> GetCustomerSummary:
    return GetCustomerSummary(unit_of_work.analyses)


def get_search_customers_use_case(
    unit_of_work: UnitOfWork = Depends(get_query_unit_of_work),
) -> SearchCustomers:
    return SearchCustomers(unit_of_work.customers)


def get_customer_detail_use_case(
    unit_of_work: UnitOfWork = Depends(get_query_unit_of_work),
) -> GetCustomerDetail:
    return GetCustomerDetail(unit_of_work.customers, unit_of_work.analyses)


def get_list_customers_by_risk_use_case(
    unit_of_work: UnitOfWork = Depends(get_query_unit_of_work),
) -> ListCustomersByRisk:
    return ListCustomersByRisk(unit_of_work.customers)


def get_preview_risk_use_case(
    unit_of_work: UnitOfWork = Depends(get_query_unit_of_work),
    predictor: Predictor = Depends(get_predictor),
) -> PreviewRisk:
    return PreviewRisk(unit_of_work.customers, predictor)


def get_recalculate_risk_use_case(
    unit_of_work: UnitOfWork = Depends(get_unit_of_work),
    predictor: Predictor = Depends(get_predictor),
) -> RecalculateRisk:
    return RecalculateRisk(unit_of_work, predictor)


def get_analyze_customers_use_case(
    unit_of_work: UnitOfWork = Depends(get_unit_of_work),
    predictor: Predictor = Depends(get_predictor),
) -> AnalyzeCustomers:
    return AnalyzeCustomers(predictor, unit_of_work)


def get_update_customer_use_case(
    unit_of_work: UnitOfWork = Depends(get_unit_of_work),
    predictor: Predictor = Depends(get_predictor),
) -> UpdateCustomer:
    return UpdateCustomer(unit_of_work, predictor)


def get_change_customer_status_use_case(
    unit_of_work: UnitOfWork = Depends(get_unit_of_work),
) -> ChangeCustomerStatus:
    return ChangeCustomerStatus(unit_of_work)


def get_delete_customer_use_case(
    unit_of_work: UnitOfWork = Depends(get_unit_of_work),
) -> DeleteCustomer:
    return DeleteCustomer(unit_of_work)
