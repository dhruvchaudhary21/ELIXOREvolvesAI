from elixor.knowledge_graph import KnowledgeGraph
from elixor.sekr import ELIXORSEKR


def main():
    graph = KnowledgeGraph(
        "elixor/data/phase5_knowledge.db"
    )

    sekr = ELIXORSEKR(
        knowledge_graph=graph,
        db_path="elixor/data/sekr_history.db",
        evidence_threshold=0.60,
    )

    try:
        print("\n=== ELIXOR-SEKR DEMONSTRATION ===")

        # Create an unreliable knowledge node.
        fact_id = graph.add_fact(
            "Python was created in 1995.",
            evidence=["Unverified example source"],
            confidence=0.30,
            metadata={
                "subject": "python_creation_year",
                "value": "1995",
                "evidence_quality": 0.20,
            },
        )

        dependent_id = graph.add_fact(
            "Python's history is used in this project documentation.",
            evidence=["Project documentation"],
            confidence=0.90,
        )

        graph.add_relationship(
            dependent_id,
            fact_id,
            "depends_on",
        )

        # Assess the existing fact.
        print("\n--- RELIABILITY ---")
        print(sekr.assess_reliability(fact_id))

        # Analyze dependencies.
        print("\n--- DEPENDENCIES ---")
        print(sekr.analyze_dependencies(fact_id))

        # Candidate replacement.
        proposal = sekr.generate_candidate(
            fact_id=fact_id,
            replacement_content=(
                "Python was first released in 1991."
            ),
            evidence=[
                "Python Software Foundation historical documentation",
            ],
            evidence_quality=0.95,
            impact=0.90,
            repair_cost=1.0,
            replacement_confidence=0.98,
            reason="Replace an incorrect historical date using supplied evidence.",
            supported=True,
        )

        # Explain and simulate.
        print("\n--- REPAIR EXPLANATION ---")
        print(sekr.explain(proposal))

        print("\n--- SIMULATION ---")
        print(sekr.simulate(proposal))

        # Commit.
        print("\n--- APPLY REPAIR ---")
        result = sekr.apply_repair(proposal)
        print(result)

        print("\n--- UPDATED KNOWLEDGE ---")
        print(graph.get_fact(fact_id))

        # History.
        print("\n--- REPAIR HISTORY ---")
        print(sekr.get_history(fact_id))

        # Rollback demonstration.
        print("\n--- ROLLBACK ---")
        print("Rollback successful:", sekr.rollback(fact_id))
        print("Restored knowledge:", graph.get_fact(fact_id))

        print("\nPhase 5 demonstration completed.")

    finally:
        sekr.close()
        graph.close()


if __name__ == "__main__":
    main()