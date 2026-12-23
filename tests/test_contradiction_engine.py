import pytest

from elixor.knowledge_graph import KnowledgeGraph
from elixor.contradiction_engine import ContradictionEngine
from elixor.contradiction_reports import ContradictionReportStore
from elixor.contradiction_rules import (
    are_opposites,
    calculate_severity,
    evaluate_update_policy,
)


@pytest.fixture
def setup_engine(tmp_path):
    graph = KnowledgeGraph(tmp_path / "knowledge.db")
    reports = ContradictionReportStore(tmp_path / "reports.db")

    engine = ContradictionEngine(
        knowledge_graph=graph,
        report_store=reports,
    )

    yield graph, engine

    engine.close()
    graph.close()


# --------------------------------------------------
# 1. Opposite-value detection: 8 cases
# --------------------------------------------------

@pytest.mark.parametrize(
    "first,second",
    [
        ("true", "false"),
        ("yes", "no"),
        ("enabled", "disabled"),
        ("active", "inactive"),
        ("valid", "invalid"),
        ("available", "unavailable"),
        ("supported", "unsupported"),
        (" TRUE ", "false"),
    ],
)
def test_opposite_values(first, second):
    assert are_opposites(first, second)


# --------------------------------------------------
# 2. Non-contradictory values: 5 cases
# --------------------------------------------------

@pytest.mark.parametrize(
    "first,second",
    [
        ("python", "java"),
        ("high", "medium"),
        ("active", "pending"),
        ("available", "limited"),
        ("machine learning", "deep learning"),
    ],
)
def test_unrelated_values_are_not_opposites(first, second):
    assert not are_opposites(first, second)


# --------------------------------------------------
# 3. Update policies: 4 cases
# --------------------------------------------------

OLD = "2025-01-01T00:00:00+00:00"
NEW = "2025-02-01T00:00:00+00:00"


@pytest.mark.parametrize(
    "policy,expected",
    [
        ("newer_wins", "newer"),
        ("older_wins", "older"),
        ("manual_review", "manual_review"),
        ("no_expiry", "no_expiry"),
    ],
)
def test_update_policies(policy, expected):
    assert evaluate_update_policy(OLD, NEW, policy) == expected


def test_equal_timestamps_require_manual_review():
    assert evaluate_update_policy(OLD, OLD) == "manual_review"


def test_invalid_update_policy():
    with pytest.raises(ValueError):
        evaluate_update_policy(OLD, NEW, "random_policy")


def test_invalid_timestamp():
    with pytest.raises(ValueError):
        evaluate_update_policy("not-a-date", NEW)


# --------------------------------------------------
# 4. Severity calculation: 4 cases
# --------------------------------------------------

@pytest.mark.parametrize(
    "kind,confidence_a,confidence_b,expected",
    [
        ("critical", 0.2, 0.2, "critical"),
        ("relationship", 0.5, 0.5, "high"),
        ("fact", 0.95, 0.95, "high"),
        ("fact", 0.2, 0.4, "low"),
    ],
)
def test_severity(kind, confidence_a, confidence_b, expected):
    assert calculate_severity(
        kind,
        confidence_a,
        confidence_b,
    ) == expected


def test_medium_severity():
    assert calculate_severity("fact", 0.7, 0.7) == "medium"


# --------------------------------------------------
# 5. Fact contradiction detection
# --------------------------------------------------

def test_detect_opposite_facts(setup_engine):
    graph, engine = setup_engine

    graph.add_fact(
        "The service is enabled.",
        confidence=0.95,
        metadata={
            "subject": "service",
            "value": "enabled",
            "update_policy": "manual_review",
        },
    )

    graph.add_fact(
        "The service is disabled.",
        confidence=0.95,
        metadata={
            "subject": "service",
            "value": "disabled",
            "update_policy": "manual_review",
        },
    )

    reports = engine.detect_fact_contradictions()

    assert len(reports) == 1
    assert reports[0]["conflict_type"] == "fact_contradiction"
    assert reports[0]["severity"] == "high"


