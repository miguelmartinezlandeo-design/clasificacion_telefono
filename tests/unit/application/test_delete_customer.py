"""Pruebas de DeleteCustomer con repositorio y UnitOfWork en memoria."""

import pytest

from app.application.exceptions import CustomerNotFoundError
from app.application.use_cases.customer_management.delete_customer import DeleteCustomer


class FakeCustomers:
    """Repositorio falso que registra la llamada a delete y sus errores."""

    def __init__(self, delete_result=True, delete_error=None):
        self.delete_result = delete_result
        self.delete_error = delete_error
        self.delete_calls = []

    def delete(self, customer_id):
        self.delete_calls.append(customer_id)
        if self.delete_error is not None:
            raise self.delete_error
        return self.delete_result


class FakeUnitOfWork:
    """Transacción falsa que revierte cuando el caso sale con una excepción."""

    def __init__(self, customers):
        self.customers = customers
        self.analyses = object()
        self.commit_calls = 0
        self.rollback_calls = 0
        self.commit_error = None

    def __enter__(self):
        return self

    def __exit__(self, error_type, error, traceback):
        if error_type is not None:
            self.rollback()
        return False

    def commit(self):
        self.commit_calls += 1
        if self.commit_error is not None:
            raise self.commit_error

    def rollback(self):
        self.rollback_calls += 1


def test_cliente_existente_se_elimina_y_confirma():
    customers = FakeCustomers(delete_result=True)
    unit_of_work = FakeUnitOfWork(customers)

    result = DeleteCustomer(unit_of_work).execute(31)

    assert result is None
    assert customers.delete_calls == [31]
    assert unit_of_work.commit_calls == 1
    assert unit_of_work.rollback_calls == 0


def test_cliente_inexistente_lanza_error_y_no_confirma():
    customers = FakeCustomers(delete_result=False)
    unit_of_work = FakeUnitOfWork(customers)

    with pytest.raises(CustomerNotFoundError) as error:
        DeleteCustomer(unit_of_work).execute(404)

    assert error.value.context == {"customer_id": 404}
    assert customers.delete_calls == [404]
    assert unit_of_work.commit_calls == 0
    assert unit_of_work.rollback_calls == 1


def test_error_de_delete_no_confirma_y_revierte():
    customers = FakeCustomers(delete_error=RuntimeError("fallo al borrar"))
    unit_of_work = FakeUnitOfWork(customers)

    with pytest.raises(RuntimeError, match="fallo al borrar"):
        DeleteCustomer(unit_of_work).execute(31)

    assert customers.delete_calls == [31]
    assert unit_of_work.commit_calls == 0
    assert unit_of_work.rollback_calls == 1


def test_error_de_commit_se_propaga_y_unit_of_work_revierte():
    customers = FakeCustomers(delete_result=True)
    unit_of_work = FakeUnitOfWork(customers)
    unit_of_work.commit_error = RuntimeError("fallo al confirmar")

    with pytest.raises(RuntimeError, match="fallo al confirmar"):
        DeleteCustomer(unit_of_work).execute(31)

    assert customers.delete_calls == [31]
    assert unit_of_work.commit_calls == 1
    assert unit_of_work.rollback_calls == 1
