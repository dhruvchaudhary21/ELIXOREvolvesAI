"""
Execution logging system.
"""

import json
import sqlite3

from pathlib import Path
from typing import Any


class ExecutionLogger:
    """
    Maintains structured execution history.
    """

    def __init__(self, db_path: str | Path):

        self.db_path = Path(db_path)

        self.db_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        with sqlite3.connect(self.db_path) as conn:

            conn.execute("""
                CREATE TABLE IF NOT EXISTS execution_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

    def log(
        self,
        event: str,
        details: Any = None
    ) -> int:
        """
        Save an execution event.
        """

        if not isinstance(event, str) or not event.strip():
            raise ValueError("Event cannot be empty.")

        try:

            serialized = json.dumps(
                details if details is not None else {},
                ensure_ascii=False
            )

        except (TypeError, ValueError) as error:

            raise ValueError(
                "Log details must be JSON serializable."
            ) from error

        try:

            with sqlite3.connect(self.db_path) as conn:

                cursor = conn.execute("""
                    INSERT INTO execution_logs (
                        event,
                        details_json
                    )
                    VALUES (?, ?)
                """, (
                    event.strip(),
                    serialized
                ))

                return int(cursor.lastrowid)

        except sqlite3.Error as error:

            raise RuntimeError(
                f"Logging failed: {error}"
            ) from error

    def recent(self, limit: int = 50) -> list[dict[str, Any]]:
        """
        Retrieve recent execution events.
        """

        if limit < 1:
            raise ValueError("Limit must be at least 1.")

        try:

            with sqlite3.connect(self.db_path) as conn:

                conn.row_factory = sqlite3.Row

                rows = conn.execute("""
                    SELECT *
                    FROM execution_logs
                    ORDER BY id DESC
                    LIMIT ?
                """, (limit,)).fetchall()

            return [
                {
                    "id": row["id"],
                    "event": row["event"],
                    "details": json.loads(row["details_json"]),
                    "created_at": row["created_at"]
                }
                for row in rows
            ]

        except (sqlite3.Error, json.JSONDecodeError) as error:

            raise RuntimeError(
                f"Log retrieval failed: {error}"
            ) from error