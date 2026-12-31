"""Contrato de persistencia y consulta de clientes y capturas."""

from datetime import datetime
from typing import Protocol, Sequence, runtime_checkable

from app.application.dto import (
    CustomerDetailDTO,
    CustomerProfileDTO,
    CustomerSearchCriteriaDTO,
    CustomerSearchItemDTO,
    ServiceFeaturesDTO,
)
from app.domain.entities.customer import Customer
from app.domain.entities.service_snapshot import ServiceSnapshot
from app.domain.value_objects.risk_level import RiskLevel


@runtime_checkable
class CustomerRepository(Protocol):
    """Operaciones para fichas, capturas, búsquedas e historial de servicio."""

    def get_by_id(self, customer_id: int) -> Customer | None:
        """Devuelve la ficha identificada o None si no existe."""
        ...

    def find_by_company_number(self, number: str) -> Customer | None:
        """Busca una ficha por el número externo único de la compañía."""
        ...

    def find_by_contact(self, phone: str, email: str) -> Sequence[Customer]:
        """Devuelve todas las coincidencias para detectar contactos ambiguos."""
        ...

    def create(self, profile: CustomerProfileDTO) -> Customer:
        """Crea una ficha y devuelve la entidad con su identificador asignado."""
        ...

    def save(self, customer: Customer) -> Customer:
        """Guarda los cambios de una ficha existente."""
        ...

    def add_snapshot(
        self,
        customer_id: int,
        service: ServiceFeaturesDTO,
        captured_at: datetime,
    ) -> ServiceSnapshot:
        """Añade una captura fechada de las variables de servicio."""
        ...

    def get_latest_snapshot(self, customer_id: int) -> ServiceSnapshot | None:
        """Devuelve la captura más reciente del cliente."""
        ...

    def search(self, criteria: CustomerSearchCriteriaDTO) -> Sequence[CustomerSearchItemDTO]:
        """Busca coincidencias parciales y devuelve el riesgo vigente disponible."""
        ...

    def list_by_risk(
        self,
        level: RiskLevel,
        analysis_id: int | None = None,
        query: str | None = None,
    ) -> Sequence[CustomerSearchItemDTO]:
        """Lista clientes de un nivel, de una ejecución o del riesgo vigente."""
        ...

    def get_detail(self, customer_id: int) -> CustomerDetailDTO | None:
        """Devuelve la ficha y sus capturas para la pantalla de detalle."""
        ...

    def delete(self, customer_id: int) -> bool:
        """Elimina una ficha; devuelve False si no se encontró."""
        ...
