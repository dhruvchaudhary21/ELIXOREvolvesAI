import json

import pytest

from elixor.knowledge_graph import (
    DuplicateFactError,
    KnowledgeGraph,
)


@pytest.fixture
def kg(tmp_path):
    database = tmp_path / "test_knowledge.db"
    graph = KnowledgeGraph(database)

    yield graph

    graph.close()


def test_add_and_get_fact(kg):
    fact_id = kg.add_fact(
        "Python is a programming language.",
        evidence=["Python documentation"],
        confidence=0.98,
    )

    fact = kg.get_fact(fact_id)

    assert fact is not None
    assert fact["content"] == "Python is a programming language."
    assert fact["confidence"] == 0.98
    assert fact["evidence"] == ["Python documentation"]


def test_list_facts(kg):
    kg.add_fact("Fact one")
    kg.add_fact("Fact two")

    assert len(kg.list_facts()) == 2


def test_update_fact(kg):
    fact_id = kg.add_fact("Old knowledge")

    result = kg.update_fact(
        fact_id,
        content="Updated knowledge",
        confidence=0.95,
        evidence=["Updated source"],
    )

    fact = kg.get_fact(fact_id)

    assert result is True
    assert fact["content"] == "Updated knowledge"
    assert fact["confidence"] == 0.95
    assert fact["evidence"] == ["Updated source"]
    assert fact["updated_at"] >= fact["created_at"]


def test_update_missing_fact(kg):
    assert kg.update_fact("missing-id", content="New content") is False


def test_delete_fact(kg):
    fact_id = kg.add_fact("Temporary fact")

    assert kg.delete_fact(fact_id) is True
    assert kg.get_fact(fact_id) is None
    assert not kg.graph.has_node(fact_id)


def test_delete_missing_fact(kg):
    assert kg.delete_fact("missing-id") is False


def test_add_relationship(kg):
    first = kg.add_fact("Python is a programming language")
    second = kg.add_fact("Python supports object-oriented programming")

    kg.add_relationship(first, second, "supports")

    assert kg.graph.has_edge(first, second)
    assert kg.statistics()["relationships"] == 1


def test_add_relationship_requires_existing_facts(kg):
    fact_id = kg.add_fact("Existing fact")

    with pytest.raises(KeyError):
        kg.add_relationship(fact_id, "missing", "related_to")


def test_search_related(kg):
    first = kg.add_fact("Python is a programming language")
    second = kg.add_fact("Python supports object-oriented programming")
    third = kg.add_fact("Java is another programming language")

    kg.add_relationship(first, second, "supports")
    kg.add_relationship(second, third, "related_to")

    results = kg.search_related("Python", depth=1)

    result_ids = {item["id"] for item in results}

    assert first in result_ids
    assert second in result_ids


def test_duplicate_detection(kg):
    kg.add_fact("Python is a programming language.")

    duplicates = kg.find_duplicates(
        "Python is a programming language."
    )

    assert len(duplicates) == 1
    assert duplicates[0]["similarity"] == 1.0


def test_duplicate_insertion_is_blocked(kg):
    kg.add_fact("Python is a programming language.")

    with pytest.raises(DuplicateFactError):
        kg.add_fact("Python is a programming language.")


def test_dependencies(kg):
    first = kg.add_fact("Python is a language")
    second = kg.add_fact("Python uses indentation")

    kg.add_relationship(first, second, "depends_on")

    dependencies = kg.get_dependencies(first)

    assert len(dependencies) == 1
    assert dependencies[0]["fact"]["id"] == second
    assert dependencies[0]["relation"] == "depends_on"


def test_incoming_dependencies(kg):
    first = kg.add_fact("Core concept")
    second = kg.add_fact("Dependent concept")

    kg.add_relationship(second, first, "depends_on")

    dependencies = kg.get_dependencies(first, direction="in")

    assert dependencies[0]["fact"]["id"] == second


def test_sqlite_persistence(tmp_path):
    database = tmp_path / "persistent.db"

    first_graph = KnowledgeGraph(database)
    fact_id = first_graph.add_fact("Persistent knowledge")
    first_graph.close()

    second_graph = KnowledgeGraph(database)

    try:
        fact = second_graph.get_fact(fact_id)
        assert fact["content"] == "Persistent knowledge"
        assert second_graph.graph.has_node(fact_id)
    finally:
        second_graph.close()


def test_json_export_and_import(tmp_path):
    first_graph = KnowledgeGraph(tmp_path / "first.db")

    try:
        first = first_graph.add_fact("Fact A")
        second = first_graph.add_fact("Fact B")

        first_graph.add_relationship(first, second, "related_to")

        export_path = tmp_path / "knowledge.json"
        exported = first_graph.export_json(export_path)

        assert export_path.exists()
        assert len(exported["facts"]) == 2
        assert len(exported["relationships"]) == 1

        json.loads(export_path.read_text(encoding="utf-8"))

        second_graph = KnowledgeGraph(tmp_path / "second.db")

        try:
            imported = second_graph.import_json(export_path)

            assert imported == 2
            assert len(second_graph.list_facts()) == 2
            assert second_graph.graph.has_edge(first, second)
        finally:
            second_graph.close()
    finally:
        first_graph.close()


def test_json_import_does_not_duplicate_existing_facts(kg):
    fact_id = kg.add_fact(
        "Existing fact",
        fact_id="fixed-id",
    )

    data = {
        "facts": [
            {
                "id": fact_id,
                "content": "Existing fact",
                "evidence": [],
                "confidence": 1.0,
                "metadata": {},
            }
        ],
        "relationships": [],
    }

    assert kg.import_json(data) == 0
    assert len(kg.list_facts()) == 1


def test_json_import_overwrites_existing_fact(kg):
    fact_id = kg.add_fact("Original fact", fact_id="fixed-id")

    data = {
        "facts": [
            {
                "id": fact_id,
                "content": "Updated imported fact",
                "evidence": ["Imported source"],
                "confidence": 0.8,
                "metadata": {},
            }
        ],
        "relationships": [],
    }

    assert kg.import_json(data, overwrite=True) == 1
    assert kg.get_fact(fact_id)["content"] == "Updated imported fact"


def test_invalid_confidence(kg):
    with pytest.raises(ValueError):
        kg.add_fact("Invalid confidence", confidence=1.5)


def test_empty_fact_is_rejected(kg):
    with pytest.raises(ValueError):
        kg.add_fact("   ")


def test_visualization(tmp_path):
    graph = KnowledgeGraph(tmp_path / "visual.db")

    try:
        first = graph.add_fact("Artificial intelligence")
        second = graph.add_fact("Machine learning")

        graph.add_relationship(first, second, "includes")

        output = tmp_path / "knowledge_graph.png"

        graph.visualize(output_path=output, show=False)

        assert output.exists()
        assert output.stat().st_size > 0
    finally:
        graph.close()


def test_statistics(kg):
    first = kg.add_fact("Fact A")
    second = kg.add_fact("Fact B")

    kg.add_relationship(first, second, "related_to")

    stats = kg.statistics()

    assert stats == {
        "facts": 2,
        "relationships": 1,
    }