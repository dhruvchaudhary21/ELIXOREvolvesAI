"""
Experience management system.
"""

import json
import sqlite3

from pathlib import Path
from typing import Any


class ExperienceManager:
    """
    Records and retrieves previous system experiences.
    """

    def __init__(self, db_path: str | Path):

        self.db_path = Path(db_path)

        self.db_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        with sqlite3.connect(self.db_path) as conn:

            conn.execute("""
                CREATE TABLE IF NOT EXISTS experiences (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    description TEXT NOT NULL,
                    outcome_json TEXT NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

    def record(
        self,
        description: str,
        outcome: Any
    ) -> int:
        """
        Record a new experience.
        """

        if not isinstance(description, str) or not description.strip():
            raise ValueError("Description cannot be empty.")

        try:

            serialized = json.dumps(
                outcome,
                ensure_ascii=False
            )

        except (TypeError, ValueError) as error:

            raise ValueError(
                "Outcome must be JSON serializable."
            ) from error

        try:

            with sqlite3.connect(self.db_path) as conn:

                cursor = conn.execute("""
                    INSERT INTO experiences (
                        description,
                        outcome_json
                    )
                    VALUES (?, ?)
                """, (
                    description.strip(),
                    serialized
                ))

                return int(cursor.lastrowid)

        except sqlite3.Error as error:

            raise RuntimeError(
                f"Experience recording failed: {error}"
            ) from error

    def recent(self, limit: int = 20) -> list[dict[str, Any]]:
        """
        Retrieve the most recent experiences.
        """

        if limit < 1:
            raise ValueError("Limit must be at least 1.")

        try:

            with sqlite3.connect(self.db_path) as conn:

                conn.row_factory = sqlite3.Row

                rows = conn.execute("""
                    SELECT *
                    FROM experiences
                    ORDER BY id DESC
                    LIMIT ?
                """, (limit,)).fetchall()

            return [
                {
                    "id": row["id"],
                    "description": row["description"],
                    "outcome": json.loads(row["outcome_json"]),
                    "created_at": row["created_at"]
                }
                for row in rows
            ]

        except (sqlite3.Error, json.JSONDecodeError) as error:

            raise RuntimeError(
                f"Experience retrieval failed: {error}"
            ) from error