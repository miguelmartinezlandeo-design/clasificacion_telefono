"""Casos de uso de ClienteAlerta agrupados por funcionalidad."""

from app.application.use_cases.customer_queries import (
    GetCustomerDetail,
    GetCustomerSummary,
    SearchCustomers,
)

__all__ = ["GetCustomerDetail", "GetCustomerSummary", "SearchCustomers"]
