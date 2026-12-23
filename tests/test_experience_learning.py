import pytest

from elixor.experience_learning import ExperienceLearningEngine
from elixor.knowledge_graph import KnowledgeGraph


@pytest.fixture
def engine(tmp_path):
    db = tmp_path / "experiences.db"
    instance = ExperienceLearningEngine(db)

    yield instance

    instance.close()


def test_record_experience(engine):
    experience_id = engine.record_experience(
        problem="Python import error",
        attempted_solution="Installed the missing package",
        outcome="SUCCESS",
        verification_status="PASS",
        lesson="Check the active Python environment.",
    )

    result = engine.get_experience(experience_id)

    assert result is not None
    assert result["outcome"] == "SUCCESS"
    assert result["verified"] is True
    assert result["trusted"] is True


def test_unverified_experience_is_not_trusted(engine):
    experience_id = engine.record_experience(
        problem="Application crashes",
        attempted_solution="Changed the configuration",
        outcome="SUCCESS",
        verification_status="UNVERIFIED",
        lesson="This must not become trusted knowledge.",
    )

    result = engine.get_experience(experience_id)

    assert result["trusted"] is False
    assert result["lesson"] is None
    assert engine.extract_lessons() == []


def test_failed_verification_is_not_trusted(engine):
    experience_id = engine.record_experience(
        problem="Database error",
        attempted_solution="Changed database configuration",
        outcome="SUCCESS",
        verification_status="FAIL",
        lesson="This should not be trusted.",
    )

    assert engine.get_experience(experience_id)["trusted"] is False


def test_verified_failure_is_not_a_trusted_lesson(engine):
    experience_id = engine.record_experience(
        problem="Python installation problem",
        attempted_solution="Installed into the wrong environment",
        outcome="FAILURE",
        verification_status="PASS",
        lesson="This is not a successful solution.",
    )

    result = engine.get_experience(experience_id)

    assert result["verified"] is True
    assert result["trusted"] is False
    assert result["lesson"] is None


def test_unknown_outcome_is_not_trusted(engine):
    experience_id = engine.record_experience(
        problem="Unknown application problem",
        attempted_solution="Tried a possible fix",
        outcome="UNKNOWN",
        verification_status="PASS",
        lesson="Not a verified successful lesson.",
    )

    assert engine.get_experience(experience_id)["trusted"] is False


def test_extract_lessons(engine):
    engine.record_experience(
        problem="Missing Python package",
        attempted_solution="Checked Python environment",
        outcome="SUCCESS",
        verification_status="PASS",
        lesson="Use the active Python environment.",
    )

    lessons = engine.extract_lessons()

    assert len(lessons) == 1
    assert lessons[0]["lesson"] == (
        "Use the active Python environment."
    )


def test_retrieve_similar_experiences(engine):
    engine.record_experience(
        problem="Python cannot find an installed package",
        attempted_solution="Checked active virtual environment",
        outcome="SUCCESS",
        verification_status="PASS",
        lesson="Check the active environment.",
    )

    results = engine.retrieve_similar(
        "Python cannot find a package",
        threshold=0.20,
    )

    assert len(results) >= 1
    assert results[0]["similarity"] >= 0.20


def test_trusted_only_retrieval(engine):
    engine.record_experience(
        problem="Python import error",
        attempted_solution="Tried installing package",
        outcome="SUCCESS",
        verification_status="UNVERIFIED",
        lesson="Untrusted lesson",
    )

    results = engine.retrieve_similar(
        "Python import error",
        trusted_only=True,
    )

    assert results == []


def test_recommend_lessons(engine):
    engine.record_experience(
        problem="Python cannot find a package",
        attempted_solution="Checked active Python environment",
        outcome="SUCCESS",
        verification_status="PASS",
        evidence=["Test passed"],
        lesson="Check the active Python environment.",
    )

    recommendations = engine.recommend_lessons(
        "Python cannot find an installed package"
    )

    assert len(recommendations) >= 1
    assert recommendations[0]["verified_lesson"] == (
        "Check the active Python environment."
    )


def test_reliability_score(engine):
    engine.record_experience(
        "Problem one",
        "Solution one",
        "SUCCESS",
        "PASS",
    )

    engine.record_experience(
        "Problem two",
        "Solution two",
        "FAILURE",
        "PASS",
    )

    result = engine.reliability_score()

    assert result["successes"] == 1
    assert result["failures"] == 1
    assert result["verified_total"] == 2
    assert result["reliability"] == 0.5


def test_unverified_results_not_counted_in_reliability(engine):
    engine.record_experience(
        "Problem one",
        "Solution one",
        "SUCCESS",
        "UNVERIFIED",
    )

    result = engine.reliability_score()

    assert result["verified_total"] == 0
    assert result["reliability"] == 0.0


