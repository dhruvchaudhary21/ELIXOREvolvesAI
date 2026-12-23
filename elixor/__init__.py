"""
ELIXOREvolvesAI package.
"""

from .core import ELIXOR
from .knowledge import KnowledgeStore
from .experience import ExperienceManager
from .contradiction import ContradictionDetector
from .repair import SelfRepairEngine
from .verification import VerificationEngine
from .evolution import EvolutionController
from .logger import ExecutionLogger
from .knowledge_graph import KnowledgeGraph, DuplicateFactError
from elixor.knowledge_graph import KnowledgeGraph
from elixor import KnowledgeGraph


__all__ = [
    "ELIXOR",
    "KnowledgeStore",
    "ExperienceManager",
    "ContradictionDetector",
    "SelfRepairEngine",
    "VerificationEngine",
    "EvolutionController",
    "ExecutionLogger",
]