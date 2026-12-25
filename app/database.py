"""SQLite schema and fictional seed data for the ClienteAlerta demo."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import joblib
import pandas as pd
import sklearn

APP_DIR = Path(__file__).resolve().parent
PROJECT_DIR = APP_DIR.parent
DATA_DIR = APP_DIR / "data"
DB_PATH = DATA_DIR / "clientealerta_demo.db"
MODEL_PATH = PROJECT_DIR / "random_forest_churn.joblib"
SAMPLE_PATH = DATA_DIR / "clientes_prueba_modelo.csv"

FEATURES = [
    "account length",
    "number vmail messages",
    "total day minutes",
    "total day calls",
    "total eve minutes",
    "total eve calls",
    "total night minutes",
    "total night calls",
    "total intl minutes",
    "total intl calls",
    "customer service calls",
    "state",
    "international plan",
    "voice mail plan",
]

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS customers (
    customer_id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_customer_number TEXT UNIQUE,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    phone TEXT NOT NULL,
    email TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'churned')),
    risk_stale INTEGER NOT NULL DEFAULT 0 CHECK (risk_stale IN (0, 1)),
    churn_date TEXT,
    created_at TEXT NOT NULL,
    CHECK (
        (status = 'active' AND churn_date IS NULL)
        OR (status = 'churned' AND churn_date IS NOT NULL)
    )
);

CREATE TABLE IF NOT EXISTS customer_snapshots (
    snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER NOT NULL,
    captured_at TEXT NOT NULL,
    account_length INTEGER NOT NULL CHECK (account_length >= 0),
    number_vmail_messages INTEGER NOT NULL CHECK (number_vmail_messages >= 0),
    total_day_minutes REAL NOT NULL CHECK (total_day_minutes >= 0),
    total_day_calls INTEGER NOT NULL CHECK (total_day_calls >= 0),
    total_eve_minutes REAL NOT NULL CHECK (total_eve_minutes >= 0),
    total_eve_calls INTEGER NOT NULL CHECK (total_eve_calls >= 0),
    total_night_minutes REAL NOT NULL CHECK (total_night_minutes >= 0),
    total_night_calls INTEGER NOT NULL CHECK (total_night_calls >= 0),
    total_intl_minutes REAL NOT NULL CHECK (total_intl_minutes >= 0),
    total_intl_calls INTEGER NOT NULL CHECK (total_intl_calls >= 0),
    customer_service_calls INTEGER NOT NULL CHECK (customer_service_calls >= 0),
    state TEXT NOT NULL,
    international_plan TEXT NOT NULL CHECK (international_plan IN ('yes', 'no')),
    voice_mail_plan TEXT NOT NULL CHECK (voice_mail_plan IN ('yes', 'no')),
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id) ON DELETE CASCADE,
    UNIQUE (customer_id, captured_at)
);

CREATE TABLE IF NOT EXISTS analysis_runs (
    analysis_id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    model_artifact TEXT NOT NULL,
    sklearn_version TEXT NOT NULL,
    low_risk_cutoff REAL NOT NULL CHECK (low_risk_cutoff >= 0 AND low_risk_cutoff < 1),
    high_risk_cutoff REAL NOT NULL CHECK (high_risk_cutoff > 0 AND high_risk_cutoff <= 1),
    source TEXT NOT NULL,
    horizon TEXT NOT NULL DEFAULT 'general'
        CHECK (horizon = 'general'),
    CHECK (low_risk_cutoff < high_risk_cutoff)
);

CREATE TABLE IF NOT EXISTS predictions (
    prediction_id INTEGER PRIMARY KEY AUTOINCREMENT,
    analysis_id INTEGER NOT NULL,
    snapshot_id INTEGER NOT NULL,
    risk_probability REAL NOT NULL CHECK (risk_probability >= 0 AND risk_probability <= 1),
    risk_level TEXT NOT NULL CHECK (risk_level IN ('low', 'medium', 'high')),
    FOREIGN KEY (analysis_id) REFERENCES analysis_runs(analysis_id) ON DELETE CASCADE,
    FOREIGN KEY (snapshot_id) REFERENCES customer_snapshots(snapshot_id) ON DELETE CASCADE,
    UNIQUE (analysis_id, snapshot_id)
);

CREATE INDEX IF NOT EXISTS idx_snapshots_customer_date
    ON customer_snapshots(customer_id, captured_at);
CREATE INDEX IF NOT EXISTS idx_predictions_analysis
    ON predictions(analysis_id);
CREATE INDEX IF NOT EXISTS idx_predictions_snapshot
    ON predictions(snapshot_id);
"""


