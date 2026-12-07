"""The read and plan tiers must never touch the user's files.

`scan` / `inspect` / `search` / `identify` and the two `plan` subcommands are
the commands an agent is told to run freely, without asking the user first.
That promise is only credible if it is checked, so this test snapshots a
directory tree, runs the read-tier commands against it, and asserts the tree
is unchanged afterwards.

Plan-tier commands do write a plan file -- into the StorOps work directory,
never into the scanned tree. `cleanup plan` sizes every probe path on the real
machine (that is its job), so the plan-tier test swaps in a fake backend and
redirects the work directory to a tmp path: it checks where the writes go,
without walking the developer's home directory.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from storops import cli, platform as platform_pkg
from storops.core.models import Entry


def _snapshot(root: Path) -> dict[str, tuple[int, int]]:
    """Map every file under `root` to (size, mtime_ns)."""
    return {
        str(path): (path.stat().st_size, path.stat().st_mtime_ns)
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


class _EmptyBackend:
    """A scan backend that reports no reclaimable size, so `cleanup plan`
    finishes instantly and writes an empty plan."""

    name = "Fake"

    def scan(self, path, **kwargs):
        return []

    def top_entries(self, path, **kwargs):
        return []

    def path_size(self, path, *, admin=False):
        return Entry(full_name=path, is_folder=True, size_bytes=0, allocated_bytes=0)

    def advice(self):
        return None

    def take_warnings(self):
        return []


@pytest.fixture()
def tree(tmp_path):
    root = tmp_path / "userdata"
    (root / "big").mkdir(parents=True)
    (root / "big" / "blob.bin").write_bytes(b"x" * 4096)
    (root / "notes.txt").write_text("hello", encoding="utf-8")
    return root


def test_read_tier_commands_do_not_modify_the_scanned_tree(tree, capsys):
    before = _snapshot(tree)

    for argv in (
        ["scan", str(tree), "--json"],
        ["inspect", str(tree), "--json"],
        ["search", str(tree), "--folders", "--max-depth", "2", "--json"],
        ["identify", str(tree / "notes.txt"), "--json"],
        # An unmatched path classifies as critical, so `migrate plan` refuses
        # it (exit 5) -- the point is that nothing on disk changed.
        ["migrate", "plan", str(tree), str(tree / "moved"), "--json"],
    ):
        exit_code = cli.main(argv)
        capsys.readouterr()  # drain stdout/stderr between commands
        assert exit_code in (0, 4, 5), f"{argv} exited {exit_code}"

    assert _snapshot(tree) == before


def test_cleanup_plan_writes_only_into_the_work_directory(tree, tmp_path, monkeypatch, capsys):
    work_dir = tmp_path / "work"
    work_dir.mkdir()
    monkeypatch.setattr(platform_pkg, "get_work_dir", lambda: str(work_dir))
    monkeypatch.setattr(platform_pkg, "get_scan_backend", lambda: _EmptyBackend())
    before = _snapshot(tree)

    assert cli.main(["cleanup", "plan", "--json"]) == 0
    capsys.readouterr()

    assert _snapshot(tree) == before
    assert [p.name for p in work_dir.iterdir()] == ["storops-cleanup-plan.json"]
