import pytest

import agent
import skill_loader


def test_skill_files_load():
    skills = skill_loader.read_skills()
    assert set(skills) == {"find-products", "compare-products", "place-order", "view-orders", "delete-order"}
    for name, skill in skills.items():
        assert name in skill_loader.describe(skills)
        assert agent.load_skill.invoke({"name": name}) == skill["instructions"]


def test_only_listed_skills_can_be_read():
    assert agent.load_skill.invoke({"name": "../../.env"}).startswith("No skill named")


def test_broken_skill_file_is_reported(tmp_path):
    (tmp_path / "bad").mkdir()
    (tmp_path / "bad" / "SKILL.md").write_text("no header")
    with pytest.raises(ValueError, match="SKILL.md"):
        skill_loader.read_skills(tmp_path)