def test_different_subjects_are_not_conflicting(setup_engine):
    graph, engine = setup_engine

    graph.add_fact(
        "Service A is enabled.",
        metadata={"subject": "service_a", "value": "enabled"},
    )

    graph.add_fact(
        "Service B is disabled.",
        metadata={"subject": "service_b", "value": "disabled"},
    )

    assert engine.detect_fact_contradictions() == []


def test_different_non_opposite_values_are_not_conflicting(setup_engine):
    graph, engine = setup_engine

    graph.add_fact(
        "Service is active.",
        metadata={"subject": "service", "value": "active"},
    )

    graph.add_fact(
        "Service is pending.",
        metadata={"subject": "service", "value": "pending"},
    )

    assert engine.detect_fact_contradictions() == []


def test_missing_subject_is_not_a_contradiction(setup_engine):
    graph, engine = setup_engine

    graph.add_fact("Service is enabled.", metadata={"value": "enabled"})
    graph.add_fact("Service is disabled.", metadata={"value": "disabled"})

    assert engine.detect_fact_contradictions() == []


def test_missing_value_is_not_a_contradiction(setup_engine):
    graph, engine = setup_engine

    graph.add_fact(
        "Service is enabled.",
        metadata={"subject": "service"},
    )

    graph.add_fact(
        "Service is disabled.",
        metadata={"subject": "service"},
    )

    assert engine.detect_fact_contradictions() == []


def test_fact_evidence_is_preserved_in_report(setup_engine):
    graph, engine = setup_engine

    graph.add_fact(
        "Service is enabled.",
        evidence=["source A"],
        metadata={"subject": "service", "value": "enabled"},
    )

    graph.add_fact(
        "Service is disabled.",
        evidence=["source B"],
        metadata={"subject": "service", "value": "disabled"},
    )

    report = engine.detect_fact_contradictions()[0]

    evidence = [
        fact["evidence"]
        for fact in report["facts"]
    ]

    assert ["source A"] in evidence
    assert ["source B"] in evidence


# --------------------------------------------------
# 6. Relationship contradictions
# --------------------------------------------------

def test_self_dependency_is_detected(setup_engine):
    graph, engine = setup_engine

    fact_id = graph.add_fact("A knowledge fact")
    graph.add_relationship(fact_id, fact_id, "depends_on")

    reports = engine.detect_relationship_contradictions()

    assert any(
        "itself" in report["reason"]
        for report in reports
    )


def test_dependency_cycle_is_detected(setup_engine):
    graph, engine = setup_engine

    first = graph.add_fact("Fact A")
    second = graph.add_fact("Fact B")

    graph.add_relationship(first, second, "depends_on")
    graph.add_relationship(second, first, "requires")

    reports = engine.detect_relationship_contradictions()

    assert any(
        "Circular dependency" in report["reason"]
        for report in reports
    )


def test_non_dependency_relationship_is_not_a_cycle(setup_engine):
    graph, engine = setup_engine

    first = graph.add_fact("Fact A")
    second = graph.add_fact("Fact B")

    graph.add_relationship(first, second, "supports")
    graph.add_relationship(second, first, "related_to")

    assert engine.detect_relationship_contradictions() == []


# --------------------------------------------------
# 7. Dependency impact analysis
# --------------------------------------------------

def test_affected_dependent_fact_is_identified(setup_engine):
    graph, engine = setup_engine

    base = graph.add_fact("Base fact")
    dependent = graph.add_fact("Dependent fact")

    graph.add_relationship(
        dependent,
        base,
        "depends_on",
    )

    affected = engine.find_affected_dependencies([base])

    assert dependent in [fact["id"] for fact in affected]


def test_unrelated_fact_is_not_affected(setup_engine):
    graph, engine = setup_engine

    base = graph.add_fact("Base fact")
    unrelated = graph.add_fact("Unrelated fact")

    affected = engine.find_affected_dependencies([base])

    assert unrelated not in [fact["id"] for fact in affected]


