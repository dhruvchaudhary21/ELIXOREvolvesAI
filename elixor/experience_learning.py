from __future__ import annotations

import json
import re
import sqlite3
import uuid

from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any


class ExperienceLearningEngine:
    """
    Learns reusable lessons from previously verified experiences.

    Trust policy:
    - SUCCESS + PASS: may produce a trusted lesson.
    - FAILURE + PASS: retained as verified failure evidence.
    - Any UNVERIFIED result: never promoted to trusted knowledge.
    - Verification FAIL: never promoted to trusted knowledge.
    """

    VALID_OUTCOMES = {"SUCCESS", "FAILURE", "UNKNOWN"}
    VALID_VERIFICATION = {"PASS", "FAIL", "UNVERIFIED"}

    def __init__(
        self,
        db_path: str | Path = "elixor/data/experience_learning.db",
        knowledge_graph=None,
    ):
        self.db_path = str(db_path)
        self.knowledge_graph = knowledge_graph

        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(
                parents=True,
                exist_ok=True,
            )

        self.connection = sqlite3.connect(self.db_path)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")

        self._create_tables()

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _normalize(text: str) -> str:
        return re.sub(
            r"[^a-z0-9]+",
            " ",
            text.lower(),
        ).strip()

    @staticmethod
    def _validate_text(value: str, field: str) -> None:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{field} cannot be empty.")

    def _create_tables(self) -> None:
        with self.connection:
            self.connection.execute(
                """
                CREATE TABLE IF NOT EXISTS experiences (
                    id TEXT PRIMARY KEY,
                    problem TEXT NOT NULL,
                    attempted_solution TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    verification_status TEXT NOT NULL,
                    evidence TEXT NOT NULL DEFAULT '[]',
                    lesson TEXT,
                    mistake TEXT,
                    knowledge_fact_id TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )

            self.connection.execute(
                """
                CREATE TABLE IF NOT EXISTS lessons (
                    id TEXT PRIMARY KEY,
                    experience_id TEXT NOT NULL UNIQUE,
                    lesson TEXT NOT NULL,
                    knowledge_fact_id TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(experience_id)
                        REFERENCES experiences(id)
                        ON DELETE CASCADE
                )
                """
            )

            self.connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_experience_outcome
                ON experiences(outcome, verification_status)
                """
            )

            self.connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_experience_created
                ON experiences(created_at)
                """
            )

            self.connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_experience_mistake
                ON experiences(mistake)
                """
            )

    def _row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        result = dict(row)
        result["evidence"] = json.loads(result["evidence"])
        result["verified"] = (
            result["verification_status"] == "PASS"
        )
        result["trusted"] = (
            result["outcome"] == "SUCCESS"
            and result["verification_status"] == "PASS"
            and bool(result["lesson"])
        )
        return result

    # --------------------------------------------------
    # 1. Store an experience
    # --------------------------------------------------

    def record_experience(
        self,
        problem: str,
        attempted_solution: str,
        outcome: str,
        verification_status: str = "UNVERIFIED",
        evidence: list | None = None,
        lesson: str | None = None,
        mistake: str | None = None,
        related_fact_id: str | None = None,
    ) -> str:

        self._validate_text(problem, "Problem")
        self._validate_text(attempted_solution, "Attempted solution")

        outcome = outcome.upper()
        verification_status = verification_status.upper()

        if outcome not in self.VALID_OUTCOMES:
            raise ValueError(
                f"Outcome must be one of {self.VALID_OUTCOMES}"
            )

        if verification_status not in self.VALID_VERIFICATION:
            raise ValueError(
                f"Verification status must be one of "
                f"{self.VALID_VERIFICATION}"
            )

        if evidence is not None and not isinstance(evidence, list):
            raise TypeError("Evidence must be a list.")

        if lesson is not None and not isinstance(lesson, str):
            raise TypeError("Lesson must be a string.")

        if mistake is not None and not isinstance(mistake, str):
            raise TypeError("Mistake must be a string.")

        if related_fact_id is not None and not isinstance(
            related_fact_id, str
        ):
            raise TypeError("related_fact_id must be a string.")

        # Only verified successful experiences can create lessons.
        trusted_lesson = (
            lesson.strip()
            if (
                outcome == "SUCCESS"
                and verification_status == "PASS"
                and lesson
                and lesson.strip()
            )
            else None
        )

        if trusted_lesson and self.knowledge_graph is not None:
            if related_fact_id is not None:
                if not self.knowledge_graph.get_fact(related_fact_id):
                    raise KeyError(
                        f"Related knowledge fact not found: {related_fact_id}"
                    )

        experience_id = str(uuid.uuid4())
        timestamp = self._now()

        knowledge_fact_id = None

        with self.connection:
            self.connection.execute(
                """
                INSERT INTO experiences (
                    id,
                    problem,
                    attempted_solution,
                    outcome,
                    verification_status,
                    evidence,
                    lesson,
                    mistake,
                    knowledge_fact_id,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    experience_id,
                    problem.strip(),
                    attempted_solution.strip(),
                    outcome,
                    verification_status,
                    json.dumps(evidence or []),
                    trusted_lesson,
                    mistake.strip() if mistake else None,
                    None,
                    timestamp,
                ),
            )

        # Promote only verified successful lessons into the graph.
        if trusted_lesson and self.knowledge_graph is not None:
            graph_fact_id = self.knowledge_graph.add_fact(
                content=trusted_lesson,
                evidence=[
                    f"Verified experience: {experience_id}",
                    *(evidence or []),
                ],
                confidence=1.0,
                metadata={
                    "source": "experience_learning",
                    "experience_id": experience_id,
                },
                allow_duplicate=True,
            )

            if related_fact_id:
                self.knowledge_graph.add_relationship(
                    related_fact_id,
                    graph_fact_id,
                    "supported_by_experience",
                    metadata={
                        "experience_id": experience_id,
                    },
                )

            knowledge_fact_id = graph_fact_id

            with self.connection:
                self.connection.execute(
                    """
                    UPDATE experiences
                    SET knowledge_fact_id = ?
                    WHERE id = ?
                    """,
                    (knowledge_fact_id, experience_id),
                )

        if trusted_lesson:
            with self.connection:
                self.connection.execute(
                    """
                    INSERT INTO lessons (
                        id,
                        experience_id,
                        lesson,
                        knowledge_fact_id,
                        created_at
                    )
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        experience_id,
                        trusted_lesson,
                        knowledge_fact_id,
                        timestamp,
                    ),
                )

        return experience_id

    # --------------------------------------------------
    # 2. Retrieve experience
    # --------------------------------------------------

    def get_experience(
        self,
        experience_id: str,
    ) -> dict[str, Any] | None:

        row = self.connection.execute(
            "SELECT * FROM experiences WHERE id = ?",
            (experience_id,),
        ).fetchone()

        return self._row_to_dict(row) if row else None

    def list_experiences(
        self,
        limit: int = 100,
    ) -> list[dict[str, Any]]:

        if limit < 1:
            raise ValueError("Limit must be at least 1.")

        rows = self.connection.execute(
            """
            SELECT * FROM experiences
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

        return [self._row_to_dict(row) for row in rows]

    # --------------------------------------------------
    # 3. Extract reusable lessons
    # --------------------------------------------------

    def extract_lessons(
        self,
        limit: int = 100,
    ) -> list[dict[str, Any]]:

        if limit < 1:
            raise ValueError("Limit must be at least 1.")

        rows = self.connection.execute(
            """
            SELECT * FROM lessons
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

        return [dict(row) for row in rows]

    # --------------------------------------------------
    # 4. Retrieve similar experiences
    # --------------------------------------------------

    def retrieve_similar(
        self,
        problem: str,
        limit: int = 5,
        threshold: float = 0.20,
        trusted_only: bool = False,
    ) -> list[dict[str, Any]]:

        self._validate_text(problem, "Problem")

        if limit < 1:
            raise ValueError("Limit must be at least 1.")

        if not 0.0 <= threshold <= 1.0:
            raise ValueError("Threshold must be between 0 and 1.")

        query = self._normalize(problem)
        query_tokens = set(query.split())

        rows = self.connection.execute(
            "SELECT * FROM experiences"
        ).fetchall()

        results = []

        for row in rows:
            experience = self._row_to_dict(row)

            if trusted_only and not experience["trusted"]:
                continue

            candidate = self._normalize(experience["problem"])
            candidate_tokens = set(candidate.split())

            sequence_score = SequenceMatcher(
                None,
                query,
                candidate,
            ).ratio()

            union = query_tokens | candidate_tokens

            token_score = (
                len(query_tokens & candidate_tokens) / len(union)
                if union
                else 0.0
            )

            similarity = (
                0.5 * sequence_score
                + 0.5 * token_score
            )

            if similarity >= threshold:
                experience["similarity"] = round(
                    similarity,
                    4,
                )
                results.append(experience)

        results.sort(
            key=lambda item: (
                item["similarity"],
                item["trusted"],
            ),
            reverse=True,
        )

        return results[:limit]

    # --------------------------------------------------
    # 5. Evidence-based reliability
    # --------------------------------------------------

    def reliability_score(
        self,
        problem: str | None = None,
    ) -> dict[str, Any]:

        if problem is None:
            rows = self.connection.execute(
                """
                SELECT outcome, COUNT(*) AS count
                FROM experiences
                WHERE verification_status = 'PASS'
                  AND outcome IN ('SUCCESS', 'FAILURE')
                GROUP BY outcome
                """
            ).fetchall()

        else:
            similar = self.retrieve_similar(
                problem,
                limit=10000,
                threshold=0.20,
                trusted_only=False,
            )

            verified = [
                item for item in similar
                if (
                    item["verification_status"] == "PASS"
                    and item["outcome"] in {"SUCCESS", "FAILURE"}
                )
            ]

            success_count = sum(
                item["outcome"] == "SUCCESS"
                for item in verified
            )

            failure_count = sum(
                item["outcome"] == "FAILURE"
                for item in verified
            )

            total = success_count + failure_count

            # Laplace smoothing prevents a single success from
            # producing a misleading 100% reliability score.
            score = (
                (success_count + 1) / (total + 2)
                if total
                else 0.0
            )

            return {
                "successes": success_count,
                "failures": failure_count,
                "verified_total": total,
                "reliability": round(score, 4),
                "percentage": round(score * 100, 2),
                "method": "Laplace-smoothed verified success rate",
            }

        counts = {
            row["outcome"]: row["count"]
            for row in rows
        }

        successes = counts.get("SUCCESS", 0)
        failures = counts.get("FAILURE", 0)
        total = successes + failures

        score = (
            (successes + 1) / (total + 2)
            if total
            else 0.0
        )

        return {
            "successes": successes,
            "failures": failures,
            "verified_total": total,
            "reliability": round(score, 4),
            "percentage": round(score * 100, 2),
            "method": "Laplace-smoothed verified success rate",
        }

    # --------------------------------------------------
    # 6. Identify recurring mistakes
    # --------------------------------------------------

    def recurring_mistakes(
        self,
        minimum_occurrences: int = 2,
    ) -> list[dict[str, Any]]:

        if minimum_occurrences < 1:
            raise ValueError(
                "minimum_occurrences must be at least 1."
            )

        rows = self.connection.execute(
            """
            SELECT mistake, COUNT(*) AS occurrences
            FROM experiences
            WHERE mistake IS NOT NULL
              AND TRIM(mistake) != ''
            GROUP BY LOWER(TRIM(mistake))
            HAVING COUNT(*) >= ?
            ORDER BY occurrences DESC
            """,
            (minimum_occurrences,),
        ).fetchall()

        return [
            {
                "mistake": row["mistake"],
                "occurrences": row["occurrences"],
            }
            for row in rows
        ]

    # --------------------------------------------------
    # 7. Trusted lessons for a new problem
    # --------------------------------------------------

    def recommend_lessons(
        self,
        problem: str,
        limit: int = 5,
    ) -> list[dict[str, Any]]:

        experiences = self.retrieve_similar(
            problem=problem,
            limit=limit,
            threshold=0.20,
            trusted_only=True,
        )

        recommendations = []

        for experience in experiences:
            recommendations.append(
                {
                    "experience_id": experience["id"],
                    "previous_problem": experience["problem"],
                    "previous_solution": experience[
                        "attempted_solution"
                    ],
                    "verified_lesson": experience["lesson"],
                    "evidence": experience["evidence"],
                    "similarity": experience["similarity"],
                    "knowledge_fact_id": experience[
                        "knowledge_fact_id"
                    ],
                }
            )

        return recommendations

    # --------------------------------------------------
    # 8. Statistics
    # --------------------------------------------------

    def statistics(self) -> dict[str, int]:

        total = self.connection.execute(
            "SELECT COUNT(*) FROM experiences"
        ).fetchone()[0]

        trusted = self.connection.execute(
            """
            SELECT COUNT(*) FROM experiences
            WHERE outcome = 'SUCCESS'
              AND verification_status = 'PASS'
              AND lesson IS NOT NULL
            """
        ).fetchone()[0]

        unverified = self.connection.execute(
            """
            SELECT COUNT(*) FROM experiences
            WHERE verification_status = 'UNVERIFIED'
            """
        ).fetchone()[0]

        failed = self.connection.execute(
            """
            SELECT COUNT(*) FROM experiences
            WHERE outcome = 'FAILURE'
            """
        ).fetchone()[0]

        return {
            "total_experiences": total,
            "trusted_lessons": trusted,
            "unverified_experiences": unverified,
            "failed_experiences": failed,
        }

    # --------------------------------------------------
    # 9. Cleanup
    # --------------------------------------------------

    def close(self) -> None:
        self.connection.close()