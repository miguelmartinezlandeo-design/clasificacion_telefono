"""Presenters que convierten DTO de Application al formato JSON actual de la API."""

from __future__ import annotations

from collections.abc import Sequence

from app.application.dto import (
    AnalysisResultDTO,
    CustomerDetailDTO,
    CustomerSearchItemDTO,
    CustomerSearchResultDTO,
    CustomerSummaryDTO,
    RiskAssessmentDTO,
    RiskCountDTO,
)
from app.application.use_cases.customer_management.update_customer import (
    CustomerUpdateResult,
)
from app.domain.entities.customer import Customer
from app.domain.entities.service_snapshot import ServiceSnapshot
from app.domain.value_objects.risk_level import RiskLevel
from app.domain.value_objects.risk_probability import RiskProbability

_LEVEL_LABELS_ES = {
    RiskLevel.HIGH: "alto",
    RiskLevel.MEDIUM: "medio",
    RiskLevel.LOW: "bajo",
}


def present_risk_level(level: RiskLevel | None) -> str | None:
    """Convierte el nivel de riesgo de Domain a la etiqueta en español."""
    if level is None:
        return None
    return _LEVEL_LABELS_ES[level]


def present_risk_score(probability: RiskProbability | None) -> float | None:
    """Convierte una probabilidad 0–1 a porcentaje 0–100 con una décima."""
    if probability is None:
        return None
    return round(probability.value * 100, 1)


def present_risk_distribution(distribution: Sequence[RiskCountDTO]) -> dict[str, dict]:
    """Convierte la distribución de riesgos al diccionario esperado por el frontend."""
    by_level = {item.level: item for item in distribution}
    payload: dict[str, dict] = {}
    for level in (RiskLevel.HIGH, RiskLevel.MEDIUM, RiskLevel.LOW):
        item = by_level.get(level)
        payload[_LEVEL_LABELS_ES[level]] = {
            "count": item.count if item is not None else 0,
            "percentage": item.percentage if item is not None else 0,
        }
    return payload


def present_service_snapshot(snapshot: ServiceSnapshot | None) -> dict | None:
    """Serializa las 14 variables de una captura sin incluir datos personales."""
    if snapshot is None:
        return None
    return {
        "account_length": snapshot.account_length,
        "number_vmail_messages": snapshot.number_vmail_messages,
        "total_day_minutes": snapshot.total_day_minutes,
        "total_day_calls": snapshot.total_day_calls,
        "total_eve_minutes": snapshot.total_eve_minutes,
        "total_eve_calls": snapshot.total_eve_calls,
        "total_night_minutes": snapshot.total_night_minutes,
        "total_night_calls": snapshot.total_night_calls,
        "total_intl_minutes": snapshot.total_intl_minutes,
        "total_intl_calls": snapshot.total_intl_calls,
        "customer_service_calls": snapshot.customer_service_calls,
        "state": snapshot.state,
        "international_plan": snapshot.international_plan,
        "voice_mail_plan": snapshot.voice_mail_plan,
    }


def _present_search_item(item: CustomerSearchItemDTO) -> dict:
    customer = item.customer
    return {
        "customer_id": customer.customer_id,
        "company_customer_number": customer.company_customer_number,
        "first_name": customer.first_name,
        "last_name": customer.last_name,
        "phone": customer.phone,
        "email": customer.email,
        "status": customer.status.value,
        "churn_date": customer.churn_date.isoformat() if customer.churn_date else None,
        "risk_score": present_risk_score(item.probability),
        "risk_level": present_risk_level(item.level),
        "prediction_at": item.predicted_at.isoformat() if item.predicted_at else None,
        "risk_stale": customer.risk_stale,
        "service": present_service_snapshot(item.latest_snapshot),
    }


def present_customer_summary(
    summary: CustomerSummaryDTO,
    *,
    model_warning: str | None = None,
) -> dict:
    """Convierte CustomerSummaryDTO al formato de GET /api/demo."""
    distribution = present_risk_distribution(summary.risk_distribution)
    high = distribution["alto"]
    return {
        "source": "Riesgo vigente de clientes en SQLite",
        "total_clients": summary.total_count,
        "risk_distribution": distribution,
        "high_risk_count": high["count"],
        "high_risk_percentage": high["percentage"],
        "average_score": present_risk_score(summary.average_probability),
        "risk_levels": {"low_below": 30, "high_above": 70},
        "time_horizon": "Riesgo general; el modelo no predice cuándo ocurrirá la baja.",
        "model_warning": model_warning,
        "analysis_id": None,
        "active_count": summary.active_count,
        "churned_count": summary.churned_count,
        "active_without_score_count": summary.active_without_score_count,
        "scored_active_count": summary.scored_active_count,
        "persistence": True,
    }


