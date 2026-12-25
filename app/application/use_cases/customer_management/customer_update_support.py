"""Validación y normalización de la identidad de un cliente."""

from dataclasses import replace

from app.application.dto import CustomerProfileDTO
from app.application.exceptions import InvalidAnalysisInputError
from app.application.ports.customer_repository import CustomerRepository
from app.domain.value_objects.customer_status import CustomerStatus


class CustomerUpdateSupport:
    """Agrupa las reglas de identidad que utiliza UpdateCustomer."""

    @staticmethod
    def normalize(profile: CustomerProfileDTO) -> CustomerProfileDTO:
        """Recorta texto; None omite el cambio y texto vacío queda explícito."""
        if not isinstance(profile.status, CustomerStatus):
            raise InvalidAnalysisInputError("El estado de cliente no es válido.")

        normalized = replace(
            profile,
            first_name=(profile.first_name.strip() if profile.first_name is not None else None),
            last_name=(profile.last_name.strip() if profile.last_name is not None else None),
            phone=profile.phone.strip() if profile.phone is not None else None,
            email=profile.email.strip() if profile.email is not None else None,
            company_customer_number=(
                profile.company_customer_number.strip().upper()
                if profile.company_customer_number is not None
                else None
            ),
        )
        CustomerUpdateSupport._validate(normalized)
        return normalized

    @staticmethod
    def _validate(profile: CustomerProfileDTO) -> None:
        """Valida los límites y formatos de identidad usados por la API actual."""
        if profile.first_name is not None:
            if len(profile.first_name) > 100:
                raise InvalidAnalysisInputError("El nombre no puede superar 100 caracteres.")
        if profile.last_name is not None:
            if len(profile.last_name) > 120:
                raise InvalidAnalysisInputError("Los apellidos no pueden superar 120 caracteres.")
        if profile.phone is not None:
            if not 6 <= len(profile.phone) <= 40:
                raise InvalidAnalysisInputError(
                    "El teléfono debe tener entre 6 y 40 caracteres."
                )
            if sum(character.isdigit() for character in profile.phone) < 6:
                raise InvalidAnalysisInputError(
                    "El teléfono debe contener al menos seis dígitos."
                )
        if profile.email is not None:
            valid_length = 5 <= len(profile.email) <= 254
            valid_shape = "@" in profile.email and "." in profile.email.split("@")[-1]
            if not valid_length or not valid_shape:
                raise InvalidAnalysisInputError("Escribe un correo electrónico válido.")
        if (
            profile.company_customer_number is not None
            and len(profile.company_customer_number) > 80
        ):
            raise InvalidAnalysisInputError(
                "El número de cliente no puede superar 80 caracteres."
            )

    @staticmethod
    def validate_unique(
        customer_id: int,
        profile: CustomerProfileDTO,
        customers: CustomerRepository,
    ) -> None:
        """Rechaza identificadores de contacto o externos usados por otra ficha."""
        number = profile.company_customer_number
        if number:
            existing = customers.find_by_company_number(number)
            if existing is not None and existing.customer_id != customer_id:
                raise InvalidAnalysisInputError(
                    "El número de cliente ya pertenece a otra ficha.",
                    context={"field": "company_customer_number"},
                )

        phone = profile.phone or ""
        email = profile.email or ""
        if not phone and not email:
            return

        for existing in customers.find_by_contact(phone, email):
            if existing.customer_id == customer_id:
                continue
            if phone and CustomerUpdateSupport.normalize_phone(existing.phone) == CustomerUpdateSupport.normalize_phone(phone):
                raise InvalidAnalysisInputError(
                    "El teléfono ya pertenece a otra ficha.",
                    context={"field": "phone", "customer_id": existing.customer_id},
                )
            if email and CustomerUpdateSupport.normalize_email(existing.email) == CustomerUpdateSupport.normalize_email(email):
                raise InvalidAnalysisInputError(
                    "El correo ya pertenece a otra ficha.",
                    context={"field": "email", "customer_id": existing.customer_id},
                )

    @staticmethod
    def normalize_phone(value: str) -> str:
        """Compara teléfonos usando solo sus dígitos."""
        return "".join(character for character in value if character.isdigit())

    @staticmethod
    def normalize_email(value: str) -> str:
        """Compara correos sin distinguir mayúsculas ni espacios exteriores."""
        return value.strip().casefold()
