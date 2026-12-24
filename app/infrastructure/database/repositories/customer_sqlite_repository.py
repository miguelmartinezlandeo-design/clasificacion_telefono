"""Repositorio SQLite para fichas y capturas de servicio."""

from datetime import date, datetime, timezone
import re
import sqlite3
import unicodedata
from collections.abc import Sequence

from app.application.dto import (
    CustomerDetailDTO,
    CustomerProfileDTO,
    CustomerSearchCriteriaDTO,
    CustomerSearchItemDTO,
    ServiceFeaturesDTO,
)
from app.application.ports.customer_repository import CustomerRepository
from app.domain.entities.customer import Customer
from app.domain.entities.service_snapshot import ServiceSnapshot
from app.domain.value_objects.customer_status import CustomerStatus
from app.domain.value_objects.risk_level import RiskLevel
from app.domain.value_objects.risk_probability import RiskProbability


_SNAPSHOT_FIELDS = (
    "account_length",
    "number_vmail_messages",
    "total_day_minutes",
    "total_day_calls",
    "total_eve_minutes",
    "total_eve_calls",
    "total_night_minutes",
    "total_night_calls",
    "total_intl_minutes",
    "total_intl_calls",
    "customer_service_calls",
    "state",
    "international_plan",
    "voice_mail_plan",
)

_LATEST_CUSTOMER_ROWS_SQL = """
WITH latest_snapshot AS (
    SELECT s.*,
           ROW_NUMBER() OVER (
               PARTITION BY s.customer_id
               ORDER BY s.captured_at DESC, s.snapshot_id DESC
           ) AS snapshot_rank
    FROM customer_snapshots AS s
),
latest_prediction AS (
    SELECT p.snapshot_id, s.customer_id, p.risk_probability, p.risk_level,
           r.created_at AS prediction_at,
           ROW_NUMBER() OVER (
               PARTITION BY s.customer_id
               ORDER BY r.created_at DESC, p.prediction_id DESC
           ) AS prediction_rank
    FROM predictions AS p
    JOIN customer_snapshots AS s ON s.snapshot_id = p.snapshot_id
    JOIN analysis_runs AS r ON r.analysis_id = p.analysis_id
)
SELECT c.*,
       s.snapshot_id AS latest_snapshot_id,
       s.captured_at AS latest_snapshot_at,
       s.account_length, s.number_vmail_messages, s.total_day_minutes,
       s.total_day_calls, s.total_eve_minutes, s.total_eve_calls,
       s.total_night_minutes, s.total_night_calls, s.total_intl_minutes,
       s.total_intl_calls, s.customer_service_calls, s.state,
       s.international_plan, s.voice_mail_plan,
       CASE
         WHEN c.status = 'active' AND c.risk_stale = 0
              AND p.snapshot_id = s.snapshot_id THEN p.risk_probability
         ELSE NULL
       END AS current_probability,
       CASE
         WHEN c.status = 'active' AND c.risk_stale = 0
              AND p.snapshot_id = s.snapshot_id THEN p.risk_level
         ELSE NULL
       END AS current_level,
       CASE
         WHEN c.status = 'active' AND c.risk_stale = 0
              AND p.snapshot_id = s.snapshot_id THEN p.prediction_at
         ELSE NULL
       END AS prediction_at
FROM customers AS c
LEFT JOIN latest_snapshot AS s
  ON s.customer_id = c.customer_id AND s.snapshot_rank = 1
LEFT JOIN latest_prediction AS p
  ON p.customer_id = c.customer_id AND p.prediction_rank = 1
ORDER BY c.last_name, c.first_name, c.customer_id
"""


