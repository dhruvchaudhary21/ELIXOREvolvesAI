"""
Contradiction detection interface.
"""

from abc import ABC, abstractmethod
from typing import Any


class ContradictionDetector(ABC):
    """
    Abstract interface for detecting contradictory information.
    """

    @abstractmethod
    def detect(
        self,
        statement: Any,
        context: Any = None
    ) -> list[str]:
        """
        Return a list describing detected contradictions.
        """

        raise NotImplementedError