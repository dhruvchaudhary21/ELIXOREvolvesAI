"""
Verification engine interface.
"""

from abc import ABC, abstractmethod
from typing import Any


class VerificationEngine(ABC):
    """
    Interface for future verification algorithms.
    """

    @abstractmethod
    def verify(
        self,
        item: Any,
        context: Any = None
    ) -> dict[str, Any]:
        """
        Return a structured verification result.
        """

        raise NotImplementedError