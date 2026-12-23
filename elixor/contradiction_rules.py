from datetime import datetime, timezone


OPPOSITE_PAIRS = {
    frozenset(("true", "false")),
    frozenset(("yes", "no")),
    frozenset(("enabled", "disabled")),
    frozenset(("active", "inactive")),
    frozenset(("valid", "invalid")),
    frozenset(("available", "unavailable")),
    frozenset(("supported", "unsupported")),
}


def normalize(value: str) -> str:
    return " ".join(value.lower().strip().split())


def are_opposites(first: str, second: str) -> bool:
    return frozenset((normalize(first), normalize(second))) in OPPOSITE_PAIRS


def parse_timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)

    return parsed


def evaluate_update_policy(
    old_timestamp: str,
    new_timestamp: str,
    policy: str = "newer_wins",
) -> str:
    """
    Returns:
      newer_wins: new information supersedes old information.
      older_wins: old information remains authoritative.
      manual_review: no automatic decision.
      no_expiry: timestamps do not determine authority.
    """

    if policy not in {
        "newer_wins",
        "older_wins",
        "manual_review",
        "no_expiry",
    }:
        raise ValueError(f"Unsupported update policy: {policy}")

    if policy == "manual_review":
        return "manual_review"

    if policy == "no_expiry":
        return "no_expiry"

    old_date = parse_timestamp(old_timestamp)
    new_date = parse_timestamp(new_timestamp)

    if new_date == old_date:
        return "manual_review"

    if policy == "newer_wins":
        return "newer" if new_date > old_date else "older"

    return "older" if old_date > new_date else "newer"


def calculate_severity(
    conflict_type: str,
    confidence_a: float,
    confidence_b: float,
) -> str:
    """
    Transparent severity rules.

    Severity reflects the conflict category and confidence
    of the evidence, not a probability of being correct.
    """

    if conflict_type == "critical":
        return "critical"

    if conflict_type == "relationship":
        return "high"

    combined = (confidence_a + confidence_b) / 2

    if combined >= 0.9:
        return "high"

    if combined >= 0.6:
        return "medium"

    return "low"