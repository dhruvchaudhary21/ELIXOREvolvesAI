import json
import sqlite3

from pathlib import Path
from datetime import datetime, timezone


class ContradictionReportStore:

    def __init__(
        self,
        db_path="elixor/data/contradiction_reports.db",
    ):
        self.db_path = str(db_path)

        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(
                parents=True,
                exist_ok=True,
            )

        self.connection = sqlite3.connect(self.db_path)
        self.connection.row_factory = sqlite3.Row

        with self.connection:
            self.connection.execute("""
                CREATE TABLE IF NOT EXISTS contradiction_reports (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    report_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open'
                )
            """)

    def save(self, report: dict) -> int:
        timestamp = datetime.now(timezone.utc).isoformat()

        with self.connection:
            cursor = self.connection.execute(
                """
                INSERT INTO contradiction_reports (
                    report_json, created_at, status
                )
                VALUES (?, ?, ?)
                """,
                (
                    json.dumps(report),
                    timestamp,
                    "open",
                ),
            )

        return cursor.lastrowid

    def get(self, report_id: int):
        row = self.connection.execute(
            """
            SELECT * FROM contradiction_reports
            WHERE id = ?
            """,
            (report_id,),
        ).fetchone()

        if row is None:
            return None

        return {
            "id": row["id"],
            "report": json.loads(row["report_json"]),
            "created_at": row["created_at"],
            "status": row["status"],
        }

    def list_all(self):
        rows = self.connection.execute(
            """
            SELECT * FROM contradiction_reports
            ORDER BY id DESC
            """
        ).fetchall()

        return [
            {
                "id": row["id"],
                "report": json.loads(row["report_json"]),
                "created_at": row["created_at"],
                "status": row["status"],
            }
            for row in rows
        ]

    def update_status(self, report_id: int, status: str) -> bool:
        if status not in {"open", "reviewed", "resolved", "dismissed"}:
            raise ValueError("Invalid report status.")

        with self.connection:
            cursor = self.connection.execute(
                """
                UPDATE contradiction_reports
                SET status = ?
                WHERE id = ?
                """,
                (status, report_id),
            )

        return cursor.rowcount > 0

    def close(self):
        self.connection.close()