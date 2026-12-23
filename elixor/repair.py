"""
Self-repair engine interface.
"""

from abc import ABC, abstractmethod
from typing import Any


class SelfRepairEngine(ABC):
    """
    Interface for future controlled self-repair mechanisms.
    """

    @abstractmethod
    def propose_repair(
        self,
        issue: Any,
        context: Any = None
    ) -> dict[str, Any]:
        """
        Propose a repair without automatically applying it.
        """

        raise NotImplementedError