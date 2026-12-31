"""Coordinación de la actualización de la ficha de un cliente."""

from dataclasses import dataclass
from datetime import datetime, timezone

from app.application.dto import CustomerProfileDTO, ServiceFeaturesDTO
from app.application.exceptions import (
    CustomerNotFoundError,
    InvalidAnalysisInputError,
    PredictionFailedError,
)
from app.application.ports.predictor import Predictor
from app.application.ports.unit_of_work import UnitOfWork
from app.application.use_cases.customer_management.customer_service_update import (
    CustomerServiceUpdate,
)
from app.application.use_cases.customer_management.customer_update_support import (
    CustomerUpdateSupport,
)
from app.domain.entities.customer import Customer
from app.domain.entities.prediction import Prediction
from app.domain.value_objects.customer_status import CustomerStatus
from app.domain.value_objects.risk_level import RiskLevel
from app.domain.value_objects.risk_probability import RiskProbability


@dataclass(frozen=True)
class CustomerUpdateResult:
    """Resultado de actualizar una ficha y el riesgo, si se volvió a calcular."""

    customer: Customer
    service_changed: bool
    probability: RiskProbability | None = None
    level: RiskLevel | None = None


class UpdateCustomer:
    """Coordina validaciones y escrituras de identidad, servicio y riesgo."""

    def __init__(self, unit_of_work: UnitOfWork, predictor: Predictor) -> None:
        self._unit_of_work = unit_of_work
        self._service_update = CustomerServiceUpdate(predictor)

    def execute(
        self,
        customer_id: int,
        profile: CustomerProfileDTO,
        service: ServiceFeaturesDTO,
    ) -> CustomerUpdateResult:
        """Actualiza datos de cliente y confirma una única transacción."""
        now = datetime.now(timezone.utc)
        with self._unit_of_work as unit_of_work:
            current = unit_of_work.customers.get_by_id(customer_id)
            if current is None:
                raise CustomerNotFoundError(
                    f"No existe el cliente con ID {customer_id}.",
                    context={"customer_id": customer_id},
                )

            normalized = CustomerUpdateSupport.normalize(profile)
            CustomerUpdateSupport.validate_unique(
                customer_id, normalized, unit_of_work.customers
            )
            latest = unit_of_work.customers.get_latest_snapshot(customer_id)
            self._service_update.validate(customer_id, service, now)
            service_changed = self._service_update.has_changed(latest, service)

            updated = unit_of_work.customers.save(
                self._updated_customer(
                    current,
                    normalized,
                    self._service_update.risk_is_stale(
                        current, normalized.status, service_changed
                    ),
                )
            )

            probability = None
            level = None
            if service_changed:
                snapshot = unit_of_work.customers.add_snapshot(
                    customer_id, service, now
                )
                if normalized.status is CustomerStatus.ACTIVE:
                    probability, level, analysis_id = (
                        self._service_update.predict_and_create_run(
                            service, now, unit_of_work.analyses
                        )
                    )
                    if snapshot.snapshot_id is None:
                        raise InvalidAnalysisInputError(
                            "El repositorio no asignó identificador a la nueva captura."
                        )
                    persisted = tuple(
                        unit_of_work.analyses.save_predictions(
                            (
                                Prediction(
                                    customer_id=customer_id,
                                    snapshot_id=snapshot.snapshot_id,
                                    analysis_id=analysis_id,
                                    probability=probability,
                                    level=level,
                                ),
                            )
                        )
                    )
                    if len(persisted) != 1:
                        raise PredictionFailedError(
                            "El repositorio no guardó la predicción de edición."
                        )

            unit_of_work.commit()

        return CustomerUpdateResult(
            customer=updated,
            service_changed=service_changed,
            probability=probability,
            level=level,
        )

    @staticmethod
    def _updated_customer(
        current: Customer,
        profile: CustomerProfileDTO,
        risk_stale: bool,
    ) -> Customer:
        """Combina los campos recibidos con los valores que no se modificaron."""
        if profile.company_customer_number is None:
            company_number = current.company_customer_number
        elif profile.company_customer_number == "":
            company_number = None
        else:
            company_number = profile.company_customer_number

        return Customer(
            customer_id=current.customer_id,
            company_customer_number=company_number,
            first_name=(
                current.first_name if profile.first_name is None else profile.first_name
            ),
            last_name=(
                current.last_name if profile.last_name is None else profile.last_name
            ),
            phone=current.phone if profile.phone is None else profile.phone,
            email=current.email if profile.email is None else profile.email,
            status=profile.status,
            churn_date=profile.churn_date,
            risk_stale=risk_stale,
        )
