from elixor.knowledge_graph import KnowledgeGraph
from elixor.experience_learning import ExperienceLearningEngine


def main():
    knowledge_graph = KnowledgeGraph(
        "elixor/data/phase3_knowledge.db"
    )

    engine = ExperienceLearningEngine(
        "elixor/data/phase3_experiences.db",
        knowledge_graph=knowledge_graph,
    )

    # Create a related knowledge graph fact.
    related_id = knowledge_graph.add_fact(
        "Python troubleshooting and debugging",
        evidence=["ELIXOREvolvesAI synthetic example"],
        confidence=0.95,
        allow_duplicate=True,
    )

    synthetic_experiences = [
        (
            "Python program has a ModuleNotFoundError",
            "Checked the virtual environment and installed the missing package",
            "SUCCESS", "PASS",
            "Check the active Python environment before installing packages.",
            None,
        ),
        (
            "Python program has an indentation error",
            "Corrected the inconsistent indentation",
            "SUCCESS", "PASS",
            "Use consistent indentation throughout Python blocks.",
            None,
        ),
        (
            "Python application cannot connect to SQLite",
            "Checked the database file path and connection configuration",
            "SUCCESS", "PASS",
            "Verify the database path and connection settings.",
            None,
        ),
        (
            "Python API returns an unexpected response",
            "Inspected the response status and JSON body",
            "SUCCESS", "PASS",
            "Inspect the HTTP status code and response body when debugging APIs.",
            None,
        ),
        (
            "Python tests fail after a code change",
            "Ran the failing test independently and inspected the traceback",
            "SUCCESS", "PASS",
            "Reproduce a failing test independently before changing code.",
            None,
        ),
        (
            "Python JSON parser reports invalid syntax",
            "Validated the JSON structure and corrected trailing commas",
            "SUCCESS", "PASS",
            "Validate JSON syntax and remove invalid trailing commas.",
            None,
        ),
        (
            "Python list contains duplicate elements",
            "Used a set to identify unique values",
            "SUCCESS", "PASS",
            "Use a set when uniqueness is required and element order is not important.",
            None,
        ),
        (
            "Python dictionary key is missing",
            "Used dictionary get and checked whether the key exists",
            "SUCCESS", "PASS",
            "Check dictionary keys before accessing potentially missing values.",
            None,
        ),
        (
            "Python application runs slowly on large input",
            "Profiled the slow operation before optimizing",
            "SUCCESS", "PASS",
            "Profile performance before selecting an optimization.",
            None,
        ),
        (
            "Python file cannot be found",
            "Printed the current working directory and checked the path",
            "SUCCESS", "PASS",
            "Check the current working directory and use a verified file path.",
            None,
        ),
        (
            "Python package installation fails",
            "Used pip with the active Python interpreter",
            "SUCCESS", "PASS",
            "Use python -m pip to install into the selected Python environment.",
            None,
        ),
        (
            "Python function returns None unexpectedly",
            "Checked all return branches",
            "SUCCESS", "PASS",
            "Inspect every control-flow branch for a missing return statement.",
            None,
        ),
        (
            "Python database contains repeated records",
            "Added a unique constraint and checked existing records",
            "SUCCESS", "PASS",
            "Use database constraints to enforce record uniqueness.",
            None,
        ),
        (
            "Python program encounters a type error",
            "Inspected input types and validated arguments",
            "SUCCESS", "PASS",
            "Validate input types at important system boundaries.",
            None,
        ),
        (
            "Python program produces incorrect arithmetic",
            "Added unit tests for boundary cases",
            "SUCCESS", "PASS",
            "Test arithmetic with normal, boundary, and invalid inputs.",
            None,
        ),
        (
            "Python program has an indentation error",
            "Mixed tabs and spaces without checking the file",
            "FAILURE", "PASS",
            None,
            "Inconsistent indentation",
        ),
        (
            "Python program has an indentation error",
            "Repeatedly changed indentation without running tests",
            "FAILURE", "PASS",
            None,
            "Inconsistent indentation",
        ),
        (
            "Python package installation fails",
            "Installed the package into a different Python environment",
            "FAILURE", "PASS",
            None,
            "Wrong Python environment",
        ),
        (
            "Python API returns an unexpected response",
            "Assumed every HTTP response was successful",
            "FAILURE", "PASS",
            None,
            "Missing HTTP status validation",
        ),
        (
            "Python application cannot connect to SQLite",
            "Assumed the database file existed without checking its path",
            "UNKNOWN", "UNVERIFIED",
            None,
            "Unchecked database path",
        ),
    ]

    print("\n========== INSERTING 20 EXPERIENCES ==========")

    for index, item in enumerate(synthetic_experiences):
        problem, solution, outcome, verification, lesson, mistake = item

        # The first verified successful example is connected
        # to the Phase 2 knowledge graph.
        fact_id = (
            related_id
            if index == 0
            else None
        )

        experience_id = engine.record_experience(
            problem=problem,
            attempted_solution=solution,
            outcome=outcome,
            verification_status=verification,
            evidence=[
                f"Synthetic demonstration record {index + 1}"
            ],
            lesson=lesson,
            mistake=mistake,
            related_fact_id=fact_id,
        )

        print(f"{index + 1:02d}. Stored {experience_id}")

    print("\n========== NEW PROBLEM ==========")

    new_problem = (
        "My Python application cannot find an installed package."
    )

    print("New problem:", new_problem)

    print("\n========== SIMILAR EXPERIENCES ==========")

    similar = engine.retrieve_similar(
        new_problem,
        limit=5,
    )

    for experience in similar:
        print(
            f"\nProblem: {experience['problem']}"
            f"\nOutcome: {experience['outcome']}"
            f"\nVerification: {experience['verification_status']}"
            f"\nSimilarity: {experience['similarity']}"
            f"\nTrusted: {experience['trusted']}"
        )

    print("\n========== RECOMMENDED VERIFIED LESSONS ==========")

    recommendations = engine.recommend_lessons(
        new_problem,
        limit=5,
    )

    for recommendation in recommendations:
        print("\nPrevious problem:")
        print(recommendation["previous_problem"])

        print("Previous solution:")
        print(recommendation["previous_solution"])

        print("Reusable lesson:")
        print(recommendation["verified_lesson"])

        print("Evidence:")
        print(recommendation["evidence"])

    print("\n========== RELIABILITY ==========")
    print(engine.reliability_score(new_problem))

    print("\n========== RECURRING MISTAKES ==========")
    print(engine.recurring_mistakes())

    print("\n========== ENGINE STATISTICS ==========")
    print(engine.statistics())

    print("\n========== KNOWLEDGE GRAPH ==========")
    print(knowledge_graph.statistics())

    engine.close()
    knowledge_graph.close()


if __name__ == "__main__":
    main()