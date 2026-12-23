import json

from elixor.knowledge_graph import KnowledgeGraph
from elixor.contradiction_engine import ContradictionEngine
from elixor.contradiction_reports import ContradictionReportStore


def main():
    graph = KnowledgeGraph(
        "elixor/data/phase4_knowledge.db"
    )

    report_store = ContradictionReportStore(
        "elixor/data/phase4_reports.db"
    )

    engine = ContradictionEngine(
        knowledge_graph=graph,
        report_store=report_store,
    )

    try:
        print("\n=== PHASE 4: CONTRADICTION INTELLIGENCE ===")

        # ----------------------------------------
        # Insert example facts
        # ----------------------------------------

        facts = [
            {
                "content": "Authentication service is enabled.",
                "evidence": ["System configuration record A"],
                "confidence": 0.95,
                "metadata": {
                    "subject": "authentication_service",
                    "value": "enabled",
                    "update_policy": "manual_review",
                },
            },
            {
                "content": "Authentication service is disabled.",
                "evidence": ["System configuration record B"],
                "confidence": 0.96,
                "metadata": {
                    "subject": "authentication_service",
                    "value": "disabled",
                    "update_policy": "manual_review",
                },
            },
            {
                "content": "Login depends on authentication service.",
                "evidence": ["Application dependency documentation"],
                "confidence": 0.98,
                "metadata": {
                    "subject": "login",
                    "value": "depends_on_authentication",
                },
            },
            {
                "content": "Python is a programming language.",
                "evidence": ["Python documentation"],
                "confidence": 0.99,
                "metadata": {
                    "subject": "python",
                    "value": "programming_language",
                },
            },
            {
                "content": "This fact has incomplete metadata.",
                "evidence": ["Example source"],
                "confidence": 0.70,
                "metadata": {},
            },
        ]

        ids = []

        print("\n--- INSERTING FACTS ---")

        for fact in facts:
            fact_id = graph.add_fact(**fact)
            ids.append(fact_id)
            print(f"Inserted: {fact['content']}")

        # ----------------------------------------
        # Add dependencies
        # ----------------------------------------

        graph.add_relationship(
            ids[2],
            ids[0],
            "depends_on",
        )

        print("\nDependency created:")
        print("Login -> depends_on -> Authentication service")

        # ----------------------------------------
        # Detect contradictions
        # ----------------------------------------

        print("\n--- ANALYZING KNOWLEDGE ---")

        report = engine.analyze()

        print(json.dumps(report, indent=4))

        # ----------------------------------------
        # Show affected dependencies
        # ----------------------------------------

        print("\n--- AFFECTED KNOWLEDGE ---")

        for contradiction in report["contradictions"]:
            print("\nConflict:", contradiction["reason"])

            for affected in contradiction["affected_dependencies"]:
                print("Affected:", affected["content"])

        # ----------------------------------------
        # Show missing information
        # ----------------------------------------

        print("\n--- MISSING INFORMATION ---")

        for item in report["missing_information"]:
            print(item)

        # ----------------------------------------
        # Verify SQLite report storage
        # ----------------------------------------

        saved = report_store.get(report["report_id"])

        print("\n--- STORED REPORT ---")
        print("Report ID:", saved["id"])
        print("Status:", saved["status"])

        print("\nPhase 4 demonstration completed.")

    finally:
        engine.close()
        graph.close()


if __name__ == "__main__":
    main()