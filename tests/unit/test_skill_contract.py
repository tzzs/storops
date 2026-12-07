"""The agent contract in SKILL.md must match the CLI that exists.

SKILL.md is the only text an agent loads to learn how to drive StorOps, so it
is exactly the kind of prose that rots silently: rename a subcommand and the
contract keeps telling agents to run something that no longer exists. This
test makes that rot a CI failure.

It also asserts the skill frontmatter the loader needs, and that every
top-level CLI command is mentioned somewhere in the contract -- so a new
capability cannot ship without the agent-facing contract knowing about it.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from storops import cli

SKILL_MD = Path(__file__).resolve().parents[2] / "SKILL.md"

if not SKILL_MD.exists():
    pytest.skip("SKILL.md is not present in this checkout", allow_module_level=True)


def _command_paths(parser) -> set[tuple[str, ...]]:
    """Every valid command path in the CLI, e.g. ("cleanup",), ("cleanup", "plan")."""
    paths: set[tuple[str, ...]] = set()

    def walk(p, prefix: tuple[str, ...] = ()) -> None:
        for action in p._actions:
            # Subparsers are the only action whose `choices` is a mapping of
            # name -> ArgumentParser; `choices=["low", ...]` (e.g. --max-risk)
            # is a plain list and is not a command.
            if not isinstance(getattr(action, "choices", None), dict):
                continue
            for name, subparser in action.choices.items():
                paths.add(prefix + (name,))
                walk(subparser, prefix + (name,))

    walk(parser)
    return paths


def _is_valid(path: tuple[str, ...], valid: set[tuple[str, ...]]) -> bool:
    return any(candidate[: len(path)] == path for candidate in valid)


def test_skill_frontmatter_has_name_and_description():
    text = SKILL_MD.read_text(encoding="utf-8")
    frontmatter = text.split("---", 2)[1]
    assert re.search(r"^name:\s*\S+", frontmatter, re.MULTILINE)
    assert re.search(r"^description:\s*\S+", frontmatter, re.MULTILINE)


def test_every_command_the_contract_mentions_exists():
    text = SKILL_MD.read_text(encoding="utf-8")
    valid = _command_paths(cli.build_parser())
    problems = []
    for span in re.findall(r"`([^`]+)`", text):
        for match in re.finditer(r"storops\s+([a-z][a-z-]*)(?:\s+([a-z][a-z-]*))?", span):
            path = tuple(word for word in match.groups() if word)
            if not _is_valid(path, valid):
                problems.append(f"`{span.strip()}` -> unknown command {' '.join(path)!r}")
    assert not problems, "SKILL.md documents commands that do not exist:\n" + "\n".join(problems)


def test_every_top_level_command_is_documented():
    text = SKILL_MD.read_text(encoding="utf-8")
    documented = {
        word
        for span in re.findall(r"`([^`]+)`", text)
        for word in re.findall(r"storops\s+([a-z][a-z-]*)", span)
    }
    top_level = {path[0] for path in _command_paths(cli.build_parser()) if len(path) == 1}
    assert top_level <= documented, (
        f"top-level command(s) missing from the agent contract: {sorted(top_level - documented)}"
    )
