"""Repositorio SQLite para ejecuciones, predicciones y su historial."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime
import sqlite3

from app.application.dto import (
    CustomerSummaryDTO,
    PredictionHistoryItemDTO,
    RiskCountDTO,
)
from app.domain.entities.analysis_run import AnalysisRun
from app.domain.entities.prediction import Prediction
from app.domain.entities.service_snapshot import ServiceSnapshot
from app.domain.value_objects.customer_status import CustomerStatus
from app.domain.value_objects.risk_level import RiskLevel
from app.domain.value_objects.risk_probability import RiskProbability


class AnalysisSQLiteRepository:
    """Implementa AnalysisRepository usando la conexión compartida del UoW."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        # La conexión compartida mantiene estas escrituras en la transacción del UoW.
        self._connection = connection

    def create_run(self, analysis_run: AnalysisRun) -> AnalysisRun:
        """Guarda metadatos de una ejecución y devuelve su ID SQLite."""
        cursor = self._connection.execute(
            """INSERT INTO analysis_runs
               (created_at, model_artifact, sklearn_version, low_risk_cutoff,
                high_risk_cutoff, source, horizon)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                analysis_run.created_at.isoformat(),
                analysis_run.model_artifact,
                analysis_run.sklearn_version,
                analysis_run.low_risk_cutoff.value,
                analysis_run.high_risk_cutoff.value,
                analysis_run.source,
                analysis_run.horizon,
            ),
        )
        return replace(analysis_run, analysis_id=cursor.lastrowid)

    def save_predictions(
        self, predictions: Sequence[Prediction]
    ) -> Sequence[Prediction]:
        """Guarda cada predicción y devuelve copias con los IDs asignados."""
        saved = []
        for prediction in predictions:
            cursor = self._connection.execute(
                """INSERT INTO predictions
                   (analysis_id, snapshot_id, risk_probability, risk_level)
                   VALUES (?, ?, ?, ?)""",
                (
                    prediction.analysis_id,
                    prediction.snapshot_id,
                    prediction.probability.value,
                    prediction.level.value,
                ),
            )
            saved.append(replace(prediction, prediction_id=cursor.lastrowid))
        return tuple(saved)

    def get_run(self, analysis_id: int) -> AnalysisRun | None:
        row = self._connection.execute(
            "SELECT * FROM analysis_runs WHERE analysis_id = ?",
            (analysis_id,),
        ).fetchone()
        return self._analysis_run_from_row(row) if row is not None else None

    def get_current_summary(self) -> CustomerSummaryDTO:
        """Resume solo riesgos vigentes de clientes activos y no desactualizados."""
        rows = self._connection.execute(
            """WITH latest_snapshot AS (
                   SELECT s.*,
                          ROW_NUMBER() OVER (
                              PARTITION BY s.customer_id
                              ORDER BY s.captured_at DESC, s.snapshot_id DESC
                          ) AS snapshot_rank
                   FROM customer_snapshots AS s
               ),
               latest_prediction AS (
                   SELECT p.snapshot_id, s.customer_id,
                          p.risk_probability, p.risk_level,
                          ROW_NUMBER() OVER (
                              PARTITION BY s.customer_id
                              ORDER BY r.created_at DESC, p.prediction_id DESC
                          ) AS prediction_rank
                   FROM predictions AS p
                   JOIN customer_snapshots AS s ON s.snapshot_id = p.snapshot_id
                   JOIN analysis_runs AS r ON r.analysis_id = p.analysis_id
               )
               SELECT c.status, c.risk_stale,
                      CASE
                        WHEN c.status = 'active' AND c.risk_stale = 0
                             AND p.snapshot_id = s.snapshot_id
                        THEN p.risk_probability
                        ELSE NULL
                      END AS current_probability,
                      CASE
                        WHEN c.status = 'active' AND c.risk_stale = 0
                             AND p.snapshot_id = s.snapshot_id
                        THEN p.risk_level
                        ELSE NULL
                      END AS current_level
               FROM customers AS c
               LEFT JOIN latest_snapshot AS s
                 ON s.customer_id = c.customer_id AND s.snapshot_rank = 1
               LEFT JOIN latest_prediction AS p
                 ON p.customer_id = c.customer_id AND p.prediction_rank = 1"""
        ).fetchall()
        return self._summary_from_customer_rows(rows)

    def get_run_summary(self, analysis_id: int) -> CustomerSummaryDTO | None:
        """Resume las predicciones guardadas en una ejecución histórica concreta."""
        if self.get_run(analysis_id) is None:
            return None

        rows = self._connection.execute(
            """SELECT risk_probability, risk_level
               FROM predictions
               WHERE analysis_id = ?
               ORDER BY prediction_id""",
            (analysis_id,),
        ).fetchall()
        probabilities = [RiskProbability(row["risk_probability"]) for row in rows]
        levels = [RiskLevel(row["risk_level"]) for row in rows]
        total = len(rows)

        # Application solo crea predicciones para clientes activos en esa ejecución.
        return self._summary_from_values(
            total_count=total,
            active_count=total,
            churned_count=0,
            scored_count=total,
            probabilities=probabilities,
            levels=levels,
        )

    def get_customer_history(
        self, customer_id: int
    ) -> Sequence[PredictionHistoryItemDTO]:
        """Devuelve predicciones históricas aunque ya no sean el riesgo vigente."""
        rows = self._connection.execute(
            """SELECT p.prediction_id, p.analysis_id, p.snapshot_id,
                      p.risk_probability, p.risk_level,
                      s.customer_id, s.captured_at,
                      s.account_length, s.number_vmail_messages,
                      s.total_day_minutes, s.total_day_calls,
                      s.total_eve_minutes, s.total_eve_calls,
                      s.total_night_minutes, s.total_night_calls,
                      s.total_intl_minutes, s.total_intl_calls,
                      s.customer_service_calls, s.state,
                      s.international_plan, s.voice_mail_plan,
                      r.created_at, r.model_artifact, r.sklearn_version,
                      r.low_risk_cutoff, r.high_risk_cutoff, r.source, r.horizon
               FROM predictions AS p
               JOIN customer_snapshots AS s ON s.snapshot_id = p.snapshot_id
               JOIN analysis_runs AS r ON r.analysis_id = p.analysis_id
               WHERE s.customer_id = ?
               ORDER BY r.created_at, p.prediction_id""",
            (customer_id,),
        ).fetchall()

        history = []
        for row in rows:
            snapshot = ServiceSnapshot(
                customer_id=row["customer_id"],
                captured_at=datetime.fromisoformat(row["captured_at"]),
                account_length=row["account_length"],
                number_vmail_messages=row["number_vmail_messages"],
                total_day_minutes=row["total_day_minutes"],
                total_day_calls=row["total_day_calls"],
                total_eve_minutes=row["total_eve_minutes"],
                total_eve_calls=row["total_eve_calls"],
                total_night_minutes=row["total_night_minutes"],
                total_night_calls=row["total_night_calls"],
                total_intl_minutes=row["total_intl_minutes"],
                total_intl_calls=row["total_intl_calls"],
                customer_service_calls=row["customer_service_calls"],
                state=row["state"],
                international_plan=row["international_plan"],
                voice_mail_plan=row["voice_mail_plan"],
                snapshot_id=row["snapshot_id"],
            )
            prediction = Prediction(
                customer_id=row["customer_id"],
                snapshot_id=row["snapshot_id"],
                analysis_id=row["analysis_id"],
                probability=RiskProbability(row["risk_probability"]),
                level=RiskLevel(row["risk_level"]),
                prediction_id=row["prediction_id"],
            )
            run = self._analysis_run_from_row(row)
            history.append(
                PredictionHistoryItemDTO(
                    prediction=prediction,
                    snapshot_at=snapshot.captured_at,
                    analysis_run=run,
                )
            )
        return tuple(history)

    @staticmethod
    def _analysis_run_from_row(row: sqlite3.Row) -> AnalysisRun:
        """Convierte metadatos SQLite en la entidad validada por Domain."""
        return AnalysisRun(
            analysis_id=row["analysis_id"],
            created_at=datetime.fromisoformat(row["created_at"]),
            source=row["source"],
            model_artifact=row["model_artifact"],
            sklearn_version=row["sklearn_version"],
            low_risk_cutoff=RiskProbability(row["low_risk_cutoff"]),
            high_risk_cutoff=RiskProbability(row["high_risk_cutoff"]),
            horizon=row["horizon"],
        )

    @staticmethod
    def _summary_from_customer_rows(rows: Sequence[sqlite3.Row]) -> CustomerSummaryDTO:
        """Aplica el criterio vigente usando el estado y risk_stale de cada ficha."""
        active_count = sum(row["status"] == CustomerStatus.ACTIVE.value for row in rows)
        churned_count = len(rows) - active_count
        scored = [
            row for row in rows
            if row["status"] == CustomerStatus.ACTIVE.value
            and not row["risk_stale"]
            and row["current_probability"] is not None
        ]
        probabilities = [RiskProbability(row["current_probability"]) for row in scored]
        levels = [RiskLevel(row["current_level"]) for row in scored]
        return AnalysisSQLiteRepository._summary_from_values(
            total_count=len(rows),
            active_count=active_count,
            churned_count=churned_count,
            scored_count=len(scored),
            probabilities=probabilities,
            levels=levels,
        )

    @staticmethod
    def _summary_from_values(
        *,
        total_count: int,
        active_count: int,
        churned_count: int,
        scored_count: int,
        probabilities: Sequence[RiskProbability],
        levels: Sequence[RiskLevel],
    ) -> CustomerSummaryDTO:
        """Construye las métricas en el orden de niveles que usa Application."""
        average = (
            RiskProbability(round(sum(item.value for item in probabilities) / scored_count, 3))
            if scored_count
            else RiskProbability(0)
        )
        distribution = tuple(
            RiskCountDTO(
                level=level,
                count=sum(result is level for result in levels),
                percentage=(
                    round(sum(result is level for result in levels) / scored_count * 100, 1)
                    if scored_count
                    else 0.0
                ),
            )
            for level in (RiskLevel.HIGH, RiskLevel.MEDIUM, RiskLevel.LOW)
        )
        return CustomerSummaryDTO(
            total_count=total_count,
            active_count=active_count,
            churned_count=churned_count,
            scored_active_count=scored_count,
            active_without_score_count=active_count - scored_count,
            average_probability=average,
            risk_distribution=distribution,
        )
