from __future__ import annotations

import json
import sqlite3
import uuid

from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class RepairRejectedError(ValueError):
    """A repair proposal failed evidence or validation checks."""


class ELIXORSEKR:
    """
    ELIXOR-SEKR:
    Selective Evidence-Guided Knowledge Repair.

    Repairs individual knowledge graph nodes rather than rebuilding
    the entire graph.

    The caller must provide replacement content and supporting evidence.
    This engine does not invent replacement facts.
    """

    ALGORITHM = "ELIXOR-SEKR"
    VERSION = "1.0"

    def __init__(
        self,
        knowledge_graph,
        db_path="elixor/data/sekr_history.db",
        evidence_threshold=0.60,
        maximum_cost=10.0,
    ):
        if not 0 <= evidence_threshold <= 1:
            raise ValueError("evidence_threshold must be between 0 and 1.")

        if maximum_cost <= 0:
            raise ValueError("maximum_cost must be positive.")

        self.knowledge_graph = knowledge_graph
        self.evidence_threshold = evidence_threshold
        self.maximum_cost = float(maximum_cost)
        self.db_path = str(db_path)

        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

        self.connection = sqlite3.connect(self.db_path)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")

        self._create_tables()

    @staticmethod
    def _now():
        return datetime.now(timezone.utc).isoformat()

    def _create_tables(self):
        with self.connection:
            self.connection.execute("""
                CREATE TABLE IF NOT EXISTS repair_proposals (
                    proposal_id TEXT PRIMARY KEY,
                    fact_id TEXT NOT NULL,
                    proposal_json TEXT NOT NULL,
                    score REAL NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)

            self.connection.execute("""
                CREATE TABLE IF NOT EXISTS repair_versions (
                    version_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    proposal_id TEXT NOT NULL,
                    fact_id TEXT NOT NULL,
                    old_content TEXT NOT NULL,
                    new_content TEXT NOT NULL,
                    old_evidence TEXT NOT NULL,
                    new_evidence TEXT NOT NULL,
                    old_confidence REAL NOT NULL,
                    new_confidence REAL NOT NULL,
                    old_metadata TEXT NOT NULL,
                    new_metadata TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)

            self.connection.execute("""
                CREATE TABLE IF NOT EXISTS repair_decisions (
                    decision_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    proposal_id TEXT NOT NULL,
                    fact_id TEXT NOT NULL,
                    decision TEXT NOT NULL,
                    explanation TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)

            self.connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_repair_fact
                ON repair_versions(fact_id)
            """)

            self.connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_decision_fact
                ON repair_decisions(fact_id)
            """)

    # --------------------------------------------------
    # 1. Dependency analysis
    # --------------------------------------------------

    def analyze_dependencies(self, fact_id):
        graph = self.knowledge_graph.graph

        if not graph.has_node(fact_id):
            raise KeyError(f"Unknown fact: {fact_id}")

        affected = set()
        frontier = {fact_id}

        while frontier:
            current = frontier.pop()

            for source, target, key, data in graph.edges(
                keys=True,
                data=True,
            ):
                if (
                    target == current
                    and data.get("relation", "").lower()
                    in {"depends_on", "requires"}
                    and source not in affected
                    and source != fact_id
                ):
                    affected.add(source)
                    frontier.add(source)

        return [
            self.knowledge_graph.get_fact(node_id)
            for node_id in sorted(affected)
            if self.knowledge_graph.get_fact(node_id) is not None
        ]

    # --------------------------------------------------
    # 2. Reliability assessment
    # --------------------------------------------------

    def assess_reliability(self, fact_id):
        fact = self.knowledge_graph.get_fact(fact_id)

        if fact is None:
            raise KeyError(f"Unknown fact: {fact_id}")

        metadata = fact["metadata"]
        evidence = fact["evidence"]

        confidence = float(fact["confidence"])

        # Evidence quality must be explicitly supplied or derived
        # from the presence of evidence records.
        evidence_quality = metadata.get("evidence_quality")

        if evidence_quality is None:
            evidence_quality = min(len(evidence) / 3.0, 1.0)

        evidence_quality = float(evidence_quality)

        if not 0 <= evidence_quality <= 1:
            raise ValueError("evidence_quality must be between 0 and 1.")

        # A simple deterministic reliability indicator.
        reliability = (
            0.60 * confidence
            + 0.40 * evidence_quality
        )

        reasons = []

        if confidence < 0.60:
            reasons.append("Low recorded confidence.")

        if not evidence:
            reasons.append("No supporting evidence is recorded.")

        if evidence_quality < self.evidence_threshold:
            reasons.append("Evidence quality is below the configured threshold.")

        return {
            "fact_id": fact_id,
            "confidence": confidence,
            "evidence_quality": evidence_quality,
            "reliability": round(reliability, 4),
            "unreliable": (
                reliability < self.evidence_threshold
                or not evidence
            ),
            "reasons": reasons,
        }

    # --------------------------------------------------
    # 3. Candidate generation
    # --------------------------------------------------

    def generate_candidate(
        self,
        fact_id,
        replacement_content,
        evidence,
        evidence_quality,
        impact=0.5,
        repair_cost=1.0,
        replacement_confidence=0.9,
        reason="Evidence-guided replacement proposal.",
        supported=False,
    ):
        fact = self.knowledge_graph.get_fact(fact_id)

        if fact is None:
            raise KeyError(f"Unknown fact: {fact_id}")

        if not isinstance(replacement_content, str) or not replacement_content.strip():
            raise ValueError("Replacement content cannot be empty.")

        if not isinstance(evidence, list):
            raise TypeError("Evidence must be a list.")

        for name, value in {
            "evidence_quality": evidence_quality,
            "impact": impact,
            "replacement_confidence": replacement_confidence,
        }.items():
            if not isinstance(value, (int, float)) or not 0 <= value <= 1:
                raise ValueError(f"{name} must be between 0 and 1.")

        if not isinstance(repair_cost, (int, float)) or repair_cost < 0:
            raise ValueError("repair_cost must be non-negative.")

        proposal = {
            "proposal_id": str(uuid.uuid4()),
            "fact_id": fact_id,
            "old_content": fact["content"],
            "replacement_content": replacement_content.strip(),
            "evidence": evidence,
            "evidence_quality": float(evidence_quality),
            "impact": float(impact),
            "repair_cost": float(repair_cost),
            "replacement_confidence": float(replacement_confidence),
            "reason": str(reason),
            "supported": bool(supported),
            "created_at": self._now(),
        }

        return proposal

    # --------------------------------------------------
    # 4. Candidate ranking
    # --------------------------------------------------

    def rank_candidate(self, proposal):
        evidence = proposal["evidence_quality"]
        impact = proposal["impact"]

        cost_efficiency = 1 - min(
            proposal["repair_cost"] / self.maximum_cost,
            1,
        )

        score = (
            0.50 * evidence
            + 0.30 * impact
            + 0.20 * cost_efficiency
        )

        return {
            "score": round(score, 4),
            "evidence_score": evidence,
            "impact_score": impact,
            "cost_efficiency": round(cost_efficiency, 4),
        }

    # --------------------------------------------------
    # 5. Proposal persistence
    # --------------------------------------------------

    def _record_proposal(self, proposal, ranking, status):
        with self.connection:
            self.connection.execute(
                """
                INSERT INTO repair_proposals (
                    proposal_id, fact_id, proposal_json,
                    score, status, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    proposal["proposal_id"],
                    proposal["fact_id"],
                    json.dumps(proposal),
                    ranking["score"],
                    status,
                    self._now(),
                ),
            )

    def _record_decision(
        self,
        proposal,
        decision,
        explanation,
        details=None,
    ):
        with self.connection:
            self.connection.execute(
                """
                INSERT INTO repair_decisions (
                    proposal_id, fact_id, decision,
                    explanation, details_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    proposal["proposal_id"],
                    proposal["fact_id"],
                    decision,
                    explanation,
                    json.dumps(details or {}),
                    self._now(),
                ),
            )

    # --------------------------------------------------
    # 6. Simulation
    # --------------------------------------------------

    def simulate(self, proposal):
        fact = self.knowledge_graph.get_fact(proposal["fact_id"])

        if fact is None:
            return {
                "accepted": False,
                "reason": "Target knowledge does not exist.",
            }

        if fact["content"] != proposal["old_content"]:
            return {
                "accepted": False,
                "reason": "Knowledge changed after proposal creation.",
            }

        ranking = self.rank_candidate(proposal)
        reasons = []

        if not proposal["supported"]:
            reasons.append("Proposal is not explicitly marked as supported.")

        if not proposal["evidence"]:
            reasons.append("No supporting evidence was provided.")

        if proposal["evidence_quality"] < self.evidence_threshold:
            reasons.append("Evidence quality is below the threshold.")

        if ranking["score"] <= 0:
            reasons.append("Candidate score is not positive.")

        return {
            "accepted": not reasons,
            "reason": (
                "All deterministic support checks passed."
                if not reasons
                else " ".join(reasons)
            ),
            "ranking": ranking,
            "dependency_impact": self.analyze_dependencies(
                proposal["fact_id"]
            ),
            "changed_nodes": 1,
            "collateral_changes": 0,
        }

    # --------------------------------------------------
    # 7. Apply repair
    # --------------------------------------------------

    def apply_repair(self, proposal):
        ranking = self.rank_candidate(proposal)
        simulation = self.simulate(proposal)

        if not simulation["accepted"]:
            self._record_proposal(proposal, ranking, "rejected")
            self._record_decision(
                proposal,
                "rejected",
                simulation["reason"],
                simulation,
            )

            return {
                "accepted": False,
                "proposal_id": proposal["proposal_id"],
                "reason": simulation["reason"],
            }

        fact = self.knowledge_graph.get_fact(proposal["fact_id"])

        if fact is None:
            raise RepairRejectedError("Target fact no longer exists.")

        if fact["content"] != proposal["old_content"]:
            raise RepairRejectedError(
                "Target fact changed before commit."
            )

        old = fact.copy()
        new_metadata = old["metadata"].copy()

        new_metadata["evidence_quality"] = proposal["evidence_quality"]
        new_metadata["last_repair_algorithm"] = self.ALGORITHM
        new_metadata["last_repair_proposal"] = proposal["proposal_id"]

        # Preserve existing evidence and append new evidence.
        new_evidence = old["evidence"] + proposal["evidence"]

        # Version history is recorded before changing the graph.
        with self.connection:
            self.connection.execute(
                """
                INSERT INTO repair_versions (
                    proposal_id, fact_id,
                    old_content, new_content,
                    old_evidence, new_evidence,
                    old_confidence, new_confidence,
                    old_metadata, new_metadata,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    proposal["proposal_id"],
                    proposal["fact_id"],
                    old["content"],
                    proposal["replacement_content"],
                    json.dumps(old["evidence"]),
                    json.dumps(new_evidence),
                    old["confidence"],
                    proposal["replacement_confidence"],
                    json.dumps(old["metadata"]),
                    json.dumps(new_metadata),
                    self._now(),
                ),
            )

        try:
            updated = self.knowledge_graph.update_fact(
                proposal["fact_id"],
                content=proposal["replacement_content"],
                evidence=new_evidence,
                confidence=proposal["replacement_confidence"],
                metadata=new_metadata,
            )

            if not updated:
                raise RepairRejectedError("Knowledge update failed.")

        except Exception:
            self.rollback(proposal["fact_id"])
            raise

        self._record_proposal(proposal, ranking, "accepted")
        self._record_decision(
            proposal,
            "accepted",
            "Repair committed after evidence and simulation checks.",
            {
                "ranking": ranking,
                "simulation": simulation,
                "algorithm": self.ALGORITHM,
            },
        )

        return {
            "accepted": True,
            "proposal_id": proposal["proposal_id"],
            "fact_id": proposal["fact_id"],
            "old_content": old["content"],
            "new_content": proposal["replacement_content"],
            "ranking": ranking,
            "changed_nodes": 1,
            "collateral_changes": 0,
        }

    # --------------------------------------------------
    # 8. Rollback
    # --------------------------------------------------

    def rollback(self, fact_id):
        version = self.connection.execute(
            """
            SELECT * FROM repair_versions
            WHERE fact_id = ?
            ORDER BY version_id DESC
            LIMIT 1
            """,
            (fact_id,),
        ).fetchone()

        if version is None:
            return False

        current = self.knowledge_graph.get_fact(fact_id)

        if current is None:
            return False

        # Do not overwrite an unrelated subsequent edit.
        if current["content"] != version["new_content"]:
            raise RepairRejectedError(
                "Rollback conflict: knowledge changed after repair."
            )

        restored = self.knowledge_graph.update_fact(
            fact_id,
            content=version["old_content"],
            evidence=json.loads(version["old_evidence"]),
            confidence=version["old_confidence"],
            metadata=json.loads(version["old_metadata"]),
        )

        if not restored:
            return False

        with self.connection:
            self.connection.execute(
                """
                INSERT INTO repair_decisions (
                    proposal_id, fact_id, decision,
                    explanation, details_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    version["proposal_id"],
                    fact_id,
                    "rolled_back",
                    "Restored the previous version of the knowledge node.",
                    json.dumps({"version_id": version["version_id"]}),
                    self._now(),
                ),
            )

        return True

    # --------------------------------------------------
    # 9. History and explanations
    # --------------------------------------------------

    def get_history(self, fact_id=None):
        if fact_id is None:
            rows = self.connection.execute(
                """
                SELECT * FROM repair_decisions
                ORDER BY decision_id DESC
                """
            ).fetchall()
        else:
            rows = self.connection.execute(
                """
                SELECT * FROM repair_decisions
                WHERE fact_id = ?
                ORDER BY decision_id DESC
                """,
                (fact_id,),
            ).fetchall()

        return [
            {
                "decision_id": row["decision_id"],
                "proposal_id": row["proposal_id"],
                "fact_id": row["fact_id"],
                "decision": row["decision"],
                "explanation": row["explanation"],
                "details": json.loads(row["details_json"]),
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def get_versions(self, fact_id):
        rows = self.connection.execute(
            """
            SELECT * FROM repair_versions
            WHERE fact_id = ?
            ORDER BY version_id
            """,
            (fact_id,),
        ).fetchall()

        return [dict(row) for row in rows]

    def explain(self, proposal):
        ranking = self.rank_candidate(proposal)
        simulation = self.simulate(proposal)

        return {
            "algorithm": self.ALGORITHM,
            "proposal_id": proposal["proposal_id"],
            "target_fact": proposal["fact_id"],
            "reason": proposal["reason"],
            "ranking": ranking,
            "simulation": simulation,
            "decision": (
                "eligible_for_commit"
                if simulation["accepted"]
                else "rejected"
            ),
            "explanation": (
                "The proposal passed the deterministic evidence checks."
                if simulation["accepted"]
                else simulation["reason"]
            ),
        }

    def close(self):
        self.connection.close()