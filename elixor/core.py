"""
Central ELIXOR intelligence system.
"""

from pathlib import Path
from typing import Any

from .knowledge import KnowledgeStore
from .experience import ExperienceManager
from .evolution import EvolutionController
from .logger import ExecutionLogger


class ELIXOR:
    """
    Central orchestration class for ELIXOREvolvesAI.
    """

    def __init__(
        self,
        data_dir: str | Path = "elixor/data"
    ):

        self.data_dir = Path(data_dir)

        self.data_dir.mkdir(
            parents=True,
            exist_ok=True
        )

        db_path = self.data_dir / "elixor.db"

        # Initialize components.

        self.knowledge = KnowledgeStore(db_path)

        self.experiences = ExperienceManager(db_path)

        self.evolution = EvolutionController()

        self.logger = ExecutionLogger(db_path)

        self.logger.log(
            "system_initialized",
            {"database": str(db_path)}
        )

    def add_knowledge(
        self,
        key: str,
        value: Any,
        overwrite: bool = True
    ) -> int:
        """
        Add information to the knowledge store.
        """

        record_id = self.knowledge.add(
            key,
            value,
            overwrite=overwrite
        )

        self.logger.log(
            "knowledge_added",
            {
                "key": key,
                "record_id": record_id
            }
        )

        return record_id

    def get_knowledge(self, key: str) -> Any | None:
        """
        Retrieve stored information.
        """

        value = self.knowledge.get(key)

        self.logger.log(
            "knowledge_retrieved",
            {
                "key": key,
                "found": value is not None
            }
        )

        return value

    def remember_experience(
        self,
        description: str,
        outcome: Any
    ) -> int:
        """
        Save a previous experience.
        """

        record_id = self.experiences.record(
            description,
            outcome
        )

        self.logger.log(
            "experience_recorded",
            {"record_id": record_id}
        )

        return record_id

    def export_knowledge(
        self,
        destination: str | Path
    ) -> Path:
        """
        Export knowledge to JSON.
        """

        path = self.knowledge.export_json(destination)

        self.logger.log(
            "knowledge_exported",
            {"path": str(path)}
        )

        return path

    def import_knowledge(
        self,
        source: str | Path,
        overwrite: bool = True
    ) -> int:
        """
        Import knowledge from JSON.
        """

        count = self.knowledge.import_json(
            source,
            overwrite=overwrite
        )

        self.logger.log(
            "knowledge_imported",
            {"count": count}
        )

        return count