def present_customer_search_result(result: CustomerSearchResultDTO) -> dict:
    """Convierte CustomerSearchResultDTO al formato de GET /api/customers/search."""
    return {
        "query": result.criteria.query,
        "field": result.criteria.field,
        "total_count": result.total_count,
        "active_count": result.active_count,
        "churned_count": result.churned_count,
        "scored_active_count": result.scored_active_count,
        "active_without_score_count": result.active_without_score_count,
        "average_score": present_risk_score(result.average_probability),
        "risk_distribution": present_risk_distribution(result.risk_distribution),
        "customers": [_present_search_item(item) for item in result.customers],
    }


def present_customer_list_by_risk(
    risk_level_es: str,
    items: Sequence[CustomerSearchItemDTO],
    *,
    analysis_id: int | None = None,
) -> dict:
    """Convierte el resultado de ListCustomersByRisk al formato de GET /api/customers."""
    payload: dict = {
        "risk_level": risk_level_es,
        "saved_count": len(items),
        "customers": [_present_search_item(item) for item in items],
    }
    if analysis_id is not None:
        payload["analysis_id"] = analysis_id
    return payload


def present_customer_detail(detail: CustomerDetailDTO) -> dict:
    """Convierte CustomerDetailDTO al formato de GET /api/customers/{id}."""
    customer = detail.customer
    return {
        "customer": {
            "customer_id": customer.customer_id,
            "company_customer_number": customer.company_customer_number,
            "first_name": customer.first_name,
            "last_name": customer.last_name,
            "phone": customer.phone,
            "email": customer.email,
            "status": customer.status.value,
            "churn_date": customer.churn_date.isoformat() if customer.churn_date else None,
            "risk_stale": customer.risk_stale,
        },
        "snapshots": [
            {
                "snapshot_id": snapshot.snapshot_id,
                "customer_id": snapshot.customer_id,
                "captured_at": snapshot.captured_at.isoformat(),
                **(present_service_snapshot(snapshot) or {}),
            }
            for snapshot in detail.snapshots
        ],
        "history": [
            {
                "snapshot_id": item.prediction.snapshot_id,
                "captured_at": item.snapshot_at.isoformat(),
                "analysis_id": item.prediction.analysis_id,
                "analysis_date": item.analysis_run.created_at.isoformat(),
                "risk_score": present_risk_score(item.prediction.probability),
                "risk_level": present_risk_level(item.prediction.level),
                "model_artifact": item.analysis_run.model_artifact,
                "horizon": item.analysis_run.horizon,
            }
            for item in detail.history
        ],
    }


def present_risk_assessment(
    assessment: RiskAssessmentDTO,
    *,
    saved: bool | None = None,
    message: str | None = None,
) -> dict:
    """Convierte RiskAssessmentDTO para respuestas de vista previa o recálculo."""
    payload: dict = {
        "customer_id": assessment.customer_id,
        "risk_score": present_risk_score(assessment.probability),
        "risk_level": present_risk_level(assessment.level),
    }
    if saved is not None:
        payload["saved"] = saved
    if message is not None:
        payload["message"] = message
    return payload


def present_analysis_result(
    result: AnalysisResultDTO,
    *,
    model_warning: str | None = None,
) -> dict:
    """Convierte AnalysisResultDTO al formato de respuesta de análisis."""
    return {
        "analysis_id": result.analysis_id,
        "source": result.source_label,
        "total_clients": result.total_clients,
        "risk_distribution": present_risk_distribution(result.risk_distribution),
        "high_risk_count": result.high_risk_count,
        "high_risk_percentage": result.high_risk_percentage,
        "average_score": present_risk_score(result.average_probability),
        "risk_levels": {"low_below": 30, "high_above": 70},
        "time_horizon": "Riesgo general; el modelo no predice cuándo ocurrirá la baja.",
        "model_warning": model_warning,
        "created_customers": result.created_customers,
        "updated_customers": result.updated_customers,
        "saved_snapshots": result.saved_snapshots,
        "saved_predictions": result.saved_predictions,
        "temporary_rows": result.temporary_rows,
        "churned_saved": result.churned_saved,
        "persistent": result.persistent,
        "client_results": [
            {
                "row": item.row_number,
                "risk_score": present_risk_score(item.probability),
                "risk_level": present_risk_level(item.level),
                "customer_id": item.customer_id,
            }
            for item in result.client_results
        ],
    }


def present_customer_update(result: CustomerUpdateResult) -> dict:
    """Convierte CustomerUpdateResult al formato de PUT /api/customers/{id}."""
    return {
        "customer_id": result.customer.customer_id,
        "service_changed": result.service_changed,
        "risk_score": present_risk_score(result.probability),
        "risk_level": present_risk_level(result.level),
        "message": "Ficha actualizada.",
    }


def present_customer_status_update(customer: Customer) -> dict:
    """Convierte Customer al formato de PATCH /api/customers/{id}/status."""
    return {
        "customer_id": customer.customer_id,
        "status": customer.status.value,
        "churn_date": customer.churn_date.isoformat() if customer.churn_date else None,
    }