class CustomerSQLiteRepository:
    """Implementa CustomerRepository sobre la conexión que recibe del UoW."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        # No se abre otra conexión: el Unit of Work controla esta transacción.
        self._connection = connection

    def get_by_id(self, customer_id: int) -> Customer | None:
        row = self._connection.execute(
            "SELECT * FROM customers WHERE customer_id = ?",
            (customer_id,),
        ).fetchone()
        return self._customer_from_row(row) if row is not None else None

    def find_by_company_number(self, number: str) -> Customer | None:
        row = self._connection.execute(
            """SELECT * FROM customers
               WHERE upper(company_customer_number) = upper(?)
               ORDER BY customer_id LIMIT 1""",
            (number.strip(),),
        ).fetchone()
        return self._customer_from_row(row) if row is not None else None

    def find_by_contact(self, phone: str, email: str) -> Sequence[Customer]:
        """Busca contactos normalizados para detectar coincidencias duplicadas."""
        wanted_phone = self._normalize_phone(phone)
        wanted_email = self._normalize_email(email)
        if not wanted_phone and not wanted_email:
            return ()

        # Comparar en Python permite equiparar teléfonos con guiones o espacios.
        rows = self._connection.execute(
            "SELECT * FROM customers ORDER BY customer_id"
        ).fetchall()
        matches = []
        for row in rows:
            phone_matches = wanted_phone and self._normalize_phone(row["phone"]) == wanted_phone
            email_matches = wanted_email and self._normalize_email(row["email"]) == wanted_email
            if phone_matches or email_matches:
                matches.append(self._customer_from_row(row))
        return tuple(matches)

    def create(self, profile: CustomerProfileDTO) -> Customer:
        cursor = self._connection.execute(
            """INSERT INTO customers
               (company_customer_number, first_name, last_name, phone, email,
                status, risk_stale, churn_date, created_at)
               VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?)""",
            (
                profile.company_customer_number,
                profile.first_name,
                profile.last_name,
                profile.phone,
                profile.email,
                profile.status.value,
                profile.churn_date.isoformat() if profile.churn_date else None,
                datetime.now(timezone.utc).isoformat(timespec="microseconds"),
            ),
        )
        customer = self.get_by_id(cursor.lastrowid)
        if customer is None:  # Defensa ante una escritura inesperadamente incompleta.
            raise RuntimeError("SQLite no devolvió el cliente recién creado.")
        return customer

    def save(self, customer: Customer) -> Customer:
        cursor = self._connection.execute(
            """UPDATE customers
               SET company_customer_number = ?, first_name = ?, last_name = ?,
                   phone = ?, email = ?, status = ?, risk_stale = ?, churn_date = ?
               WHERE customer_id = ?""",
            (
                customer.company_customer_number,
                customer.first_name,
                customer.last_name,
                customer.phone,
                customer.email,
                customer.status.value,
                int(customer.risk_stale),
                customer.churn_date.isoformat() if customer.churn_date else None,
                customer.customer_id,
            ),
        )
        if cursor.rowcount == 0:
            raise LookupError(f"No existe el cliente con ID {customer.customer_id}.")
        return customer

    def add_snapshot(
        self,
        customer_id: int,
        service: ServiceFeaturesDTO,
        captured_at: datetime,
    ) -> ServiceSnapshot:
        columns = ", ".join(_SNAPSHOT_FIELDS)
        placeholders = ", ".join("?" for _ in _SNAPSHOT_FIELDS)
        values = tuple(getattr(service, field) for field in _SNAPSHOT_FIELDS)
        cursor = self._connection.execute(
            f"""INSERT INTO customer_snapshots
                (customer_id, captured_at, {columns})
                VALUES (?, ?, {placeholders})""",
            (customer_id, captured_at.isoformat(), *values),
        )
        row = self._connection.execute(
            "SELECT * FROM customer_snapshots WHERE snapshot_id = ?",
            (cursor.lastrowid,),
        ).fetchone()
        if row is None:
            raise RuntimeError("SQLite no devolvió la captura recién creada.")
        return self._snapshot_from_row(row)

    def get_latest_snapshot(self, customer_id: int) -> ServiceSnapshot | None:
        row = self._connection.execute(
            """SELECT * FROM customer_snapshots
               WHERE customer_id = ?
               ORDER BY captured_at DESC, snapshot_id DESC LIMIT 1""",
            (customer_id,),
        ).fetchone()
        return self._snapshot_from_row(row) if row is not None else None

    def search(self, criteria: CustomerSearchCriteriaDTO) -> Sequence[CustomerSearchItemDTO]:
        needle = self._normalize_search(criteria.query, phone=criteria.field == "phone")
        if not needle:
            return ()

        matches = []
        for row in self._latest_customer_rows():
            value = self._search_value(row, criteria.field)
            if needle in value:
                matches.append(self._search_item_from_row(row))

        # Primero van clientes puntuados, ordenados por riesgo y luego por nombre.
        matches.sort(
            key=lambda item: (
                item.probability is None,
                -(item.probability.value if item.probability else 0.0),
                item.customer.last_name.casefold(),
                item.customer.first_name.casefold(),
            )
        )
        return tuple(matches)

    def list_by_risk(
        self,
        level: RiskLevel,
        analysis_id: int | None = None,
        query: str | None = None,
    ) -> Sequence[CustomerSearchItemDTO]:
        if analysis_id is None:
            rows = self._latest_customer_rows()
            results = [
                self._search_item_from_row(row)
                for row in rows
                if row["current_level"] == level.value
            ]
            if query:
                needle = self._normalize_search(query)
                results = [
                    item for item in results
                    if needle in self._normalize_search(
                        f"{item.customer.first_name} {item.customer.last_name} "
                        f"{item.customer.company_customer_number or ''}"
                    )
                ]
            return tuple(results)

        rows = self._connection.execute(
            """SELECT c.*, s.snapshot_id AS latest_snapshot_id,
                      s.captured_at AS latest_snapshot_at,
                      s.account_length, s.number_vmail_messages,
                      s.total_day_minutes, s.total_day_calls,
                      s.total_eve_minutes, s.total_eve_calls,
                      s.total_night_minutes, s.total_night_calls,
                      s.total_intl_minutes, s.total_intl_calls,
                      s.customer_service_calls, s.state,
                      s.international_plan, s.voice_mail_plan,
                      p.risk_probability AS current_probability,
                      p.risk_level AS current_level,
                      r.created_at AS prediction_at
               FROM predictions AS p
               JOIN analysis_runs AS r ON r.analysis_id = p.analysis_id
               JOIN customer_snapshots AS s ON s.snapshot_id = p.snapshot_id
               JOIN customers AS c ON c.customer_id = s.customer_id
               WHERE p.analysis_id = ? AND p.risk_level = ?
               ORDER BY p.risk_probability DESC, c.last_name, c.first_name""",
            (analysis_id, level.value),
        ).fetchall()
        results = [self._search_item_from_row(row) for row in rows]
        if query:
            needle = self._normalize_search(query)
            results = [
                item for item in results
                if needle in self._normalize_search(
                    f"{item.customer.first_name} {item.customer.last_name} "
                    f"{item.customer.company_customer_number or ''}"
                )
            ]
        return tuple(results)

    def get_detail(self, customer_id: int) -> CustomerDetailDTO | None:
        customer = self.get_by_id(customer_id)
        if customer is None:
            return None

        rows = self._connection.execute(
            """SELECT * FROM customer_snapshots
               WHERE customer_id = ?
               ORDER BY captured_at, snapshot_id""",
            (customer_id,),
        ).fetchall()
        snapshots = tuple(self._snapshot_from_row(row) for row in rows)
        return CustomerDetailDTO(customer=customer, snapshots=snapshots)

    def delete(self, customer_id: int) -> bool:
        cursor = self._connection.execute(
            "DELETE FROM customers WHERE customer_id = ?",
            (customer_id,),
        )
        return cursor.rowcount > 0

    def _latest_customer_rows(self) -> Sequence[sqlite3.Row]:
        """Recupera cada cliente con su captura y puntuación vigentes, si existen."""
        return self._connection.execute(_LATEST_CUSTOMER_ROWS_SQL).fetchall()

    @staticmethod # Convierte una fila de cliente en la entidad del Domain.
    # Esto asegura que todos los métodos que necesiten crear un Customer lo hagan de manera consistente.
    def _customer_from_row(row: sqlite3.Row) -> Customer:
        """Centraliza la conversión para que todos los métodos creen igual la entidad."""
        churn_date = date.fromisoformat(row["churn_date"]) if row["churn_date"] else None
        return Customer(
            customer_id=row["customer_id"],
            first_name=row["first_name"],
            last_name=row["last_name"],
            phone=row["phone"],
            email=row["email"],
            status=CustomerStatus(row["status"]),
            churn_date=churn_date,
            company_customer_number=row["company_customer_number"],
            risk_stale=bool(row["risk_stale"]),
        )

    @staticmethod # Convierte una fila de captura en la entidad histórica del Domain.
    def _snapshot_from_row(row: sqlite3.Row) -> ServiceSnapshot:
        """Convierte una fila de captura en la entidad histórica del Domain."""
        return ServiceSnapshot(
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

    def _search_item_from_row(self, row: sqlite3.Row) -> CustomerSearchItemDTO:
        snapshot = None
        if row["latest_snapshot_id"] is not None:
            snapshot_row = {
                "customer_id": row["customer_id"],
                "snapshot_id": row["latest_snapshot_id"],
                "captured_at": row["latest_snapshot_at"],
                **{field: row[field] for field in _SNAPSHOT_FIELDS},
            }
            snapshot = self._snapshot_from_row(snapshot_row)  # type: ignore[arg-type]

        probability = (
            RiskProbability(row["current_probability"])
            if row["current_probability"] is not None
            else None
        )
        risk_level = (
            RiskLevel(row["current_level"]) if row["current_level"] is not None else None
        )
        predicted_at = (
            datetime.fromisoformat(row["prediction_at"])
            if row["prediction_at"] is not None
            else None
        )
        return CustomerSearchItemDTO(
            customer=self._customer_from_row(row),
            latest_snapshot=snapshot,
            probability=probability,
            level=risk_level,
            predicted_at=predicted_at,
        )

    @staticmethod # Normaliza un número de teléfono eliminando todos los caracteres que no sean dígitos.
    def _normalize_phone(value: str) -> str:
        return "".join(character for character in value if character.isdigit())

    @staticmethod # Normaliza un correo electrónico eliminando espacios y convirtiéndolo a minúsculas.
    def _normalize_email(value: str) -> str:
        return value.strip().casefold()

    @staticmethod # Normaliza un valor de búsqueda, eliminando acentos y caracteres especiales. Si es un teléfono, solo conserva los dígitos.
    def _normalize_search(value: str, *, phone: bool = False) -> str:
        clean = (
            unicodedata.normalize("NFKD", value or "")
            .encode("ascii", "ignore")
            .decode()
            .casefold()
        )
        if phone:
            return "".join(character for character in clean if character.isdigit())
        return " ".join(re.sub(r"[^a-z0-9@.+_-]", " ", clean).split())

    @classmethod
    def _search_value(cls, row: sqlite3.Row, field: str) -> str:
        if field == "full_name":
            value = f"{row['first_name']} {row['last_name']}"
        else:
            value = row[field] or ""
        return cls._normalize_search(value, phone=field == "phone")
