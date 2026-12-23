"""
ELIXOREvolvesAI main application.
"""

from pathlib import Path

from elixor import ELIXOR


def main():

    print("=" * 55)
    print("       ELIXOREVOLVESAI - PHASE 1")
    print("       Core Foundation")
    print("=" * 55)

    # Initialize the AI system.

    data_directory = (
        Path(__file__).parent
        / "elixor"
        / "data"
    )

    ai = ELIXOR(data_directory)

    print("\n[1] ELIXOR initialized successfully.")

    # Add knowledge.

    ai.add_knowledge(
        "python",
        {
            "category": "programming_language",
            "difficulty": "beginner",
            "description": "Python is a programming language."
        }
    )

    print("\n[2] Knowledge added successfully.")

    # Retrieve knowledge.

    knowledge = ai.get_knowledge("python")

    print("\n[3] Retrieved knowledge:")

    print(knowledge)

    # Record experience.

    ai.remember_experience(
        "First ELIXOR execution",
        {
            "success": True,
            "phase": 1
        }
    )

    print("\n[4] Experience recorded.")

    # Display experience history.

    print("\n[5] Recent experiences:")

    for experience in ai.experiences.recent(5):

        print(experience)

    # Display evolution state.

    print("\n[6] Evolution state:")

    print(ai.evolution.snapshot())

    # Export knowledge.

    ai.export_knowledge(
        data_directory / "knowledge_backup.json"
    )

    print("\n[7] Knowledge exported successfully.")

    print("\nELIXOREvolvesAI Phase 1 execution completed.")

    print("=" * 55)


if __name__ == "__main__":
    main()