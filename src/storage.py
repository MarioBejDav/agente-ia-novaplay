"""Local SQLite persistence for NovaPlay support operations."""
from __future__ import annotations

import csv
import re
import sqlite3
from contextlib import contextmanager
from collections.abc import Generator
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "output"
DB_PATH = OUTPUT / "novaplay.sqlite3"
LEGACY_CSV = OUTPUT / "incidencias.csv"
LEGACY_DRAFTS = OUTPUT / "borradores"

STATUSES = ("Pendiente", "En revisión", "Respondido", "Cerrado")
PRIORITIES = ("Baja", "Normal", "Alta")


@contextmanager
def _connection() -> Generator[sqlite3.Connection, None, None]:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 10000")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def _fecha_actual() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _estado_legacy(estado: str) -> str:
    texto = estado.casefold()
    if "cerrad" in texto:
        return "Cerrado"
    if "respond" in texto:
        return "Respondido"
    if "revisi" in texto and "pendiente" not in texto:
        return "En revisión"
    return "Pendiente"


def _importar_legacy(connection: sqlite3.Connection) -> None:
    connection.execute(
        "CREATE TABLE IF NOT EXISTS migrations "
        "(name TEXT PRIMARY KEY, completed_at TEXT NOT NULL)"
    )
    ya_importado = connection.execute(
        "SELECT 1 FROM migrations WHERE name = 'legacy_files'"
    ).fetchone()
    if ya_importado:
        return

    if LEGACY_CSV.exists():
        with LEGACY_CSV.open(encoding="utf-8", newline="") as file:
            for row in csv.DictReader(file):
                incident_id = (row.get("id") or "").strip()
                if not re.fullmatch(r"INC-\d{4,}", incident_id):
                    continue
                priority = (row.get("prioridad") or "Normal").capitalize()
                if priority not in PRIORITIES:
                    priority = "Normal"
                reviewed = (row.get("requiere_revision_humana") or "").casefold()
                connection.execute(
                    """
                    INSERT OR IGNORE INTO incidents
                    (id, created_at, order_id, email, category, summary, priority,
                     human_review_required, status, assigned_to, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '', ?)
                    """,
                    (
                        incident_id,
                        row.get("fecha") or _fecha_actual(),
                        row.get("pedido") or "",
                        row.get("email") or "",
                        row.get("tipo") or "otro",
                        row.get("resumen") or "",
                        priority,
                        int(reviewed in {"sí", "si", "true", "1"}),
                        _estado_legacy(row.get("estado") or ""),
                        _fecha_actual(),
                    ),
                )

    if LEGACY_DRAFTS.exists():
        for draft_path in LEGACY_DRAFTS.glob("INC-*.md"):
            text = draft_path.read_text(encoding="utf-8")
            incident_match = re.search(
                r"^\*\*Incidencia:\*\* (INC-\d{4,})$", text, re.MULTILINE
            )
            subject_match = re.search(
                r"^\*\*Asunto:\*\* (.*)$", text, re.MULTILINE
            )
            email_match = re.search(r"^\*\*Para:\*\* (.*)$", text, re.MULTILINE)
            incident_id = (
                incident_match.group(1) if incident_match else draft_path.stem
            )
            if not re.fullmatch(r"INC-\d{4,}", incident_id):
                continue
            if not connection.execute(
                "SELECT 1 FROM incidents WHERE id = ?", (incident_id,)
            ).fetchone():
                connection.execute(
                    """
                    INSERT INTO incidents
                    (id, created_at, order_id, email, category, summary, priority,
                     human_review_required, status, assigned_to, updated_at)
                    VALUES (?, ?, '', ?, 'otro', 'Caso migrado desde un borrador existente',
                            'Normal', 1, 'Pendiente', '', ?)
                    """,
                    (
                        incident_id,
                        _fecha_actual(),
                        email_match.group(1).strip() if email_match else "",
                        _fecha_actual(),
                    ),
                )
            body = (
                text[subject_match.end() :].lstrip("\r\n")
                if subject_match
                else text
            )
            connection.execute(
                """
                INSERT OR IGNORE INTO drafts
                (incident_id, subject, body, updated_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    incident_id,
                    subject_match.group(1) if subject_match else "Borrador migrado",
                    body,
                    _fecha_actual(),
                ),
            )

    connection.execute(
        "INSERT INTO migrations (name, completed_at) VALUES ('legacy_files', ?)",
        (_fecha_actual(),),
    )


def init_db() -> None:
    with _connection() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS incidents (
                id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                order_id TEXT NOT NULL,
                email TEXT NOT NULL,
                category TEXT NOT NULL,
                summary TEXT NOT NULL,
                priority TEXT NOT NULL,
                human_review_required INTEGER NOT NULL,
                status TEXT NOT NULL,
                assigned_to TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS incidents_status_created
                ON incidents(status, created_at);
            CREATE INDEX IF NOT EXISTS incidents_order_id
                ON incidents(order_id);
            CREATE TABLE IF NOT EXISTS drafts (
                incident_id TEXT PRIMARY KEY REFERENCES incidents(id),
                subject TEXT NOT NULL,
                body TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS chat_metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                latency_ms REAL NOT NULL,
                succeeded INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS chat_responses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                session_id TEXT NOT NULL,
                response TEXT NOT NULL,
                rating TEXT CHECK (rating IN ('Útil', 'No útil') OR rating IS NULL)
            );
            CREATE INDEX IF NOT EXISTS chat_responses_session
                ON chat_responses(session_id, id);
            CREATE TABLE IF NOT EXISTS feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                rating TEXT NOT NULL CHECK (rating IN ('Útil', 'No útil'))
            );
            """
        )
        _importar_legacy(connection)