def test_multi_level_dependencies_are_identified(setup_engine):
    graph, engine = setup_engine

    base = graph.add_fact("Base fact")
    middle = graph.add_fact("Middle fact")
    top = graph.add_fact("Top fact")

    graph.add_relationship(middle, base, "depends_on")
    graph.add_relationship(top, middle, "requires")

    affected = engine.find_affected_dependencies([base])

    affected_ids = {fact["id"] for fact in affected}

    assert middle in affected_ids
    assert top in affected_ids


# --------------------------------------------------
# 8. Missing information
# --------------------------------------------------

def test_missing_information_is_separate_from_contradiction(setup_engine):
    graph, engine = setup_engine

    fact_id = graph.add_fact(
        "A fact without structured metadata."
    )

    missing = engine.detect_missing_information()

    assert len(missing) == 1
    assert missing[0]["fact_id"] == fact_id
    assert missing[0]["classification"] == "missing_information"

    assert engine.detect_fact_contradictions() == []


def test_complete_metadata_has_no_missing_information(setup_engine):
    graph, engine = setup_engine

    graph.add_fact(
        "A complete fact.",
        metadata={
            "subject": "example",
            "value": "enabled",
        },
    )

    assert engine.detect_missing_information() == []


# --------------------------------------------------
# 9. Outdated information policies
# --------------------------------------------------

def test_newer_information_policy_is_reported(setup_engine):
    graph, engine = setup_engine

    graph.add_fact(
        "Service is enabled.",
        metadata={
            "subject": "service",
            "value": "enabled",
            "update_policy": "newer_wins",
        },
    )

    graph.add_fact(
        "Service is disabled.",
        metadata={
            "subject": "service",
            "value": "disabled",
        },
    )

    reports = engine.detect_outdated_information()

    assert len(reports) == 1
    assert reports[0]["conflict_type"] == "outdated_information"
    assert reports[0]["update_policy_result"] in {"newer", "older"}


def test_manual_review_does_not_choose_authority(setup_engine):
    graph, engine = setup_engine

    graph.add_fact(
        "Version one.",
        metadata={
            "subject": "version",
            "value": "one",
            "update_policy": "manual_review",
        },
    )

    graph.add_fact(
        "Version two.",
        metadata={
            "subject": "version",
            "value": "two",
        },
    )

    assert engine.detect_outdated_information() == []


# --------------------------------------------------
# 10. Structured report persistence
# --------------------------------------------------

def test_analyze_saves_report(setup_engine):
    graph, engine = setup_engine

    graph.add_fact(
        "System is enabled.",
        metadata={"subject": "system", "value": "enabled"},
    )

    graph.add_fact(
        "System is disabled.",
        metadata={"subject": "system", "value": "disabled"},
    )

    result = engine.analyze()

    assert result["report_id"] > 0
    assert result["summary"]["total"] >= 1

    stored = engine.report_store.get(result["report_id"])

    assert stored is not None
    assert stored["status"] == "open"


def test_report_status_can_be_updated(setup_engine):
    graph, engine = setup_engine

    result = engine.analyze()

    assert engine.report_store.update_status(
        result["report_id"],
        "reviewed",
    )

    stored = engine.report_store.get(result["report_id"])

    assert stored["status"] == "reviewed"


def test_invalid_report_status(setup_engine):
    graph, engine = setup_engine

    result = engine.analyze()

    with pytest.raises(ValueError):
        engine.report_store.update_status(
            result["report_id"],
            "unknown",
        )


def test_missing_report_returns_none(setup_engine):
    graph, engine = setup_engine

    assert engine.report_store.get(999999) is None


def test_report_history_is_available(setup_engine):
    graph, engine = setup_engine

    engine.analyze()
    engine.analyze()

    assert len(engine.report_store.list_all()) == 2


# --------------------------------------------------
# 11. Input validation
# --------------------------------------------------

def test_invalid_dependency_depth(tmp_path):
    graph = KnowledgeGraph(tmp_path / "graph.db")

    try:
        with pytest.raises(ValueError):
            ContradictionEngine(
                graph,
                dependency_depth=0,
            )
    finally:
        graph.close()