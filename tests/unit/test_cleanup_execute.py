"""Write-tier guardrails of `cleanup execute`.

`cleanup execute` is the one command that deletes user files, so its safety
properties are asserted here rather than left to a prose contract:

* without `--confirm` it deletes nothing at all (dry run),
* a path the rule base classifies as CRITICAL is never deleted, even when a
  hand-edited plan file claims it is approved,
* a path that is no longer recommended for deletion (e.g. it now classifies
  as MOVE) is skipped, not deleted,
* only items the plan marked `Approved` are touched.

The rule base is replaced with a controlled one so the test does not depend
on which platform it runs on (the real rule files are covered by
test_rule_schema.py and test_rules.py).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from storops.core import cleanup, rules
from storops.core.models import Rule


def _rule(rule_id: str, path: str, **kwargs) -> Rule:
    defaults = dict(
        id=rule_id,
        application="Test App",
        category="application-cache",
        path_patterns=(path,),
        cleanup_risk="low",
        confidence=1.0,
        owner="user",
        purpose="test fixture",
        deletable=True,
        migratable=False,
        migration_method=None,
        migration_config_hint=None,
        migration_requires_app_closed=False,
        cleanup_consequence="Regenerated on next use.",
        notes=None,
    )
    defaults.update(kwargs)
    return Rule(**defaults)


def _write_plan(tmp_path: Path, items: list[dict]) -> str:
    plan_file = tmp_path / "plan.json"
    plan_file.write_text(json.dumps({"Items": items}), encoding="utf-8")
    return str(plan_file)


def _approved(path: str, size_bytes: int = 10) -> dict:
    return {"Path": path, "SizeBytes": size_bytes, "Approved": True, "Application": "Test App"}


def _install_rules(monkeypatch, rule_list: list[Rule]) -> None:
    monkeypatch.setattr(rules, "load_rules", lambda *args, **kwargs: rule_list)


def test_execute_without_confirm_deletes_nothing(tmp_path, monkeypatch):
    target = tmp_path / "cache"
    target.mkdir()
    (target / "file.bin").write_bytes(b"x" * 10)
    _install_rules(monkeypatch, [_rule("test-cache", str(target))])
    plan_file = _write_plan(tmp_path, [_approved(str(target))])

    assert cleanup.execute(plan_file, confirm=False) is None
    assert (target / "file.bin").exists()


def test_execute_deletes_an_approved_deletable_path(tmp_path, monkeypatch):
    target = tmp_path / "cache"
    target.mkdir()
    payload = target / "file.bin"
    payload.write_bytes(b"x" * 10)
    _install_rules(monkeypatch, [_rule("test-cache", str(target))])
    plan_file = _write_plan(tmp_path, [_approved(str(target), size_bytes=10)])

    result = cleanup.execute(plan_file, confirm=True)

    assert result is not None
    assert [r.status for r in result.results] == ["deleted"]
    assert result.reclaimed_bytes == 10
    assert not payload.exists()


def test_execute_refuses_a_critical_path_even_if_the_plan_approves_it(tmp_path, monkeypatch):
    target = tmp_path / "system"
    target.mkdir()
    payload = target / "important.bin"
    payload.write_bytes(b"x" * 10)
    _install_rules(
        monkeypatch,
        [_rule("test-critical", str(target), deletable=True, cleanup_risk="critical")],
    )
    plan_file = _write_plan(tmp_path, [_approved(str(target))])

    result = cleanup.execute(plan_file, confirm=True)

    assert result is not None
    assert [r.status for r in result.results] == ["skipped"]
    assert "refused" in (result.results[0].detail or "")
    assert payload.exists()


def test_execute_skips_a_path_that_is_no_longer_recommended_for_deletion(tmp_path, monkeypatch):
    target = tmp_path / "models"
    target.mkdir()
    payload = target / "weights.bin"
    payload.write_bytes(b"x" * 10)
    # migratable, not deletable -> the deterministic recommendation is MOVE.
    _install_rules(
        monkeypatch,
        [_rule("test-models", str(target), deletable=False, migratable=True, migration_method="manual")],
    )
    plan_file = _write_plan(tmp_path, [_approved(str(target))])

    result = cleanup.execute(plan_file, confirm=True)

    assert result is not None
    assert [r.status for r in result.results] == ["skipped"]
    assert "no longer recommended" in (result.results[0].detail or "")
    assert payload.exists()


def test_execute_only_touches_approved_items(tmp_path, monkeypatch):
    approved = tmp_path / "approved"
    approved.mkdir()
    (approved / "a.bin").write_bytes(b"x" * 4)
    rejected = tmp_path / "rejected"
    rejected.mkdir()
    (rejected / "b.bin").write_bytes(b"x" * 4)
    _install_rules(monkeypatch, [_rule("test-cache", str(tmp_path / "*"))])
    plan_file = _write_plan(
        tmp_path,
        [_approved(str(approved)), {"Path": str(rejected), "SizeBytes": 4, "Approved": False}],
    )

    result = cleanup.execute(plan_file, confirm=True)

    assert result is not None
    assert [r.status for r in result.results] == ["deleted"]
    assert not (approved / "a.bin").exists()
    assert (rejected / "b.bin").exists()


def test_execute_on_a_missing_plan_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        cleanup.execute(str(tmp_path / "nope.json"), confirm=True)
