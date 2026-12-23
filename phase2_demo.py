from elixor.knowledge_graph import KnowledgeGraph


def main():
    graph = KnowledgeGraph(
        db_path="elixor/data/phase2_knowledge.db"
    )

    examples = [
        "Python is a high-level programming language.",
        "Python supports object-oriented programming.",
        "Python supports functional programming.",
        "Machine learning is a branch of artificial intelligence.",
        "Deep learning is a subset of machine learning.",
        "Neural networks are used in deep learning.",
        "Knowledge graphs represent entities and relationships.",
        "SQLite provides relational database storage.",
        "NetworkX is a Python graph library.",
        "Verification helps detect incorrect information.",
    ]

    # Reuse existing exact facts when the demo is run again.
    existing = {
        fact["content"]: fact["id"]
        for fact in graph.list_facts()
    }

    ids = {}

    print("\n--- INSERTING KNOWLEDGE ---")

    for content in examples:
        if content in existing:
            fact_id = existing[content]
        else:
            fact_id = graph.add_fact(
                content=content,
                evidence=["ELIXOREvolvesAI Phase 2 example dataset"],
                confidence=0.95,
                metadata={"source": "phase2_demo"},
            )

        ids[content] = fact_id
        print(f"Added/reused: {content}")

    # Create graph relationships.
    relationships = [
        (0, 1, "supports"),
        (0, 2, "supports"),
        (3, 4, "contains"),
        (4, 5, "uses"),
        (6, 7, "can_be_stored_in"),
        (6, 8, "can_be_visualized_with"),
        (6, 9, "can_be_verified_with"),
        (3, 6, "can_be_represented_as"),
    ]

    for source_index, target_index, relation in relationships:
        source = ids[examples[source_index]]
        target = ids[examples[target_index]]

        graph.add_relationship(
            source,
            target,
            relation,
        )

    print("\n--- SEARCHING KNOWLEDGE ---")

    results = graph.search_related(
        query="machine learning",
        depth=1,
    )

    for item in results:
        print(
            f"Distance: {item['distance']} | "
            f"Confidence: {item['confidence']} | "
            f"{item['content']}"
        )

    print("\n--- UPDATING KNOWLEDGE ---")

    python_fact = ids[examples[0]]

    graph.update_fact(
        python_fact,
        content=(
            "Python is a high-level, general-purpose "
            "programming language."
        ),
        confidence=0.99,
        evidence=[
            "Python official documentation",
            "Phase 2 demonstration update",
        ],
    )

    print("Updated fact:")
    print(graph.get_fact(python_fact))

    print("\n--- GRAPH STATISTICS ---")
    print(graph.statistics())

    print("\n--- EXPORTING KNOWLEDGE ---")

    graph.export_json(
        "elixor/data/phase2_knowledge_export.json"
    )

    print("JSON export completed.")

    print("\n--- VISUALIZING KNOWLEDGE GRAPH ---")

    graph.visualize(
        output_path="elixor/data/phase2_knowledge_graph.png",
        show=False,
    )

    print("Graph image saved.")

    graph.close()


if __name__ == "__main__":
    main()