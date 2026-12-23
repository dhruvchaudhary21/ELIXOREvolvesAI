import pytest

from elixor.knowledge_graph import KnowledgeGraph
from elixor.sekr import ELIXORSEKR, RepairRejectedError


@pytest.fixture
def setup(tmp_path):
    graph = KnowledgeGraph(tmp_path / "knowledge.db")

    sekr = ELIXORSEKR(
        graph,
        db_path=tmp_path / "sekr.db",
        evidence_threshold=0.60,
    )

    yield graph, sekr

    sekr.close()
    graph.close()


def add_fact(graph, content="Original fact", confidence=0.3):
    return graph.add_fact(
        content,
        evidence=["original evidence"],
        confidence=confidence,
        metadata={"evidence_quality": 0.2},
    )


def make_proposal(sekr, fact_id, **overrides):
    options = {
        "fact_id": fact_id,
        "replacement_content": "Corrected fact",
        "evidence": ["Reliable source A"],
        "evidence_quality": 0.95,
        "impact": 0.8,
        "repair_cost": 1.0,
        "replacement_confidence": 0.95,
        "reason": "Correction supported by evidence.",
        "supported": True,
    }

    options.update(overrides)

    return sekr.generate_candidate(**options)


# 1. Reliability and assessment tests

def test_assess_reliability(setup):
    graph, sekr = setup
    fact_id = add_fact(graph)

    result = sekr.assess_reliability(fact_id)

    assert result["unreliable"] is True
    assert result["reliability"] >= 0


def test_reliable_fact(setup):
    graph, sekr = setup

    fact_id = graph.add_fact(
        "Reliable knowledge",
        evidence=["source A", "source B", "source C"],
        confidence=0.99,
        metadata={"evidence_quality": 1.0},
    )

    assert sekr.assess_reliability(fact_id)["unreliable"] is False


def test_missing_fact_assessment(setup):
    graph, sekr = setup

    with pytest.raises(KeyError):
        sekr.assess_reliability("missing")


def test_evidence_quality_validation(setup):
    graph, sekr = setup

    fact_id = add_fact(graph)

    with pytest.raises(ValueError):
        sekr.generate_candidate(
            fact_id,
            "New fact",
            ["source"],
            evidence_quality=1.5,
        )


@pytest.mark.parametrize("confidence", [-0.1, 1.1])
def test_invalid_replacement_confidence(setup, confidence):
    graph, sekr = setup
    fact_id = add_fact(graph)

    with pytest.raises(ValueError):
        make_proposal(
            sekr,
            fact_id,
            replacement_confidence=confidence,
        )


# 2. Dependency tests

def test_dependency_analysis(setup):
    graph, sekr = setup

    base = add_fact(graph, "Base")
    dependent = add_fact(graph, "Dependent")

    graph.add_relationship(dependent, base, "depends_on")

    results = sekr.analyze_dependencies(base)

    assert dependent in [item["id"] for item in results]


def test_unrelated_fact_not_in_dependencies(setup):
    graph, sekr = setup

    base = add_fact(graph, "Base")
    unrelated = add_fact(graph, "Unrelated")

    results = sekr.analyze_dependencies(base)

    assert unrelated not in [item["id"] for item in results]


def test_multi_level_dependency_analysis(setup):
    graph, sekr = setup

    first = add_fact(graph, "First")
    second = add_fact(graph, "Second")
    third = add_fact(graph, "Third")

    graph.add_relationship(second, first, "depends_on")
    graph.add_relationship(third, second, "requires")

    results = sekr.analyze_dependencies(first)
    ids = {item["id"] for item in results}

    assert second in ids
    assert third in ids


def test_dependency_analysis_missing_node(setup):
    graph, sekr = setup

    with pytest.raises(KeyError):
        sekr.analyze_dependencies("missing")


# 3. Candidate generation tests

def test_generate_candidate(setup):
    graph, sekr = setup
    fact_id = add_fact(graph)

    proposal = make_proposal(sekr, fact_id)

    assert proposal["fact_id"] == fact_id
    assert proposal["replacement_content"] == "Corrected fact"


