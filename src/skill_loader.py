"""Loads the agent's skills from agent-skills/<name>/SKILL.md.

The model always sees each skill's name and description. It reads the full instructions
with the load_skill tool only when it needs them.
"""

from pathlib import Path

SKILLS_DIR = Path(__file__).parent / "agent-skills"


def read_skills(folder: Path = SKILLS_DIR) -> dict[str, dict[str, str]]:
    """Return {name: {"description", "instructions"}} for every SKILL.md in the folder."""
    skills = {}
    for path in sorted(folder.glob("*/SKILL.md")):
        parts = path.read_text(encoding="utf-8-sig").split("---", 2)
        if len(parts) != 3 or parts[0].strip():
            raise ValueError(f"{path} must start with name and description between --- lines.")
        fields = dict(line.split(":", 1) for line in parts[1].splitlines() if ":" in line)
        name = fields.get("name", "").strip()
        description = fields.get("description", "").strip()
        if not name or not description:
            raise ValueError(f"{path} needs a name and a description.")
        if name in skills:
            raise ValueError(f"{path} uses the name {name}, which another skill already has.")
        skills[name] = {"description": description, "instructions": parts[2].strip()}
    return skills


def describe(skills: dict[str, dict[str, str]]) -> str:
    return "\n".join(f"- {name}: {skill['description']}" for name, skill in skills.items())