def test_recurring_mistakes(engine):
    for _ in range(3):
        engine.record_experience(
            problem="Python indentation issue",
            attempted_solution="Changed indentation",
            outcome="FAILURE",
            verification_status="PASS",
            mistake="Inconsistent indentation",
        )

    mistakes = engine.recurring_mistakes(
        minimum_occurrences=2
    )

    assert len(mistakes) == 1
    assert mistakes[0]["occurrences"] == 3


def test_statistics(engine):
    engine.record_experience(
        "Problem one",
        "Solution one",
        "SUCCESS",
        "PASS",
        lesson="Verified lesson",
    )

    engine.record_experience(
        "Problem two",
        "Solution two",
        "SUCCESS",
        "UNVERIFIED",
        lesson="Untrusted lesson",
    )

    stats = engine.statistics()

    assert stats["total_experiences"] == 2
    assert stats["trusted_lessons"] == 1
    assert stats["unverified_experiences"] == 1


def test_invalid_outcome(engine):
    with pytest.raises(ValueError):
        engine.record_experience(
            "Problem",
            "Solution",
            "MAYBE",
        )


def test_invalid_verification_status(engine):
    with pytest.raises(ValueError):
        engine.record_experience(
            "Problem",
            "Solution",
            "SUCCESS",
            "MAYBE",
        )


def test_empty_problem_rejected(engine):
    with pytest.raises(ValueError):
        engine.record_experience(
            "",
            "Solution",
            "SUCCESS",
        )


def test_invalid_evidence_rejected(engine):
    with pytest.raises(TypeError):
        engine.record_experience(
            "Problem",
            "Solution",
            "SUCCESS",
            evidence="not a list",
        )


def test_sqlite_persistence(tmp_path):
    database = tmp_path / "persistent_experiences.db"

    first = ExperienceLearningEngine(database)

    experience_id = first.record_experience(
        "Python module problem",
        "Checked environment",
        "SUCCESS",
        "PASS",
        lesson="Check the active environment.",
    )

    first.close()

    second = ExperienceLearningEngine(database)

    try:
        result = second.get_experience(experience_id)

        assert result is not None
        assert result["trusted"] is True
    finally:
        second.close()


def test_knowledge_graph_integration(tmp_path):
    graph = KnowledgeGraph(tmp_path / "knowledge.db")
    engine = ExperienceLearningEngine(
        tmp_path / "experiences.db",
        knowledge_graph=graph,
    )

    try:
        related_id = graph.add_fact(
            "Python package management",
            allow_duplicate=True,
        )

        experience_id = engine.record_experience(
            problem="Python cannot find an installed package",
            attempted_solution="Checked active Python environment",
            outcome="SUCCESS",
            verification_status="PASS",
            evidence=["Verified test result"],
            lesson="Check the active Python environment.",
            related_fact_id=related_id,
        )

        result = engine.get_experience(experience_id)

        assert result["trusted"] is True
        assert result["knowledge_fact_id"] is not None

        assert graph.graph.has_edge(
            related_id,
            result["knowledge_fact_id"],
        )

        dependencies = graph.graph[
            related_id
        ][result["knowledge_fact_id"]]

        assert any(
            edge["relation"] == "supported_by_experience"
            for edge in dependencies.values()
        )
    finally:
        engine.close()
        graph.close()


def test_unverified_experience_does_not_enter_graph(tmp_path):
    graph = KnowledgeGraph(tmp_path / "knowledge.db")
    engine = ExperienceLearningEngine(
        tmp_path / "experiences.db",
        knowledge_graph=graph,
    )

    try:
        before = graph.statistics()["facts"]

        engine.record_experience(
            problem="Unverified Python problem",
            attempted_solution="Tried a solution",
            outcome="SUCCESS",
            verification_status="UNVERIFIED",
            lesson="Do not trust this.",
        )

        after = graph.statistics()["facts"]

        assert after == before
    finally:
        engine.close()
        graph.close()


def test_missing_related_graph_fact_is_rejected(tmp_path):
    graph = KnowledgeGraph(tmp_path / "knowledge.db")
    engine = ExperienceLearningEngine(
        tmp_path / "experiences.db",
        knowledge_graph=graph,
    )

    try:
        with pytest.raises(KeyError):
            engine.record_experience(
                problem="Python package problem",
                attempted_solution="Checked environment",
                outcome="SUCCESS",
                verification_status="PASS",
                lesson="Check the active environment.",
                related_fact_id="missing-fact",
            )
    finally:
        engine.close()
        graph.close()


def test_invalid_similarity_threshold(engine):
    with pytest.raises(ValueError):
        engine.retrieve_similar(
            "Python problem",
            threshold=1.5,
        )