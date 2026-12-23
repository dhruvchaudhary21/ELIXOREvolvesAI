from __future__ import annotations

import json
import re
import sqlite3
import uuid

from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

import networkx as nx


class DuplicateFactError(ValueError):
    """Raised when an almost-identical fact already exists."""


class KnowledgeGraph:
    """
    Persistent knowledge graph for ELIXOREvolvesAI.

    Facts are represented as graph nodes.
    Relationships are represented as directed graph edges.
    SQLite is the persistent source of truth.
    """

    def __init__(
        self,
        db_path: str | Path = "elixor/data/knowledge_graph.db",
        duplicate_threshold: float = 0.92,
    ):
        self.db_path = str(db_path)
        self.duplicate_threshold = duplicate_threshold

        if not 0.0 <= duplicate_threshold <= 1.0:
            raise ValueError("duplicate_threshold must be between 0 and 1.")

        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

        self.graph = nx.MultiDiGraph()

        self.connection = sqlite3.connect(self.db_path)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")

        self._create_tables()
        self._load_graph()

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _normalize(text: str) -> str:
        return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()

    def _create_tables(self) -> None:
        with self.connection:
            self.connection.execute(
                """
                CREATE TABLE IF NOT EXISTS facts (
                    id TEXT PRIMARY KEY,
                    content TEXT NOT NULL,
                    evidence TEXT NOT NULL DEFAULT '[]',
                    confidence REAL NOT NULL,
                    metadata TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )

            self.connection.execute(
                """
                CREATE TABLE IF NOT EXISTS relationships (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_id TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    relation TEXT NOT NULL,
                    metadata TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    UNIQUE(source_id, target_id, relation),
                    FOREIGN KEY(source_id) REFERENCES facts(id)
                        ON DELETE CASCADE,
                    FOREIGN KEY(target_id) REFERENCES facts(id)
                        ON DELETE CASCADE
                )
                """
            )

            self.connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_facts_content ON facts(content)"
            )

            self.connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_relationship_source
                ON relationships(source_id)
                """
            )

            self.connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_relationship_target
                ON relationships(target_id)
                """
            )

    def _load_graph(self) -> None:
        """Load all facts and relationships from SQLite into NetworkX."""

        self.graph.clear()

        facts = self.connection.execute(
            "SELECT * FROM facts"
        ).fetchall()

        for row in facts:
            self.graph.add_node(
                row["id"],
                content=row["content"],
                evidence=json.loads(row["evidence"]),
                confidence=row["confidence"],
                metadata=json.loads(row["metadata"]),
                created_at=row["created_at"],
                updated_at=row["updated_at"],
            )

        relationships = self.connection.execute(
            "SELECT * FROM relationships"
        ).fetchall()

        for row in relationships:
            self.graph.add_edge(
                row["source_id"],
                row["target_id"],
                key=row["relation"],
                relation=row["relation"],
                metadata=json.loads(row["metadata"]),
                created_at=row["created_at"],
            )

    def _validate_confidence(self, confidence: float) -> None:
        if not isinstance(confidence, (int, float)):
            raise TypeError("Confidence must be a number.")

        if not 0.0 <= confidence <= 1.0:
            raise ValueError("Confidence must be between 0 and 1.")

    def _validate_content(self, content: str) -> None:
        if not isinstance(content, str) or not content.strip():
            raise ValueError("Fact content cannot be empty.")

    def _fact_from_row(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "content": row["content"],
            "evidence": json.loads(row["evidence"]),
            "confidence": row["confidence"],
            "metadata": json.loads(row["metadata"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    # --------------------------------------------------
    # 1. Duplicate detection
    # --------------------------------------------------

    def find_duplicates(
        self,
        content: str,
        threshold: float | None = None,
    ) -> list[dict[str, Any]]:
        self._validate_content(content)

        threshold = (
            self.duplicate_threshold if threshold is None else threshold
        )

        if not 0.0 <= threshold <= 1.0:
            raise ValueError("threshold must be between 0 and 1.")

        normalized = self._normalize(content)
        results = []

        rows = self.connection.execute(
            "SELECT * FROM facts"
        ).fetchall()

        for row in rows:
            existing = self._normalize(row["content"])

            if not normalized or not existing:
                continue

            similarity = SequenceMatcher(
                None, normalized, existing
            ).ratio()

            if similarity >= threshold:
                fact = self._fact_from_row(row)
                fact["similarity"] = round(similarity, 4)
                results.append(fact)

        return sorted(
            results,
            key=lambda item: item["similarity"],
            reverse=True,
        )

    # --------------------------------------------------
    # 2. Add knowledge
    # --------------------------------------------------

    def add_fact(
        self,
        content: str,
        evidence: list | None = None,
        confidence: float = 1.0,
        metadata: dict | None = None,
        fact_id: str | None = None,
        allow_duplicate: bool = False,
    ) -> str:

        self._validate_content(content)
        self._validate_confidence(confidence)

        if evidence is not None and not isinstance(evidence, list):
            raise TypeError("Evidence must be a list.")

        if metadata is not None and not isinstance(metadata, dict):
            raise TypeError("Metadata must be a dictionary.")

        duplicates = self.find_duplicates(content)

        if duplicates and not allow_duplicate:
            raise DuplicateFactError(
                f"Similar fact already exists: {duplicates[0]['id']}"
            )

        fact_id = fact_id or str(uuid.uuid4())
        timestamp = self._now()

        evidence_json = json.dumps(evidence or [])
        metadata_json = json.dumps(metadata or {})

        with self.connection:
            self.connection.execute(
                """
                INSERT INTO facts (
                    id, content, evidence, confidence,
                    metadata, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    fact_id,
                    content.strip(),
                    evidence_json,
                    float(confidence),
                    metadata_json,
                    timestamp,
                    timestamp,
                ),
            )

        self.graph.add_node(
            fact_id,
            content=content.strip(),
            evidence=evidence or [],
            confidence=float(confidence),
            metadata=metadata or {},
            created_at=timestamp,
            updated_at=timestamp,
        )

        return fact_id

    # --------------------------------------------------
    # 3. Get knowledge
    # --------------------------------------------------

    def get_fact(self, fact_id: str) -> dict[str, Any] | None:
        row = self.connection.execute(
            "SELECT * FROM facts WHERE id = ?",
            (fact_id,),
        ).fetchone()

        return self._fact_from_row(row) if row else None

    def list_facts(self) -> list[dict[str, Any]]:
        rows = self.connection.execute(
            "SELECT * FROM facts ORDER BY created_at"
        ).fetchall()

        return [self._fact_from_row(row) for row in rows]

    # --------------------------------------------------
    # 4. Update knowledge
    # --------------------------------------------------

    def update_fact(
        self,
        fact_id: str,
        content: str | None = None,
        evidence: list | None = None,
        confidence: float | None = None,
        metadata: dict | None = None,
    ) -> bool:

        existing = self.get_fact(fact_id)

        if existing is None:
            return False

        new_content = (
            existing["content"] if content is None else content.strip()
        )

        self._validate_content(new_content)

        new_confidence = (
            existing["confidence"] if confidence is None else confidence
        )
        self._validate_confidence(new_confidence)

        new_evidence = (
            existing["evidence"] if evidence is None else evidence
        )

        new_metadata = (
            existing["metadata"] if metadata is None else metadata
        )

        if not isinstance(new_evidence, list):
            raise TypeError("Evidence must be a list.")

        if not isinstance(new_metadata, dict):
            raise TypeError("Metadata must be a dictionary.")

        timestamp = self._now()

        with self.connection:
            self.connection.execute(
                """
                UPDATE facts
                SET content = ?,
                    evidence = ?,
                    confidence = ?,
                    metadata = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    new_content,
                    json.dumps(new_evidence),
                    float(new_confidence),
                    json.dumps(new_metadata),
                    timestamp,
                    fact_id,
                ),
            )

        self.graph.nodes[fact_id].update(
            {
                "content": new_content,
                "evidence": new_evidence,
                "confidence": float(new_confidence),
                "metadata": new_metadata,
                "updated_at": timestamp,
            }
        )

        return True

    # --------------------------------------------------
    # 5. Delete knowledge
    # --------------------------------------------------

    def delete_fact(self, fact_id: str) -> bool:
        if not self.graph.has_node(fact_id):
            return False

        with self.connection:
            self.connection.execute(
                "DELETE FROM facts WHERE id = ?",
                (fact_id,),
            )

        self.graph.remove_node(fact_id)
        return True

    # --------------------------------------------------
    # 6. Add relationships
    # --------------------------------------------------

    def add_relationship(
        self,
        source_id: str,
        target_id: str,
        relation: str,
        metadata: dict | None = None,
    ) -> bool:

        if not self.graph.has_node(source_id):
            raise KeyError(f"Unknown source fact: {source_id}")

        if not self.graph.has_node(target_id):
            raise KeyError(f"Unknown target fact: {target_id}")

        if not isinstance(relation, str) or not relation.strip():
            raise ValueError("Relationship name cannot be empty.")

        if metadata is not None and not isinstance(metadata, dict):
            raise TypeError("Relationship metadata must be a dictionary.")

        relation = relation.strip()
        timestamp = self._now()
        metadata = metadata or {}

        with self.connection:
            self.connection.execute(
                """
                INSERT INTO relationships (
                    source_id, target_id, relation, metadata, created_at
                )
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(source_id, target_id, relation)
                DO UPDATE SET metadata = excluded.metadata
                """,
                (
                    source_id,
                    target_id,
                    relation,
                    json.dumps(metadata),
                    timestamp,
                ),
            )

        self.graph.add_edge(
            source_id,
            target_id,
            key=relation,
            relation=relation,
            metadata=metadata,
            created_at=timestamp,
        )

        return True

    # --------------------------------------------------
    # 7. Search related knowledge
    # --------------------------------------------------

    def search_related(
        self,
        query: str,
        depth: int = 1,
        limit: int = 20,
    ) -> list[dict[str, Any]]:

        if not isinstance(query, str) or not query.strip():
            raise ValueError("Search query cannot be empty.")

        if depth < 0:
            raise ValueError("Depth cannot be negative.")

        if limit < 1:
            raise ValueError("Limit must be at least 1.")

        normalized_query = self._normalize(query)

        matched_ids = []

        for node_id, data in self.graph.nodes(data=True):
            normalized_content = self._normalize(data["content"])

            if normalized_query in normalized_content:
                matched_ids.append(node_id)

        distances: dict[str, int] = {}

        for node_id in matched_ids:
            distances[node_id] = 0

            undirected = self.graph.to_undirected()

            for related_id, distance in nx.single_source_shortest_path_length(
                undirected,
                node_id,
                cutoff=depth,
            ).items():

                if related_id not in distances:
                    distances[related_id] = distance
                else:
                    distances[related_id] = min(
                        distances[related_id], distance
                    )

        results = []

        for node_id, distance in distances.items():
            fact = self.get_fact(node_id)

            if fact:
                fact["distance"] = distance
                results.append(fact)

        results.sort(
            key=lambda item: (
                item["distance"],
                -item["confidence"],
            )
        )

        return results[:limit]

    # --------------------------------------------------
    # 8. Track dependencies
    # --------------------------------------------------

    def get_dependencies(
        self,
        fact_id: str,
        direction: str = "out",
    ) -> list[dict[str, Any]]:

        if not self.graph.has_node(fact_id):
            raise KeyError(f"Unknown fact: {fact_id}")

        if direction not in {"out", "in"}:
            raise ValueError("direction must be 'out' or 'in'.")

        edges = (
            self.graph.out_edges(fact_id, keys=True, data=True)
            if direction == "out"
            else self.graph.in_edges(fact_id, keys=True, data=True)
        )

        results = []

        for source, target, key, data in edges:
            related_id = target if direction == "out" else source

            results.append(
                {
                    "fact": self.get_fact(related_id),
                    "relation": data["relation"],
                    "metadata": data["metadata"],
                }
            )

        return results

    # --------------------------------------------------
    # 9. JSON export
    # --------------------------------------------------

    def export_json(
        self,
        path: str | Path | None = None,
    ) -> dict[str, Any]:

        data = {
            "version": 1,
            "facts": self.list_facts(),
            "relationships": [],
        }

        rows = self.connection.execute(
            "SELECT * FROM relationships ORDER BY id"
        ).fetchall()

        for row in rows:
            data["relationships"].append(
                {
                    "source_id": row["source_id"],
                    "target_id": row["target_id"],
                    "relation": row["relation"],
                    "metadata": json.loads(row["metadata"]),
                    "created_at": row["created_at"],
                }
            )

        if path is not None:
            Path(path).parent.mkdir(parents=True, exist_ok=True)

            Path(path).write_text(
                json.dumps(data, indent=4),
                encoding="utf-8",
            )

        return data

    # --------------------------------------------------
    # 10. JSON import
    # --------------------------------------------------

    def import_json(
        self,
        source: str | Path | dict,
        overwrite: bool = False,
    ) -> int:

        if isinstance(source, dict):
            data = source
        else:
            data = json.loads(
                Path(source).read_text(encoding="utf-8")
            )

        if not isinstance(data, dict):
            raise ValueError("Invalid knowledge graph JSON.")

        facts = data.get("facts")
        relationships = data.get("relationships")

        if not isinstance(facts, list) or not isinstance(
            relationships, list
        ):
            raise ValueError("JSON must contain facts and relationships lists.")

        imported = 0

        for fact in facts:
            if not isinstance(fact, dict):
                raise ValueError("Invalid fact record.")

            fact_id = fact["id"]
            existing = self.get_fact(fact_id)

            if existing and not overwrite:
                continue

            if existing:
                self.update_fact(
                    fact_id,
                    content=fact["content"],
                    evidence=fact.get("evidence", []),
                    confidence=fact.get("confidence", 1.0),
                    metadata=fact.get("metadata", {}),
                )
            else:
                self.add_fact(
                    content=fact["content"],
                    evidence=fact.get("evidence", []),
                    confidence=fact.get("confidence", 1.0),
                    metadata=fact.get("metadata", {}),
                    fact_id=fact_id,
                    allow_duplicate=True,
                )

            imported += 1

        for relationship in relationships:
            self.add_relationship(
                source_id=relationship["source_id"],
                target_id=relationship["target_id"],
                relation=relationship["relation"],
                metadata=relationship.get("metadata", {}),
            )

        return imported

    # --------------------------------------------------
    # 11. Visualization
    # --------------------------------------------------

    def visualize(
        self,
        output_path: str | Path | None = None,
        show: bool = True,
    ) -> None:

        import matplotlib.pyplot as plt

        if self.graph.number_of_nodes() == 0:
            raise ValueError("Cannot visualize an empty knowledge graph.")

        plt.figure(figsize=(12, 8))

        positions = nx.spring_layout(
            self.graph,
            seed=42,
            k=0.9,
        )

        labels = {
            node_id: data["content"][:35]
            for node_id, data in self.graph.nodes(data=True)
        }

        nx.draw_networkx_nodes(
            self.graph,
            positions,
            node_size=1800,
        )

        nx.draw_networkx_labels(
            self.graph,
            positions,
            labels=labels,
            font_size=8,
        )

        nx.draw_networkx_edges(
            self.graph,
            positions,
            arrows=True,
            arrowsize=18,
        )

        edge_labels = {
            (source, target, key): data["relation"]
            for source, target, key, data in self.graph.edges(
                keys=True,
                data=True,
            )
        }

        nx.draw_networkx_edge_labels(
            self.graph,
            positions,
            edge_labels=edge_labels,
            font_size=7,
        )

        plt.title("ELIXOREvolvesAI — Knowledge Graph")
        plt.axis("off")
        plt.tight_layout()

        if output_path is not None:
            output_path = Path(output_path)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            plt.savefig(output_path, dpi=200, bbox_inches="tight")

        if show:
            plt.show()
        else:
            plt.close()

    # --------------------------------------------------
    # 12. Statistics and cleanup
    # --------------------------------------------------

    def statistics(self) -> dict[str, int]:
        return {
            "facts": self.graph.number_of_nodes(),
            "relationships": self.graph.number_of_edges(),
        }

    def close(self) -> None:
        self.connection.close()