def test_empty_replacement_rejected(setup):
    graph, sekr = setup
    fact_id = add_fact(graph)

    with pytest.raises(ValueError):
        make_proposal(sekr, fact_id, replacement_content=" ")


def test_non_list_evidence_rejected(setup):
    graph, sekr = setup
    fact_id = add_fact(graph)

    with pytest.raises(TypeError):
        make_proposal(sekr, fact_id, evidence="not a list")


@pytest.mark.parametrize("cost", [-1, -0.5])
def test_negative_repair_cost_rejected(setup, cost):
    graph, sekr = setup
    fact_id = add_fact(graph)

    with pytest.raises(ValueError):
        make_proposal(sekr, fact_id, repair_cost=cost)


# 4. Ranking tests

def test_rank_candidate(setup):
    graph, sekr = setup
    fact_id = add_fact(graph)

    proposal = make_proposal(sekr, fact_id)
    ranking = sekr.rank_candidate(proposal)

    assert 0 <= ranking["score"] <= 1


def test_higher_evidence_improves_score(setup):
    graph, sekr = setup
    fact_id = add_fact(graph)

    low = make_proposal(sekr, fact_id, evidence_quality=0.2)
    high = make_proposal(sekr, fact_id, evidence_quality=0.9)

    assert (
        sekr.rank_candidate(high)["score"]
        > sekr.rank_candidate(low)["score"]
    )


def test_lower_cost_improves_score(setup):
    graph, sekr = setup
    fact_id = add_fact(graph)

    cheap = make_proposal(sekr, fact_id, repair_cost=1)
    expensive = make_proposal(sekr, fact_id, repair_cost=9)

    assert (
        sekr.rank_candidate(cheap)["score"]
        > sekr.rank_candidate(expensive)["score"]
    )


def test_zero_cost_is_valid(setup):
    graph, sekr = setup
    fact_id = add_fact(graph)

    proposal = make_proposal(sekr, fact_id, repair_cost=0)

    assert sekr.rank_candidate(proposal)["cost_efficiency"] == 1


# 5. Simulation tests

def test_supported_proposal_passes_simulation(setup):
    graph, sekr = setup
    fact_id = add_fact(graph)

    proposal = make_proposal(sekr, fact_id)

    assert sekr.simulate(proposal)["accepted"] is True


def test_unsupported_proposal_is_rejected(setup):
    graph, sekr = setup
    fact_id = add_fact(graph)

    proposal = make_proposal(sekr, fact_id, supported=False)

    assert sekr.simulate(proposal)["accepted"] is False


def test_proposal_without_evidence_is_rejected(setup):
    graph, sekr = setup
    fact_id = add_fact(graph)

    proposal = make_proposal(sekr, fact_id, evidence=[])

    assert sekr.simulate(proposal)["accepted"] is False


def test_low_quality_evidence_is_rejected(setup):
    graph, sekr = setup
    fact_id = add_fact(graph)

    proposal = make_proposal(
        sekr,
        fact_id,
        evidence_quality=0.2,
    )

    assert sekr.simulate(proposal)["accepted"] is False


def test_changed_original_fact_invalidates_proposal(setup):
    graph, sekr = setup
    fact_id = add_fact(graph)

    proposal = make_proposal(sekr, fact_id)

    graph.update_fact(fact_id, content="Changed elsewhere")

    result = sekr.simulate(proposal)

    assert result["accepted"] is False


# 6. Repair application tests

def test_apply_repair(setup):
    graph, sekr = setup
    fact_id = add_fact(graph)

    proposal = make_proposal(sekr, fact_id)
    result = sekr.apply_repair(proposal)

    assert result["accepted"] is True
    assert graph.get_fact(fact_id)["content"] == "Corrected fact"


def test_rejected_repair_does_not_change_knowledge(setup):
    graph, sekr = setup
    fact_id = add_fact(graph)

    proposal = make_proposal(
        sekr,
        fact_id,
        supported=False,
    )

    result = sekr.apply_repair(proposal)

    assert result["accepted"] is False
    assert graph.get_fact(fact_id)["content"] == "Original fact"


