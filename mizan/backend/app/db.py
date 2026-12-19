"""SQLite access. Parameterised SQL only."""
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from app import config

FLAG_ACTIONS = ("recheck", "escalate")


def connect(path: Path | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(path or config.DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(path: Path | None = None) -> None:
    with connect(path) as conn:
        conn.executescript(config.SCHEMA_PATH.read_text())


def create_run(run_id: str, seed: int, mode: str, ablations: list[str]) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO runs (run_id, seed, mode, ablations, created_at) VALUES (?, ?, ?, ?, ?)",
            (run_id, seed, mode, json.dumps(ablations), datetime.now(timezone.utc).isoformat()),
        )


def finish_run(run_id: str, status: str, llm_calls: int) -> None:
    with connect() as conn:
        conn.execute("UPDATE runs SET status = ?, llm_calls = ? WHERE run_id = ?",
                     (status, llm_calls, run_id))


def save_decision(run_id: str, week: int, d: dict) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO decisions (run_id, week, wc_id, action, cause, confidence, evidence, "
            "reasoning, decided_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (run_id, week, d["wc_id"], d["action"], d["cause"], float(d["confidence"]),
             json.dumps(d.get("evidence", {})), d.get("reasoning", ""), d["decided_by"]),
        )


def save_report(run_id: str, week: int, wc_id: str, report_en: str, report_ur: str) -> None:
    with connect() as conn:
        conn.execute("INSERT INTO reports VALUES (?, ?, ?, ?, ?)",
                     (run_id, week, wc_id, report_en, report_ur))


def save_weekly(run_id: str, week: int, fairness: float | None) -> None:
    with connect() as conn:
        conn.execute("INSERT INTO weekly VALUES (?, ?, ?)", (run_id, week, fairness))


def save_results(run_id: str, results: dict) -> None:
    with connect() as conn:
        conn.execute("INSERT OR REPLACE INTO results VALUES (?, ?)", (run_id, json.dumps(results)))


def _rows(sql: str, params: tuple) -> list[dict]:
    with connect() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


def get_run(run_id: str) -> dict | None:
    rows = _rows("SELECT * FROM runs WHERE run_id = ?", (run_id,))
    return rows[0] if rows else None


def get_decisions(run_id: str) -> list[dict]:
    rows = _rows("SELECT * FROM decisions WHERE run_id = ? ORDER BY week, wc_id", (run_id,))
    for r in rows:
        r["evidence"] = json.loads(r["evidence"])
    return rows


def get_reports(run_id: str) -> list[dict]:
    return _rows("SELECT * FROM reports WHERE run_id = ? ORDER BY week, wc_id", (run_id,))


def get_weekly(run_id: str) -> list[dict]:
    return _rows("SELECT * FROM weekly WHERE run_id = ? ORDER BY week", (run_id,))


def get_history(run_id: str, wc_id: str, before_week: int) -> dict:
    rows = _rows(
        "SELECT week, action, confidence FROM decisions "
        "WHERE run_id = ? AND wc_id = ? AND week < ? ORDER BY week",
        (run_id, wc_id, before_week),
    )
    streak = 0
    for r in reversed(rows):
        if r["action"] not in FLAG_ACTIONS:
            break
        streak += 1
    return {
        "past_actions": rows,
        "last_action": rows[-1]["action"] if rows else None,
        "consecutive_flags": streak,
    }