def create_incident(
    order_id: str,
    email: str,
    category: str,
    summary: str,
    priority: str,
    human_review_required: bool,
) -> str:
    init_db()
    with _connection() as connection:
        connection.execute("BEGIN IMMEDIATE")
        existing_ids = connection.execute(
            "SELECT id FROM incidents WHERE id GLOB 'INC-[0-9]*'"
        ).fetchall()
        next_number = max(
            (int(row["id"].split("-")[1]) for row in existing_ids), default=0
        ) + 1
        incident_id = f"INC-{next_number:04d}"
        now = _fecha_actual()
        connection.execute(
            """
            INSERT INTO incidents
            (id, created_at, order_id, email, category, summary, priority,
             human_review_required, status, assigned_to, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Pendiente', '', ?)
            """,
            (
                incident_id,
                now,
                order_id,
                email,
                category,
                summary,
                priority,
                int(human_review_required),
                now,
            ),
        )
    return incident_id


def get_incident(incident_id: str) -> dict | None:
    init_db()
    with _connection() as connection:
        row = connection.execute(
            "SELECT * FROM incidents WHERE id = ?", (incident_id,)
        ).fetchone()
    return dict(row) if row else None


def save_draft(incident_id: str, subject: str, body: str) -> None:
    incident = get_incident(incident_id)
    if not incident:
        raise ValueError(f"No existe la incidencia {incident_id}.")
    if not incident["human_review_required"]:
        raise ValueError("Solo se pueden crear borradores para revisión humana.")
    if not incident["email"]:
        raise ValueError("La incidencia no tiene correo de respuesta.")
    with _connection() as connection:
        connection.execute(
            """
            INSERT INTO drafts (incident_id, subject, body, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(incident_id) DO UPDATE SET
                subject = excluded.subject,
                body = excluded.body,
                updated_at = excluded.updated_at
            """,
            (incident_id, subject, body, _fecha_actual()),
        )


def list_incidents(
    status: str = "Todos",
    category: str = "Todos",
    priority: str = "Todas",
    search: str = "",
    date_from: str | None = None,
    date_to: str | None = None,
) -> list[dict]:
    init_db()
    clauses = []
    values: list[str] = []
    if status != "Todos":
        clauses.append("status = ?")
        values.append(status)
    if category != "Todos":
        clauses.append("category = ?")
        values.append(category)
    if priority != "Todas":
        clauses.append("priority = ?")
        values.append(priority)
    if search.strip():
        clauses.append(
            "(id LIKE ? OR order_id LIKE ? OR email LIKE ? OR summary LIKE ?)"
        )
        values.extend([f"%{search.strip()}%"] * 4)
    if date_from:
        date.fromisoformat(date_from)
        clauses.append("substr(created_at, 1, 10) >= ?")
        values.append(date_from)
    if date_to:
        date.fromisoformat(date_to)
        clauses.append("substr(created_at, 1, 10) <= ?")
        values.append(date_to)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with _connection() as connection:
        rows = connection.execute(
            f"SELECT * FROM incidents {where} ORDER BY created_at DESC LIMIT 500",
            values,
        ).fetchall()
    return [dict(row) for row in rows]