def test_previous_evidence_is_preserved(setup):
    graph, sekr = setup
    fact_id = add_fact(graph)

    proposal = make_proposal(sekr, fact_id)
    sekr.apply_repair(proposal)

    evidence = graph.get_fact(fact_id)["evidence"]

    assert "original evidence" in evidence
    assert "Reliable source A" in evidence


def test_previous_version_is_stored(setup):
    graph, sekr = setup
    fact_id = add_fact(graph)

    proposal = make_proposal(sekr, fact_id)
    sekr.apply_repair(proposal)

    versions = sekr.get_versions(fact_id)

    assert len(versions) == 1
    assert versions[0]["old_content"] == "Original fact"


def test_repair_history_is_stored(setup):
    graph, sekr = setup
    fact_id = add_fact(graph)

    proposal = make_proposal(sekr, fact_id)
    sekr.apply_repair(proposal)

    history = sekr.get_history(fact_id)

    assert len(history) == 1
    assert history[0]["decision"] == "accepted"


# 7. Rollback tests

def test_rollback_restores_original_knowledge(setup):
    graph, sekr = setup
    fact_id = add_fact(graph)

    proposal = make_proposal(sekr, fact_id)
    sekr.apply_repair(proposal)

    assert sekr.rollback(fact_id) is True
    assert graph.get_fact(fact_id)["content"] == "Original fact"


def test_rollback_without_version_returns_false(setup):
    graph, sekr = setup
    fact_id = add_fact(graph)

    assert sekr.rollback(fact_id) is False


def test_rollback_preserves_original_evidence(setup):
    graph, sekr = setup
    fact_id = add_fact(graph)

    proposal = make_proposal(sekr, fact_id)
    sekr.apply_repair(proposal)
    sekr.rollback(fact_id)

    assert graph.get_fact(fact_id)["evidence"] == ["original evidence"]


def test_rollback_conflict_is_rejected(setup):
    graph, sekr = setup
    fact_id = add_fact(graph)

    proposal = make_proposal(sekr, fact_id)
    sekr.apply_repair(proposal)

    graph.update_fact(fact_id, content="Independent later change")

    with pytest.raises(RepairRejectedError):
        sekr.rollback(fact_id)


def test_rollback_decision_is_recorded(setup):
    graph, sekr = setup
    fact_id = add_fact(graph)

    proposal = make_proposal(sekr, fact_id)
    sekr.apply_repair(proposal)
    sekr.rollback(fact_id)

    history = sekr.get_history(fact_id)

    assert history[0]["decision"] == "rolled_back"


# 8. Explanation and configuration tests

def test_explanation_contains_ranking(setup):
    graph, sekr = setup
    fact_id = add_fact(graph)

    proposal = make_proposal(sekr, fact_id)
    explanation = sekr.explain(proposal)

    assert "ranking" in explanation
    assert "simulation" in explanation


def test_invalid_evidence_threshold(tmp_path):
    graph = KnowledgeGraph(tmp_path / "graph.db")

    try:
        with pytest.raises(ValueError):
            ELIXORSEKR(
                graph,
                db_path=tmp_path / "repair.db",
                evidence_threshold=2,
            )
    finally:
        graph.close()


def test_invalid_maximum_cost(tmp_path):
    graph = KnowledgeGraph(tmp_path / "graph.db")

    try:
        with pytest.raises(ValueError):
            ELIXORSEKR(
                graph,
                db_path=tmp_path / "repair.db",
                maximum_cost=0,
            )
    finally:
        graph.close()


def test_multiple_repairs_create_multiple_versions(setup):
    graph, sekr = setup
    fact_id = add_fact(graph)

    first = make_proposal(
        sekr,
        fact_id,
        replacement_content="Correction one",
    )
    sekr.apply_repair(first)

    second = make_proposal(
        sekr,
        fact_id,
        replacement_content="Correction two",
    )
    sekr.apply_repair(second)

    assert len(sekr.get_versions(fact_id)) == 2


def test_accepted_proposal_has_audit_details(setup):
    graph, sekr = setup
    fact_id = add_fact(graph)

    proposal = make_proposal(sekr, fact_id)
    sekr.apply_repair(proposal)

    history = sekr.get_history(fact_id)

    assert history[0]["details"]["algorithm"] == "ELIXOR-SEKR"