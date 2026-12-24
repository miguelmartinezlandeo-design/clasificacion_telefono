"""Pruebas unitarias de ListCustomersByRisk con repositorio falso en memoria."""

from datetime import datetime, timezone

import pytest

from app.application.dto import CustomerSearchItemDTO
from app.application.exceptions import InvalidAnalysisInputError
from app.application.use_cases import ListCustomersByRisk
from app.domain.entities.customer import Customer
from app.domain.exceptions import DomainError
from app.domain.value_objects.customer_status import CustomerStatus
from app.domain.value_objects.risk_level import RiskLevel
from app.domain.value_objects.risk_probability import RiskProbability


def _item(customer_id: int, probability: float) -> CustomerSearchItemDTO:
    prob = RiskProbability(probability)
    return CustomerSearchItemDTO(
        customer=Customer(
            customer_id=customer_id,
            first_name=f"Nombre{customer_id}",
            last_name="Prueba",
            phone=f"+1-555-000-{customer_id:04d}",
            email=f"cliente{customer_id}@example.com",
            status=CustomerStatus.ACTIVE,
        ),
        latest_snapshot=None,
        probability=prob,
        level=RiskLevel.from_probability(prob),
        predicted_at=datetime(2026, 12, 23, 10, 0, tzinfo=timezone.utc),
    )


class FakeCustomerRepository:
    """Doble en memoria que registra los parámetros recibidos por list_by_risk."""

    def __init__(self, items: tuple[CustomerSearchItemDTO, ...] = ()) -> None:
        self._items = items
        self.calls: list[tuple[RiskLevel, int | None, str | None]] = []

    def list_by_risk(
        self,
        level: RiskLevel,
        analysis_id: int | None = None,
        query: str | None = None,
    ) -> tuple[CustomerSearchItemDTO, ...]:
        self.calls.append((level, analysis_id, query))
        return tuple(item for item in self._items if item.level is level)


@pytest.mark.parametrize(
    ("level", "expected_ids"),
    [
        (RiskLevel.LOW, (1,)),
        (RiskLevel.MEDIUM, (2,)),
        (RiskLevel.HIGH, (3,)),
    ],
)
def test_filtra_por_nivel_de_riesgo_bajo_medio_y_alto(level: RiskLevel, expected_ids: tuple[int, ...]):
    repo = FakeCustomerRepository(
        items=(_item(1, 0.15), _item(2, 0.50), _item(3, 0.85))
    )

    result = ListCustomersByRisk(repo).execute(level)

    assert tuple(item.customer.customer_id for item in result) == expected_ids
    assert repo.calls == [(level, None, None)]


def test_reenvia_analysis_id_y_normaliza_query_al_repositorio():
    items = (_item(10, 0.90), _item(11, 0.75))
    repo = FakeCustomerRepository(items=items)

    result = ListCustomersByRisk(repo).execute(
        RiskLevel.HIGH,
        analysis_id=4,
        query="  Prueba  ",
    )

    assert result == items
    assert repo.calls == [(RiskLevel.HIGH, 4, "Prueba")]


def test_query_solo_espacios_se_envia_como_none():
    repo = FakeCustomerRepository(items=(_item(1, 0.80),))

    ListCustomersByRisk(repo).execute(RiskLevel.HIGH, query="   ")

    assert repo.calls == [(RiskLevel.HIGH, None, None)]


def test_devuelve_tupla_vacia_cuando_no_hay_resultados():
    repo = FakeCustomerRepository(items=())

    result = ListCustomersByRisk(repo).execute(RiskLevel.MEDIUM)

    assert result == ()
    assert repo.calls == [(RiskLevel.MEDIUM, None, None)]


@pytest.mark.parametrize("invalid_level", ["alto", "high", None, 1])
def test_rechaza_nivel_de_riesgo_invalido(invalid_level):
    repo = FakeCustomerRepository()

    with pytest.raises(DomainError):
        ListCustomersByRisk(repo).execute(invalid_level)  # type: ignore[arg-type]

    assert repo.calls == []


@pytest.mark.parametrize("invalid_analysis_id", [0, -5, True, "3"])
def test_rechaza_analysis_id_invalido(invalid_analysis_id):
    repo = FakeCustomerRepository()

    with pytest.raises(InvalidAnalysisInputError):
        ListCustomersByRisk(repo).execute(
            RiskLevel.LOW,
            analysis_id=invalid_analysis_id,  # type: ignore[arg-type]
        )

    assert repo.calls == []


def test_rechaza_query_que_no_es_texto():
    repo = FakeCustomerRepository()

    with pytest.raises(InvalidAnalysisInputError):
        ListCustomersByRisk(repo).execute(RiskLevel.LOW, query=123)  # type: ignore[arg-type]

    assert repo.calls == []
