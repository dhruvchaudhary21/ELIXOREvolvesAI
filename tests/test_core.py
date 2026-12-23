"""
Automated tests for ELIXOREvolvesAI Phase 1.
"""

import pytest

from elixor import (
    ELIXOR,
    KnowledgeStore,
    ExperienceManager,
    EvolutionController
)


def test_knowledge_add_and_retrieve(tmp_path):

    store = KnowledgeStore(
        tmp_path / "test.db"
    )

    store.add(
        "answer",
        {"value": 42}
    )

    assert store.get("answer") == {"value": 42}


def test_knowledge_update(tmp_path):

    store = KnowledgeStore(
        tmp_path / "test.db"
    )

    store.add("answer", 42)

    store.add("answer", 43)

    assert store.get("answer") == 43


def test_duplicate_key_protection(tmp_path):

    store = KnowledgeStore(
        tmp_path / "test.db"
    )

    store.add("test", 100)

    with pytest.raises(ValueError):

        store.add(
            "test",
            200,
            overwrite=False
        )


def test_invalid_knowledge(tmp_path):

    store = KnowledgeStore(
        tmp_path / "test.db"
    )

    with pytest.raises(ValueError):
        store.add("", "invalid")

    with pytest.raises(ValueError):
        store.add("invalid", object())


def test_json_import_export(tmp_path):

    store = KnowledgeStore(
        tmp_path / "first.db"
    )

    store.add(
        "python",
        {"language": "programming"}
    )

    backup = tmp_path / "backup.json"

    store.export_json(backup)

    second_store = KnowledgeStore(
        tmp_path / "second.db"
    )

    count = second_store.import_json(backup)

    assert count == 1

    assert second_store.get("python") == {
        "language": "programming"
    }


def test_experience_recording(tmp_path):

    manager = ExperienceManager(
        tmp_path / "experience.db"
    )

    manager.record(
        "test execution",
        {"success": True}
    )

    experiences = manager.recent()

    assert len(experiences) == 1

    assert experiences[0]["outcome"] == {
        "success": True
    }


def test_evolution_proposal():

    controller = EvolutionController()

    proposal = controller.propose(
        "Improve knowledge retrieval",
        {"optimization": True}
    )

    assert proposal["status"] == "proposed"

    assert proposal["applied"] is False

    assert controller.snapshot()["proposals"] == 1


def test_elixor_integration(tmp_path):

    ai = ELIXOR(tmp_path)

    ai.add_knowledge(
        "greeting",
        "Hello ELIXOR"
    )

    assert ai.get_knowledge("greeting") == "Hello ELIXOR"

    ai.remember_experience(
        "Integration test",
        {"success": True}
    )

    assert ai.experiences.recent(1)[0]["description"] == (
        "Integration test"
    )

    assert ai.logger.recent(1)[0]["event"] == (
        "experience_recorded"
    )