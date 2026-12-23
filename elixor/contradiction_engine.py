from __future__ import annotations

from collections import deque
from datetime import datetime, timezone

from elixor.contradiction_rules import (
    are_opposites,
    calculate_severity,
    evaluate_update_policy,
    normalize,
)
from elixor.contradiction_reports import ContradictionReportStore


class ContradictionEngine:

    def __init__(
        self,
        knowledge_graph,
        report_store=None,
        dependency_depth=10,
    ):
        self.knowledge_graph = knowledge_graph

        self.report_store = report_store or ContradictionReportStore()

        self.dependency_depth = dependency_depth

        if dependency_depth < 1:
            raise ValueError("dependency_depth must be positive.")

    @staticmethod
    def _now():
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _metadata_subject(fact):
        metadata = fact.get("metadata", {})
        return metadata.get("subject")

    @staticmethod
    def _metadata_value(fact):
        metadata = fact.get("metadata", {})
        return metadata.get("value")

    @staticmethod
    def _metadata_source(fact):
        metadata = fact.get("metadata", {})
        return metadata.get("source")

    def _same_subject(self, first, second):
        subject_a = self._metadata_subject(first)
        subject_b = self._metadata_subject(second)

        return (
            subject_a is not None
            and subject_b is not None
            and normalize(str(subject_a)) == normalize(str(subject_b))
        )

    def _conflict_report(
        self,
        first,
        second,
        conflict_type,
        reason,
        severity,
        policy_result=None,
    ):
        return {
            "conflict_type": conflict_type,
            "severity": severity,
            "reason": reason,
            "fact_ids": [first["id"], second["id"]],
            "facts": [
                {
                    "id": first["id"],
                    "content": first["content"],
                    "confidence": first["confidence"],
                    "evidence": first["evidence"],
                    "created_at": first["created_at"],
                },
                {
                    "id": second["id"],
                    "content": second["content"],
                    "confidence": second["confidence"],
                    "evidence": second["evidence"],
                    "created_at": second["created_at"],
                },
            ],
            "update_policy_result": policy_result,
            "affected_dependencies": [],
            "detected_at": self._now(),
        }

    def detect_fact_contradictions(self):
        facts = self.knowledge_graph.list_facts()
        reports = []

        for index, first in enumerate(facts):
            for second in facts[index + 1:]:

                if not self._same_subject(first, second):
                    continue

                value_a = self._metadata_value(first)
                value_b = self._metadata_value(second)

                if value_a is None or value_b is None:
                    continue

                if normalize(str(value_a)) == normalize(str(value_b)):
                    continue

                if not are_opposites(str(value_a), str(value_b)):
                    continue

                policy = first["metadata"].get(
                    "update_policy",
                    "manual_review",
                )

                result = evaluate_update_policy(
                    first["created_at"],
                    second["created_at"],
                    policy,
                )

                reason = (
                    f"Both facts describe subject "
                    f"'{self._metadata_subject(first)}' but contain "
                    f"opposite values: '{value_a}' and '{value_b}'. "
                    f"Update policy result: {result}."
                )

                severity = calculate_severity(
                    "critical",
                    first["confidence"],
                    second["confidence"],
                )

                reports.append(
                    self._conflict_report(
                        first,
                        second,
                        "fact_contradiction",
                        reason,
                        severity,
                        result,
                    )
                )

        return reports

    def detect_relationship_contradictions(self):
        graph = self.knowledge_graph.graph
        reports = []

        for source, target, key, data in graph.edges(
            keys=True,
            data=True,
        ):
            relation = normalize(data["relation"])

            if relation not in {"depends_on", "requires"}:
                continue

            # A self-dependency or a cycle makes the dependency
            # structure inconsistent.
            if source == target:
                reports.append({
                    "conflict_type": "relationship_contradiction",
                    "severity": "high",
                    "reason": (
                        f"Fact {source} depends on itself."
                    ),
                    "fact_ids": [source],
                    "facts": [
                        self.knowledge_graph.get_fact(source)
                    ],
                    "update_policy_result": None,
                    "affected_dependencies": [],
                    "detected_at": self._now(),
                })

        dependency_graph = graph.copy()

        for source, target, key, data in graph.edges(
            keys=True,
            data=True,
        ):
            if normalize(data["relation"]) in {
                "depends_on",
                "requires",
            }:
                dependency_graph.add_edge(source, target)

        simple_graph = dependency_graph.to_directed()
        cycles = list(
            __import__("networkx").simple_cycles(simple_graph)
        )

        for cycle in cycles:
            if len(cycle) < 2:
                continue

            reports.append({
                "conflict_type": "relationship_contradiction",
                "severity": "high",
                "reason": (
                    "Circular dependency detected among facts: "
                    + " -> ".join(cycle + [cycle[0]])
                ),
                "fact_ids": cycle,
                "facts": [
                    self.knowledge_graph.get_fact(node)
                    for node in cycle
                ],
                "update_policy_result": None,
                "affected_dependencies": [],
                "detected_at": self._now(),
            })

        return reports

    def detect_outdated_information(self):
        facts = self.knowledge_graph.list_facts()
        reports = []

        groups = {}

        for fact in facts:
            metadata = fact["metadata"]
            subject = metadata.get("subject")

            if subject is None:
                continue

            groups.setdefault(normalize(str(subject)), []).append(fact)

        for subject, group in groups.items():
            if len(group) < 2:
                continue

            for index, first in enumerate(group):
                for second in group[index + 1:]:

                    if self._metadata_value(first) == self._metadata_value(second):
                        continue

                    policy = first["metadata"].get(
                        "update_policy",
                        "manual_review",
                    )

                    result = evaluate_update_policy(
                        first["created_at"],
                        second["created_at"],
                        policy,
                    )

                    if result not in {"newer", "older"}:
                        continue

                    reports.append({
                        "conflict_type": "outdated_information",
                        "severity": "medium",
                        "reason": (
                            f"Different values for '{subject}' were "
                            f"found. Policy '{policy}' selects the "
                            f"{result} record as authoritative."
                        ),
                        "fact_ids": [first["id"], second["id"]],
                        "facts": [
                            {
                                "id": first["id"],
                                "content": first["content"],
                                "evidence": first["evidence"],
                                "confidence": first["confidence"],
                            },
                            {
                                "id": second["id"],
                                "content": second["content"],
                                "evidence": second["evidence"],
                                "confidence": second["confidence"],
                            },
                        ],
                        "update_policy_result": result,
                        "affected_dependencies": [],
                        "detected_at": self._now(),
                    })

        return reports

    def find_affected_dependencies(self, fact_ids):
        graph = self.knowledge_graph.graph

        affected = set()
        queue = deque((fact_id, 0) for fact_id in fact_ids)
        visited = set(fact_ids)

        while queue:
            current, depth = queue.popleft()

            if depth >= self.dependency_depth:
                continue

            for source, target, key, data in graph.edges(
                keys=True,
                data=True,
            ):
                if (
                    target == current
                    and normalize(data["relation"])
                    in {"depends_on", "requires"}
                ):
                    if source not in visited:
                        visited.add(source)
                        affected.add(source)
                        queue.append((source, depth + 1))

        return [
            self.knowledge_graph.get_fact(node_id)
            for node_id in sorted(affected)
            if self.knowledge_graph.get_fact(node_id) is not None
        ]

    def analyze(self):
        """
        Run all deterministic checks and save a structured report.
        """

        reports = []

        reports.extend(self.detect_fact_contradictions())
        reports.extend(self.detect_relationship_contradictions())
        reports.extend(self.detect_outdated_information())

        for report in reports:
            report["affected_dependencies"] = (
                self.find_affected_dependencies(
                    report["fact_ids"]
                )
            )

        summary = {
            "total": len(reports),
            "critical": sum(
                item["severity"] == "critical" for item in reports
            ),
            "high": sum(
                item["severity"] == "high" for item in reports
            ),
            "medium": sum(
                item["severity"] == "medium" for item in reports
            ),
            "low": sum(
                item["severity"] == "low" for item in reports
            ),
        }

        report = {
            "engine": "ELIXOREvolvesAI Contradiction Intelligence",
            "version": "1.0",
            "summary": summary,
            "contradictions": reports,
            "missing_information": [],
            "limitations": [
                "Detection is based on explicit metadata and graph rules.",
                "The engine does not infer arbitrary natural-language negation.",
                "Different values are not automatically contradictions.",
                "A newer fact is not automatically trusted or verified.",
            ],
            "generated_at": self._now(),
        }

        report_id = self.report_store.save(report)

        return {
            "report_id": report_id,
            **report,
        }

    def detect_missing_information(self, required_fields=None):
        """
        Report missing metadata separately from contradictions.
        """

        required_fields = required_fields or ["subject", "value"]
        missing = []

        for fact in self.knowledge_graph.list_facts():
            missing_fields = [
                field
                for field in required_fields
                if field not in fact["metadata"]
                or fact["metadata"][field] is None
            ]

            if missing_fields:
                missing.append({
                    "fact_id": fact["id"],
                    "content": fact["content"],
                    "missing_fields": missing_fields,
                    "classification": "missing_information",
                })

        return missing

    def close(self):
        self.report_store.close()