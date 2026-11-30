from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import AVAILABLE_MODELS, settings
from .schemas import ChatMessage, EvaluationCreate, EvaluationRecord


def _get_conn() -> sqlite3.Connection:
    db_path = Path(settings.database_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS evaluations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                model_id TEXT NOT NULL,
                case_id INTEGER NOT NULL,
                checklist_scores TEXT NOT NULL,
                total_score INTEGER NOT NULL,
                russian_quality INTEGER NOT NULL,
                critical_errors INTEGER NOT NULL DEFAULT 0,
                avg_latency_sec REAL NOT NULL DEFAULT 0,
                dialogue_minutes REAL NOT NULL DEFAULT 0,
                comment TEXT NOT NULL DEFAULT '',
                transcript TEXT NOT NULL DEFAULT '[]',
                attached_filenames TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def _row_to_record(row: sqlite3.Row) -> EvaluationRecord:
    raw_transcript = json.loads(row["transcript"])
    return EvaluationRecord(
        id=row["id"],
        model_id=row["model_id"],
        case_id=row["case_id"],
        checklist_scores=json.loads(row["checklist_scores"]),
        total_score=row["total_score"],
        russian_quality=row["russian_quality"],
        critical_errors=row["critical_errors"],
        avg_latency_sec=row["avg_latency_sec"],
        dialogue_minutes=row["dialogue_minutes"],
        comment=row["comment"],
        transcript=[ChatMessage(**m) for m in raw_transcript],
        attached_filenames=json.loads(row["attached_filenames"]),
        created_at=row["created_at"],
    )


def save_evaluation(data: EvaluationCreate) -> EvaluationRecord:
    for score in data.checklist_scores:
        if score not in (0, 1, 2):
            raise ValueError("Каждый пункт чек-листа оценивается от 0 до 2 баллов.")
    total = sum(data.checklist_scores)
    now = datetime.now(timezone.utc).isoformat()
    with _get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO evaluations (
                model_id, case_id, checklist_scores, total_score,
                russian_quality, critical_errors, avg_latency_sec,
                dialogue_minutes, comment, transcript, attached_filenames, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data.model_id,
                data.case_id,
                json.dumps(data.checklist_scores),
                total,
                data.russian_quality,
                data.critical_errors,
                round(data.avg_latency_sec, 2),
                round(data.dialogue_minutes, 2),
                data.comment,
                json.dumps([m.model_dump() for m in data.transcript], ensure_ascii=False),
                json.dumps(data.attached_filenames, ensure_ascii=False),
                now,
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM evaluations WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
    return _row_to_record(row)


def list_evaluations(
    model_id: str | None = None,
    case_id: int | None = None,
) -> list[EvaluationRecord]:
    query = "SELECT * FROM evaluations WHERE 1=1"
    params: list[Any] = []
    if model_id:
        query += " AND model_id = ?"
        params.append(model_id)
    if case_id:
        query += " AND case_id = ?"
        params.append(case_id)
    query += " ORDER BY id DESC"

    with _get_conn() as conn:
        rows = conn.execute(query, params).fetchall()
    return [_row_to_record(r) for r in rows]


def delete_evaluation(eval_id: int) -> bool:
    with _get_conn() as conn:
        cur = conn.execute("DELETE FROM evaluations WHERE id = ?", (eval_id,))
        conn.commit()
        return cur.rowcount > 0


def build_comparison_matrix() -> dict[str, Any]:
    """Собирает сводную матрицу сравнения моделей по последним оценкам для каждого кейса."""
    records = list_evaluations()
    latest: dict[tuple[str, int], EvaluationRecord] = {}
    for rec in records:
        key = (rec.model_id, rec.case_id)
        if key not in latest:
            latest[key] = rec

    models_summary: list[dict[str, Any]] = []
    for m in AVAILABLE_MODELS:
        mid = m["id"]
        case_scores: dict[str, int | None] = {}
        completed_records: list[EvaluationRecord] = []
        for cid in range(1, 6):
            rec = latest.get((mid, cid))
            case_scores[str(cid)] = rec.total_score if rec else None
            if rec:
                completed_records.append(rec)

        total_score = sum(r.total_score for r in completed_records)
        completed_count = len(completed_records)
        avg_latency = (
            round(
                sum(r.avg_latency_sec for r in completed_records) / completed_count, 2
            )
            if completed_count
            else None
        )
        avg_dialogue_min = (
            round(
                sum(r.dialogue_minutes for r in completed_records) / completed_count, 2
            )
            if completed_count
            else None
        )
        avg_russian = (
            round(
                sum(r.russian_quality for r in completed_records) / completed_count, 2
            )
            if completed_count
            else None
        )
        total_critical_errors = sum(r.critical_errors for r in completed_records)

        case1_ok = (case_scores["1"] or 0) >= 6
        case2_ok = (case_scores["2"] or 0) >= 6
        passes_threshold = (
            completed_count == 5
            and total_score >= 38
            and case1_ok
            and case2_ok
            and total_critical_errors == 0
        )

        models_summary.append(
            {
                "model_id": mid,
                "name": m["name"],
                "provider": m["provider"],
                "params": m["params"],
                "case_scores": case_scores,
                "completed_cases": completed_count,
                "total_score": total_score,
                "max_score": 50,
                "avg_latency_sec": avg_latency,
                "avg_dialogue_minutes": avg_dialogue_min,
                "avg_russian_quality": avg_russian,
                "total_critical_errors": total_critical_errors,
                "passes_threshold": passes_threshold,
            }
        )

    ranked = sorted(
        models_summary,
        key=lambda x: (
            x["passes_threshold"],
            x["total_score"],
            -x["total_critical_errors"],
            -(x["avg_latency_sec"] or 9999),
        ),
        reverse=True,
    )
    winner = ranked[0] if ranked and ranked[0]["completed_cases"] > 0 else None
    return {
        "models": models_summary,
        "recommended_model_id": winner["model_id"] if winner else None,
        "recommended_model_name": winner["name"] if winner else None,
    }
