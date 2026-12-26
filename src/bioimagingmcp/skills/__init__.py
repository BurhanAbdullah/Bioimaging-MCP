"""Workflow guides in the SKILL.md format, for the built-in agent and other AI tools."""
from __future__ import annotations

import re
from dataclasses import dataclass
from importlib import resources
from pathlib import Path


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    keywords: str
    body: str
    text: str


def load_skills() -> list[Skill]:
    skills = []
    for folder in sorted(resources.files(__package__).iterdir(), key=lambda item: item.name):
        source = folder / "SKILL.md"
        if not source.is_file():
            continue
        text = source.read_text(encoding="utf-8")
        _, header, body = text.split("---\n", 2)
        meta = dict(line.split(": ", 1) for line in header.splitlines() if ": " in line)
        skills.append(Skill(meta["name"], meta["description"], meta.get("keywords", ""), body.strip(), text))
    return skills


def match_skill(question: str, skills: list[Skill]) -> Skill | None:
    for skill in skills:
        if skill.keywords and re.search(skill.keywords, question.lower()):
            return skill
    return None


def install_skills(target: str | Path) -> list[Path]:
    """Copy each guide to <target>/<name>/SKILL.md, leaving existing files alone."""
    written = []
    root = Path(target).expanduser()
    for skill in load_skills():
        destination = root / f"bioimaging-{skill.name}" / "SKILL.md"
        if destination.exists():
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(skill.text, encoding="utf-8")
        written.append(destination)
    return written
