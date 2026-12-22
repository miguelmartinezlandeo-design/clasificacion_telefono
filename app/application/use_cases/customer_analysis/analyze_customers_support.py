"""Componentes internos que organizan el flujo del análisis por lote."""

from dataclasses import dataclass, replace

from app.application.dto import (
    AnalyzeCustomersDTO,
    CustomerProfileDTO,
)
from app.application.exceptions import (
    AmbiguousCustomerMatchError,
    BatchAnalysisError,
    InvalidAnalysisInputError,
    MatchConfirmationRequiredError,
)
from app.application.ports.unit_of_work import UnitOfWork
from app.domain.entities.customer import Customer
from app.domain.value_objects.customer_status import CustomerStatus


@dataclass(frozen=True)
class PersistenceResult:
    """Resultados identificables de la fase transaccional del lote."""

    customer_ids: dict[int, int]
    snapshot_ids: dict[int, int]
    created_customers: int = 0
    updated_customers: int = 0
    churned_saved: int = 0
    analysis_id: int | None = None
    saved_predictions: int = 0


def normalize_profile(profile: CustomerProfileDTO) -> CustomerProfileDTO:
    """Recorta los datos de texto y normaliza el número externo."""
    if not isinstance(profile.status, CustomerStatus):
        raise InvalidAnalysisInputError("El estado de cliente no es válido.")
    return replace(
        profile,
        first_name=profile.first_name.strip() if profile.first_name else None,
        last_name=profile.last_name.strip() if profile.last_name else None,
        phone=profile.phone.strip() if profile.phone else None,
        email=profile.email.strip() if profile.email else None,
        company_customer_number=(
            profile.company_customer_number.strip().upper()
            if profile.company_customer_number
            and profile.company_customer_number.strip()
            else None
        ),
    )


def identity_is_complete(profile: CustomerProfileDTO) -> bool:
    """Indica si el perfil tiene los datos requeridos para persistir una ficha."""
    return all((profile.first_name, profile.last_name, profile.phone, profile.email))


class BatchValidator:
    """Valida duplicados de identidad antes de abrir la transacción."""

    @staticmethod
    def validate(
        request: AnalyzeCustomersDTO,
        profiles: tuple[CustomerProfileDTO, ...],
        persistable_indexes: tuple[int, ...],
    ) -> None:
        """Rechaza identificadores externos y contactos repetidos en el lote."""
        BatchValidator._reject_duplicate_external_numbers(
            request, profiles, persistable_indexes
        )
        BatchValidator._reject_duplicate_contacts(
            request, profiles, persistable_indexes
        )

    @staticmethod
    def _reject_duplicate_external_numbers(
        request: AnalyzeCustomersDTO,
        profiles: tuple[CustomerProfileDTO, ...],
        indexes: tuple[int, ...],
    ) -> None:
        """Rechaza números de cliente externos repetidos."""
        seen: dict[str, int] = {}
        for index in indexes:
            number = profiles[index].company_customer_number
            if not number:
                continue
            if number in seen:
                raise BatchAnalysisError(
                    "El número externo de cliente está repetido en el lote.",
                    context={
                        "company_customer_number": number,
                        "row_numbers": (
                            request.records[seen[number]].row_number,
                            request.records[index].row_number,
                        ),
                    },
                )
            seen[number] = index

    @staticmethod
    def _reject_duplicate_contacts(
        request: AnalyzeCustomersDTO,
        profiles: tuple[CustomerProfileDTO, ...],
        indexes: tuple[int, ...],
    ) -> None:
        """Rechaza contactos repetidos entre perfiles sin número externo."""
        seen: dict[str, int] = {}
        for index in indexes:
            profile = profiles[index]
            if profile.company_customer_number:
                continue
            for value in (profile.phone, profile.email):
                key = (value or "").casefold()
                if key in seen:
                    raise BatchAnalysisError(
                        "Hay contactos repetidos entre filas del lote.",
                        context={
                            "row_numbers": (
                                request.records[seen[key]].row_number,
                                request.records[index].row_number,
                            )
                        },
                    )
                seen[key] = index


class CustomerMatchResolver:
    """Resuelve coincidencias y exige confirmación antes de cualquier escritura."""

    @staticmethod
    def resolve(
        request: AnalyzeCustomersDTO,
        profiles: tuple[CustomerProfileDTO, ...],
        indexes: tuple[int, ...],
        unit_of_work: UnitOfWork,
    ) -> dict[int, Customer]:
        """Busca perfiles por número externo o datos de contacto."""
        matches: dict[int, Customer] = {}
        confirmation_required = []

        for index in indexes:
            profile = profiles[index]
            if profile.company_customer_number:
                existing = unit_of_work.customers.find_by_company_number(
                    profile.company_customer_number
                )
            else:
                found = tuple(
                    unit_of_work.customers.find_by_contact(
                        profile.phone or "", profile.email or ""
                    )
                )
                if len(found) > 1:
                    raise AmbiguousCustomerMatchError(
                        "El teléfono o correo coincide con varias fichas.",
                        context={"row_number": request.records[index].row_number},
                    )
                existing = found[0] if found else None
                if existing is not None and not request.confirm_matches:
                    confirmation_required.append(
                        {
                            "row_number": request.records[index].row_number,
                            "customer_id": existing.customer_id,
                            "customer_name": f"{existing.first_name} {existing.last_name}",
                            "company_customer_number": existing.company_customer_number,
                        }
                    )

            if existing is not None:
                matches[index] = existing

        if confirmation_required:
            raise MatchConfirmationRequiredError(
                "Una o más coincidencias por teléfono o correo necesitan confirmación.",
                context={"matches": tuple(confirmation_required)},
            )

        return matches
