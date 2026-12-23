"""
Knowledge storage system for ELIXOREvolvesAI.
"""

import json
import sqlite3

from pathlib import Path
from typing import Any


class KnowledgeStore:
    """
    Stores and retrieves structured knowledge using SQLite.
    """

    def __init__(self, db_path: str | Path):

        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        self._initialize()

    def _connect(self):

        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row

        return connection

    def _initialize(self):

        try:

            with self._connect() as conn:

                conn.execute("""
                    CREATE TABLE IF NOT EXISTS knowledge (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        key TEXT NOT NULL UNIQUE,
                        value_json TEXT NOT NULL,
                        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                        updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                    )
                """)

        except sqlite3.Error as error:

            raise RuntimeError(
                f"Database initialization failed: {error}"
            ) from error

    def add(
        self,
        key: str,
        value: Any,
        overwrite: bool = True
    ) -> int:
        """
        Add knowledge or update an existing record.
        """

        if not isinstance(key, str) or not key.strip():
            raise ValueError("Knowledge key cannot be empty.")

        try:
            serialized = json.dumps(
                value,
                ensure_ascii=False
            )

        except (TypeError, ValueError) as error:

            raise ValueError(
                "Knowledge value must be JSON serializable."
            ) from error

        try:

            with self._connect() as conn:

                if overwrite:

                    conn.execute("""
                        INSERT INTO knowledge (key, value_json)
                        VALUES (?, ?)

                        ON CONFLICT(key)
                        DO UPDATE SET
                            value_json = excluded.value_json,
                            updated_at = CURRENT_TIMESTAMP
                    """, (key.strip(), serialized))

                else:

                    conn.execute("""
                        INSERT INTO knowledge (key, value_json)
                        VALUES (?, ?)
                    """, (key.strip(), serialized))

                row = conn.execute(
                    "SELECT id FROM knowledge WHERE key = ?",
                    (key.strip(),)
                ).fetchone()

                return int(row["id"])

        except sqlite3.IntegrityError as error:

            raise ValueError(
                f"Knowledge already exists: {key}"
            ) from error

        except sqlite3.Error as error:

            raise RuntimeError(
                f"Knowledge storage failed: {error}"
            ) from error

    def get(self, key: str) -> Any | None:
        """
        Retrieve knowledge using its key.
        """

        try:

            with self._connect() as conn:

                row = conn.execute("""
                    SELECT value_json
                    FROM knowledge
                    WHERE key = ?
                """, (key,)).fetchone()

            if row is None:
                return None

            return json.loads(row["value_json"])

        except (sqlite3.Error, json.JSONDecodeError) as error:

            raise RuntimeError(
                f"Knowledge retrieval failed: {error}"
            ) from error

    def list_all(self) -> list[dict[str, Any]]:
        """
        Return all stored knowledge.
        """

        try:

            with self._connect() as conn:

                rows = conn.execute("""
                    SELECT key, value_json, created_at, updated_at
                    FROM knowledge
                    ORDER BY key
                """).fetchall()

            return [
                {
                    "key": row["key"],
                    "value": json.loads(row["value_json"]),
                    "created_at": row["created_at"],
                    "updated_at": row["updated_at"]
                }
                for row in rows
            ]

        except (sqlite3.Error, json.JSONDecodeError) as error:

            raise RuntimeError(
                f"Knowledge listing failed: {error}"
            ) from error

    def export_json(self, destination: str | Path) -> Path:
        """
        Export knowledge records into a JSON file.
        """

        destination = Path(destination)

        destination.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        destination.write_text(
            json.dumps(
                self.list_all(),
                indent=4,
                ensure_ascii=False
            ),
            encoding="utf-8"
        )

        return destination

    def import_json(
        self,
        source: str | Path,
        overwrite: bool = True
    ) -> int:
        """
        Import knowledge records from a JSON backup.
        """

        source = Path(source)

        try:

            records = json.loads(
                source.read_text(encoding="utf-8")
            )

        except (OSError, json.JSONDecodeError) as error:

            raise ValueError(
                f"Invalid JSON import: {error}"
            ) from error

        if not isinstance(records, list):
            raise ValueError("JSON import must contain a list.")

        count = 0

        for record in records:

            if (
                not isinstance(record, dict)
                or "key" not in record
                or "value" not in record
            ):
                raise ValueError(
                    "Every record needs key and value."
                )

            self.add(
                record["key"],
                record["value"],
                overwrite=overwrite
            )

            count += 1

        return count