def list_review_drafts() -> list[dict]:
    init_db()
    with _connection() as connection:
        rows = connection.execute(
            """
            SELECT i.id, i.email, i.order_id, i.category, i.priority, i.status,
                   d.subject, d.body, d.updated_at
            FROM incidents i JOIN drafts d ON d.incident_id = i.id
            ORDER BY d.updated_at DESC
            """
        ).fetchall()
    return [dict(row) for row in rows]


def update_incident_status(
    incident_id: str, status: str, assigned_to: str = ""
) -> None:
    if status not in STATUSES:
        raise ValueError("Estado de incidencia no válido.")
    init_db()
    with _connection() as connection:
        cursor = connection.execute(
            """
            UPDATE incidents SET status = ?, assigned_to = ?, updated_at = ?
            WHERE id = ?
            """,
            (status, assigned_to, _fecha_actual(), incident_id),
        )
        if cursor.rowcount == 0:
            raise ValueError(f"No existe la incidencia {incident_id}.")


def record_chat_metric(latency_ms: float, succeeded: bool) -> None:
    init_db()
    with _connection() as connection:
        connection.execute(
            "INSERT INTO chat_metrics (created_at, latency_ms, succeeded) "
            "VALUES (?, ?, ?)",
            (_fecha_actual(), latency_ms, int(succeeded)),
        )


def record_chat_response(response: str, session_id: str) -> None:
    if not response.strip():
        raise ValueError("La respuesta de Nova no puede estar vacía.")
    if not session_id:
        raise ValueError("La sesión de chat es obligatoria.")
    init_db()
    with _connection() as connection:
        connection.execute(
            """
            INSERT INTO chat_responses (created_at, session_id, response)
            VALUES (?, ?, ?)
            """,
            (_fecha_actual(), session_id, response),
        )


def record_chat_feedback(session_id: str, rating: str) -> bool:
    if rating not in {"Útil", "No útil"}:
        raise ValueError("La valoración debe ser Útil o No útil.")
    init_db()
    with _connection() as connection:
        row = connection.execute(
            """
            SELECT id FROM chat_responses
            WHERE session_id = ?
            ORDER BY id DESC LIMIT 1
            """,
            (session_id,),
        ).fetchone()
        if row is None:
            return False
        connection.execute(
            "UPDATE chat_responses SET rating = ? WHERE id = ?",
            (rating, row["id"]),
        )
    return True


def list_chat_responses(limit: int = 100) -> list[dict]:
    if limit < 1:
        raise ValueError("El límite debe ser mayor que cero.")
    init_db()
    with _connection() as connection:
        rows = connection.execute(
            """
            SELECT id, created_at, response, rating
            FROM chat_responses
            ORDER BY id DESC LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]


def record_feedback(rating: str) -> None:
    if rating not in {"Útil", "No útil"}:
        raise ValueError("La valoración debe ser Útil o No útil.")
    init_db()
    with _connection() as connection:
        connection.execute(
            "INSERT INTO feedback (created_at, rating) VALUES (?, ?)",
            (_fecha_actual(), rating),
        )


def dashboard_metrics() -> dict[str, int | float]:
    init_db()
    with _connection() as connection:
        incidents = connection.execute(
            "SELECT status, COUNT(*) AS count FROM incidents GROUP BY status"
        ).fetchall()
        chats = connection.execute(
            """
            SELECT COUNT(*) AS total,
                   COALESCE(AVG(latency_ms), 0) AS average_latency,
                   COALESCE(SUM(CASE WHEN succeeded = 0 THEN 1 ELSE 0 END), 0) AS errors
            FROM chat_metrics
            """
        ).fetchone()
        ratings = connection.execute(
            """
            SELECT rating, COUNT(*) AS count
            FROM (
                SELECT rating FROM feedback
                UNION ALL
                SELECT rating FROM chat_responses WHERE rating IS NOT NULL
            )
            GROUP BY rating
            """
        ).fetchall()
    counts = {row["status"]: row["count"] for row in incidents}
    votes = {row["rating"]: row["count"] for row in ratings}
    return {
        "total_incidents": sum(counts.values()),
        "pending_incidents": counts.get("Pendiente", 0)
        + counts.get("En revisión", 0),
        "closed_incidents": counts.get("Cerrado", 0),
        "chat_turns": chats["total"],
        "average_latency_ms": round(chats["average_latency"]),
        "chat_errors": chats["errors"],
        "positive_feedback": votes.get("Útil", 0),
        "negative_feedback": votes.get("No útil", 0),
    }
