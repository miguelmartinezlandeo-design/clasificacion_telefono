"""Casos de consulta de clientes."""

from app.application.use_cases.customer_queries.get_customer_detail import GetCustomerDetail
from app.application.use_cases.customer_queries.get_customer_summary import GetCustomerSummary
from app.application.use_cases.customer_queries.list_customers_by_risk import (
    ListCustomersByRisk,
)
from app.application.use_cases.customer_queries.search_customers import SearchCustomers

__all__ = [
    "GetCustomerDetail",
    "GetCustomerSummary",
    "ListCustomersByRisk",
    "SearchCustomers",
]
