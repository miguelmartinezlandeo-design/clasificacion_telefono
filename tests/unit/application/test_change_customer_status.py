"""Pruebas del caso de uso ChangeCustomerStatus con dobles en memoria."""

from datetime import date

import pytest

from app.application.exceptions import CustomerNotFoundError
from app.application.use_cases.customer_management import ChangeCustomerStatus
from app.domain.entities.customer import Customer
from app.domain.exceptions import DomainError
from app.domain.value_objects.customer_status import CustomerStatus


def _customer(
    customer_id: int = 7,
    status: CustomerStatus = CustomerStatus.ACTIVE,
    churn_date: date | None = None,
    risk_stale: bool = False,
) -> Customer:
    """Construye una ficha válida para los dobles de prueba."""
    return Customer(
        customer_id=customer_id,
        first_name="Ada",
        last_name="Lovelace",
        phone="+1-415-555-9801",
        email="ada@example.com",
        status=status,
        churn_date=churn_date,
        company_customer_number="EXT-7",
        risk_stale=risk_stale,
    )


class FakeCustomers:
    """Repositorio falso de clientes en memoria."""

    def __init__(self, customer: Customer | None = None, save_error: Exception | None = None) -> None:
        self.customer = customer
        self.save_error = save_error
        self.save_calls: list[Customer] = []

    def get_by_id(self, customer_id: int) -> Customer | None:
        if self.customer is not None and self.customer.customer_id == customer_id:
            return self.customer
        return None

    def save(self, customer: Customer) -> Customer:
        if self.save_error is not None:
            raise self.save_error
        self.save_calls.append(customer)
        self.customer = customer
        return customer


class FakeAnalyses:
    """Repositorio falso mínimo para satisfacer el contrato de UnitOfWork."""


class FakeUnitOfWork:
    """Unidad de trabajo en memoria que registra commits y rollbacks."""

    def __init__(self, customers: FakeCustomers) -> None:
        self.customers = customers
        self.analyses = FakeAnalyses()
        self.commits = 0
        self.rollbacks = 0

    def __enter__(self) -> "FakeUnitOfWork":
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        if exc_type is not None:
            self.rollback()

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1


def test_active_a_churned_guarda_fecha_de_baja_y_marca_risk_stale():
    original = _customer(status=CustomerStatus.ACTIVE, churn_date=None, risk_stale=False)
    uow = FakeUnitOfWork(FakeCustomers(original))
    baja = date(2026, 12, 10)

    result = ChangeCustomerStatus(uow).execute(7, CustomerStatus.CHURNED, churn_date=baja)

    assert result.status is CustomerStatus.CHURNED
    assert result.churn_date == baja
    assert result.risk_stale is True
    assert result.first_name == original.first_name
    assert result.last_name == original.last_name
    assert result.phone == original.phone
    assert result.email == original.email
    assert result.company_customer_number == original.company_customer_number
    assert len(uow.customers.save_calls) == 1
    assert uow.commits == 1
    assert uow.rollbacks == 0


def test_churned_a_active_limpia_churn_date_y_mantiene_risk_stale_true():
    original = _customer(
        status=CustomerStatus.CHURNED,
        churn_date=date(2026, 11, 1),
        risk_stale=True,
    )
    uow = FakeUnitOfWork(FakeCustomers(original))

    result = ChangeCustomerStatus(uow).execute(7, CustomerStatus.ACTIVE)

    assert result.status is CustomerStatus.ACTIVE
    assert result.churn_date is None
    assert result.risk_stale is True
    assert result.first_name == original.first_name
    assert result.email == original.email
    assert len(uow.customers.save_calls) == 1
    assert uow.commits == 1


@pytest.mark.parametrize("stale", [False, True])
def test_active_a_active_conserva_risk_stale_y_churn_date_none(stale: bool):
    original = _customer(status=CustomerStatus.ACTIVE, churn_date=None, risk_stale=stale)
    uow = FakeUnitOfWork(FakeCustomers(original))

    result = ChangeCustomerStatus(uow).execute(7, CustomerStatus.ACTIVE)

    assert result.status is CustomerStatus.ACTIVE
    assert result.churn_date is None
    assert result.risk_stale is stale
    assert uow.commits == 1


def test_churned_a_churned_actualiza_fecha_de_baja_y_mantiene_risk_stale():
    original = _customer(
        status=CustomerStatus.CHURNED,
        churn_date=date(2026, 11, 1),
        risk_stale=False,
    )
    uow = FakeUnitOfWork(FakeCustomers(original))
    nueva_fecha = date(2026, 12, 15)

    result = ChangeCustomerStatus(uow).execute(7, CustomerStatus.CHURNED, churn_date=nueva_fecha)

    assert result.status is CustomerStatus.CHURNED
    assert result.churn_date == nueva_fecha
    assert result.risk_stale is True
    assert uow.commits == 1


def test_cliente_inexistente_lanza_customer_not_found_error():
    uow = FakeUnitOfWork(FakeCustomers(customer=None))

    with pytest.raises(CustomerNotFoundError) as error:
        ChangeCustomerStatus(uow).execute(99, CustomerStatus.CHURNED, churn_date=date(2026, 12, 1))

    assert error.value.context["customer_id"] == 99
    assert uow.customers.save_calls == []
    assert uow.commits == 0


def test_baja_sin_fecha_lanza_domain_error():
    uow = FakeUnitOfWork(FakeCustomers(_customer()))

    with pytest.raises(DomainError):
        ChangeCustomerStatus(uow).execute(7, CustomerStatus.CHURNED, churn_date=None)

    assert uow.customers.save_calls == []
    assert uow.commits == 0


def test_activo_con_fecha_de_baja_lanza_domain_error():
    uow = FakeUnitOfWork(
        FakeCustomers(_customer(status=CustomerStatus.CHURNED, churn_date=date(2026, 11, 1)))
    )

    with pytest.raises(DomainError):
        ChangeCustomerStatus(uow).execute(7, CustomerStatus.ACTIVE, churn_date=date(2026, 12, 1))

    assert uow.customers.save_calls == []
    assert uow.commits == 0


@pytest.mark.parametrize("invalid_status", ["active", "pending", None, 123])
def test_estado_invalido_lanza_domain_error(invalid_status):
    uow = FakeUnitOfWork(FakeCustomers(_customer()))

    with pytest.raises(DomainError):
        ChangeCustomerStatus(uow).execute(7, invalid_status)  # type: ignore[arg-type]

    assert uow.customers.save_calls == []
    assert uow.commits == 0


def test_error_de_persistencia_revierte_transaccion():
    uow = FakeUnitOfWork(FakeCustomers(_customer(), save_error=RuntimeError("fallo al guardar")))

    with pytest.raises(RuntimeError, match="fallo al guardar"):
        ChangeCustomerStatus(uow).execute(7, CustomerStatus.CHURNED, churn_date=date(2026, 12, 1))

    assert uow.rollbacks == 1
    assert uow.commits == 0
