def calculate_metrics(original, ground_truth, repaired):
    """
    Compare a strategy's resulting knowledge with known ground truth.
    """

    total = len(ground_truth)

    if total == 0:
        raise ValueError("Benchmark requires at least one fact.")

    corrected = sum(
        original.get(key) != ground_truth[key]
        and repaired.get(key) == ground_truth[key]
        for key in ground_truth
    )

    incorrect_after = sum(
        repaired.get(key) != ground_truth[key]
        for key in ground_truth
    )

    changed_nodes = sum(
        original.get(key) != repaired.get(key)
        for key in original
    )

    collateral_changes = sum(
        original.get(key) != repaired.get(key)
        and original.get(key) == ground_truth[key]
        for key in ground_truth
    )

    return {
        "correction_accuracy": round(
            (total - incorrect_after) / total, 4
        ),
        "corrections": corrected,
        "repair_cost": changed_nodes,
        "changed_nodes": changed_nodes,
        "collateral_changes": collateral_changes,
        "rejected_proposals": 0,
    }


def run_benchmark():
    ground_truth = {
        "python": "Python is a programming language.",
        "networkx": "NetworkX is a Python graph library.",
        "sqlite": "SQLite is a relational database.",
        "learning": "Machine learning is a branch of AI.",
        "verified": "Verification checks whether claims are supported.",
    }

    original = {
        "python": "Python is a programming language.",
        "networkx": "NetworkX is a database.",
        "sqlite": "SQLite is a relational database.",
        "learning": "Machine learning is a branch of AI.",
        "verified": "Verification checks whether claims are supported.",
    }

    # Strategy A: do nothing.
    no_repair = original.copy()

    # Strategy B: rebuild every node from the supplied reference.
    full_rebuild = ground_truth.copy()

    # Strategy C: selectively correct the known unreliable node.
    selective = original.copy()
    selective["networkx"] = ground_truth["networkx"]

    strategies = {
        "No repair": no_repair,
        "Full rebuilding": full_rebuild,
        "Selective repair": selective,
    }

    print("\n=== ELIXOR-SEKR BENCHMARK ===")

    results = {}

    for name, output in strategies.items():
        metrics = calculate_metrics(
            original,
            ground_truth,
            output,
        )

        results[name] = metrics

        print(f"\n{name}")
        for metric, value in metrics.items():
            print(f"  {metric}: {value}")

    return results


if __name__ == "__main__":
    run_benchmark()