def _now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(db_path: Path = DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database(
    db_path: Path = DB_PATH,
    model_path: Path = MODEL_PATH,
    sample_path: Path = SAMPLE_PATH,
) -> dict:
    """Create the four-table schema and seed it once with fictional demo records."""
    with connect(db_path) as connection:
        connection.executescript(SCHEMA)
        customer_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(customers)")
        }
        if "risk_stale" not in customer_columns:
            connection.execute(
                "ALTER TABLE customers ADD COLUMN risk_stale INTEGER NOT NULL DEFAULT 0"
            )
        existing = connection.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
        if existing:
            return {
                "database": str(db_path),
                "seeded": False,
                "customers": existing,
                "message": "La base ya contiene fichas; no se añadieron duplicados.",
            }

        if not model_path.exists():
            raise FileNotFoundError(f"No se encontró el modelo: {model_path}")
        if not sample_path.exists():
            raise FileNotFoundError(f"No se encontró la muestra: {sample_path}")

        pipeline = joblib.load(model_path)
        source = pd.read_csv(sample_path)
        missing = [field for field in FEATURES if field not in source.columns]
        if missing:
            raise ValueError(f"Faltan campos de entrada del modelo: {missing}")

        model_input = source[FEATURES].copy()
        class_values = list(pipeline.classes_)
        if 1 not in class_values:
            raise ValueError("El modelo no contiene la clase positiva 1.")
        positive_index = class_values.index(1)
        probabilities = pipeline.predict_proba(model_input)[:, positive_index]

        captured_at = _now_utc()
        analysis_cursor = connection.execute(
            """
            INSERT INTO analysis_runs
                (created_at, model_artifact, sklearn_version,
                 low_risk_cutoff, high_risk_cutoff, source, horizon)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                captured_at,
                model_path.name,
                sklearn.__version__,
                0.30,
                0.70,
                "synthetic_seed",
                "general",
            ),
        )
        analysis_id = analysis_cursor.lastrowid

        first_names = [
            "Alex", "Ainhoa", "Carmen", "Daniel", "Elena", "Hugo", "Irene",
            "Lucía", "Mario", "Nadia", "Noa", "Pablo", "Sara", "Sofía",
            "Valeria", "Yago", "Adrián", "Claudia", "Leo", "Marta",
        ]
        last_names = [
            "Demo", "Ejemplo", "Muestra", "Prueba", "Ficticio", "Simulado",
            "Modelo", "Datos", "Cliente", "Abandono", "Retención", "Servicio",
            "Teléfono", "Riesgo", "Sintético", "Alfa", "Beta", "Gamma",
            "Delta", "Omega", "Naranja", "Azul", "Violeta", "Verde", "Coral",
        ]
        phone_area_codes = [202, 303, 415, 617, 702]
        counts = {"high": 0, "medium": 0, "low": 0}

        for index, row in source.iterrows():
            sequence = index + 1
            first_name = first_names[index % len(first_names)]
            last_name = f"{last_names[(index * 7) % len(last_names)]} {sequence:04d}"
            phone = (
                f"+1-{phone_area_codes[index // 100]}-555-"
                f"{100 + index % 100:04d}"
            )
            email = f"cliente{sequence:04d}@example.com"

            customer_cursor = connection.execute(
                """
                INSERT INTO customers
                    (company_customer_number, first_name, last_name, phone,
                     email, status, churn_date, created_at)
                VALUES (?, ?, ?, ?, ?, 'active', NULL, ?)
                """,
                (f"DEMO-{sequence:04d}", first_name, last_name, phone, email, captured_at),
            )
            customer_id = customer_cursor.lastrowid

            snapshot_values = (
                customer_id,
                captured_at,
                int(row["account length"]),
                int(row["number vmail messages"]),
                float(row["total day minutes"]),
                int(row["total day calls"]),
                float(row["total eve minutes"]),
                int(row["total eve calls"]),
                float(row["total night minutes"]),
                int(row["total night calls"]),
                float(row["total intl minutes"]),
                int(row["total intl calls"]),
                int(row["customer service calls"]),
                str(row["state"]).strip().upper(),
                str(row["international plan"]).strip().lower(),
                str(row["voice mail plan"]).strip().lower(),
            )
            snapshot_cursor = connection.execute(
                """
                INSERT INTO customer_snapshots
                    (customer_id, captured_at, account_length,
                     number_vmail_messages, total_day_minutes, total_day_calls,
                     total_eve_minutes, total_eve_calls, total_night_minutes,
                     total_night_calls, total_intl_minutes, total_intl_calls,
                     customer_service_calls, state, international_plan, voice_mail_plan)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                snapshot_values,
            )
            snapshot_id = snapshot_cursor.lastrowid

            probability = float(probabilities[index])
            if probability > 0.70:
                level = "high"
            elif probability >= 0.30:
                level = "medium"
            else:
                level = "low"
            counts[level] += 1

            connection.execute(
                """
                INSERT INTO predictions
                    (analysis_id, snapshot_id, risk_probability, risk_level)
                VALUES (?, ?, ?, ?)
                """,
                (analysis_id, snapshot_id, probability, level),
            )

        return {
            "database": str(db_path),
            "seeded": True,
            "analysis_id": analysis_id,
            "customers": len(source),
            "snapshots": len(source),
            "predictions": len(source),
            "risk_distribution": counts,
        }


if __name__ == "__main__":
    print(json.dumps(initialize_database(), ensure_ascii=False, indent=2))
