"""SQLite verification helper executing SQL consistency checks."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Tuple

SQL_CHECKS_PATH = Path(__file__).resolve().parent.parent / "sql" / "data_consistency_checks.sql"


def query_all(db_path: str, sql: str, params: Tuple[Any, ...] = ()) -> List[Dict[str, Any]]:
    conn = sqlite3.connect(db_path, timeout=30.0)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def query_one(db_path: str, sql: str, params: Tuple[Any, ...] = ()) -> Optional[Dict[str, Any]]:
    rows = query_all(db_path, sql, params)
    return rows[0] if rows else None


def load_consistency_checks(sql_file: Path = SQL_CHECKS_PATH) -> List[Tuple[str, str]]:
    """Parse named SQL check blocks from sql/data_consistency_checks.sql."""
    text = sql_file.read_text(encoding="utf-8")
    pattern = re.compile(r"--\s*\[(CHECK-\d+)\]\s*(.+)")
    blocks: List[Tuple[str, str]] = []
    current_name: str | None = None
    current_lines: List[str] = []

    for line in text.splitlines():
        m = pattern.match(line.strip())
        if m:
            if current_name and current_lines:
                sql = "\n".join(current_lines).strip().rstrip(";")
                if sql:
                    blocks.append((current_name, sql))
            current_name = f"{m.group(1)}: {m.group(2).strip()}"
            current_lines = []
        elif current_name is not None:
            if not line.strip().startswith("--"):
                current_lines.append(line)

    if current_name and current_lines:
        sql = "\n".join(current_lines).strip().rstrip(";")
        if sql:
            blocks.append((current_name, sql))

    return blocks


def run_all_consistency_checks(db_path: str) -> Dict[str, List[Dict[str, Any]]]:
    """Execute all 6 consistency queries and return {check_name: anomaly_rows}."""
    results: Dict[str, List[Dict[str, Any]]] = {}
    for name, sql in load_consistency_checks():
        results[name] = query_all(db_path, sql)
    return results
