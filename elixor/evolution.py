"""
Evolution controller for ELIXOREvolvesAI.
"""

from dataclasses import dataclass, asdict
from datetime import datetime, timezone

from typing import Any


@dataclass
class EvolutionState:
    """
    Tracks the current evolution state.
    """

    version: int = 1
    proposals: int = 0
    last_proposal: str | None = None


class EvolutionController:
    """
    Manages reviewable evolution proposals.
    """

    def __init__(self):

        self.state = EvolutionState()

    def propose(
        self,
        reason: str,
        change: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """
        Create an evolution proposal.
        """

        if not reason.strip():
            raise ValueError("Reason cannot be empty.")

        self.state.proposals += 1

        timestamp = datetime.now(
            timezone.utc
        ).isoformat()

        self.state.last_proposal = timestamp

        return {
            "status": "proposed",
            "applied": False,
            "reason": reason,
            "change": change or {},
            "timestamp": timestamp,
            "state": asdict(self.state)
        }

    def snapshot(self) -> dict[str, Any]:
        """
        Return the current evolution state.
        """

        return asdict(self.state)