"""The change-detection rules and the CI gate."""

import subprocess
from pathlib import Path

import changes as ci
import pytest


@pytest.mark.parametrize(
    "paths, parts",
    [
        ([".benchmarks/baselines/main.json", ".benchmarks/baselines/main/some-cpu.json"], ""),
        (
            [".benchmarks/baselines/main.json", "scripts/benchmark_compare.py"],
            "lint test e2e bench bench-baseline",
        ),
        (["README.md", "docs/spec/tech.md", "docs/RELEASING.md", ".vibe/spec.json"], ""),
        ([".github/workflows/release.yml"], "lint"),
        (["tests/test_changes.py"], "lint test"),
        (["scripts/selftest.sh"], "e2e"),
        (["bench/test_sample_benchmark.py"], "lint e2e bench bench-baseline"),
        (["action.yml"], "test bench bench-baseline"),
        ([".github/workflows/ci.yml"], "lint test e2e bench bench-baseline"),
        (["uv.lock"], "lint test e2e bench bench-baseline"),
        (["some/new/file.txt"], "lint test e2e bench bench-baseline"),
        ([], "lint test e2e bench bench-baseline"),
    ],
)
def test_changed_files_select_parts(paths, parts):
    assert ci.select(paths) == set(parts.split())


@pytest.mark.parametrize(
    "event, base",
    [
        ("workflow_dispatch", None),
        ("pull_request", None),
        ("pull_request", "0" * 40),
        ("pull_request", "no-such-ref"),
    ],
)
def test_unknown_comparison_runs_everything(event, base):
    assert ci.detect(event, base) == set(ci.PARTS)


def test_push_never_runs_the_pr_only_benchmarks():
    assert ci.detect("push", None) == {"lint", "test", "e2e"}


def _needs(results, **outputs):
    needs = {part: {"result": results.get(part, "success")} for part in ci.PARTS}
    needs["changes"] = {
        "result": results.get("changes", "success"),
        "outputs": dict.fromkeys(ci.PARTS, "true") | outputs,
    }
    return needs


@pytest.mark.parametrize(
    "needs, passes",
    [
        (_needs({}), True),
        (_needs({"bench": "skipped"}, bench="false"), True),
        (_needs(dict.fromkeys(ci.PARTS, "skipped"), **dict.fromkeys(ci.PARTS, "false")), True),
        (_needs({"bench": "skipped"}), False),
        (_needs({"bench-baseline": "failure"}), False),
        (_needs({"test": "skipped"}, test=""), False),
        (_needs({"test": "failure"}, test="false"), False),
        (_needs({"e2e": "cancelled"}), False),
        (_needs({"changes": "failure"}), False),
        ({}, False),
    ],
)
def test_gate(needs, passes):
    assert (ci.gate(needs) == []) is passes


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A repository with one commit; returns a git runner."""
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "t")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "t@example.com")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")

    def git(*args):
        return subprocess.run(
            ["git", *args], check=True, capture_output=True, text=True
        ).stdout.strip()

    git("init", "-q", "-b", "pr", str(tmp_path / "work"))
    monkeypatch.chdir(tmp_path / "work")
    _commit(git, "code.py", "x = 1\n")
    return git


def _commit(git, path, text):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(text, encoding="utf-8")
    git("add", "-A")
    git("commit", "-qm", path)
    return git("rev-parse", "HEAD")


BASELINE = ".benchmarks/baselines/main.json"


def test_baseline_commit_alone_skips_every_job(repo, monkeypatch, tmp_path, capsys):
    _commit(repo, BASELINE, "{}")
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "out"))
    assert ci.main(["detect", "--event", "pull_request", "--base", "HEAD^1"]) == 0
    assert set((tmp_path / "out").read_text().split()) == {f"{part}=false" for part in ci.PARTS}


def test_moved_file_reports_both_paths(repo):
    repo("mv", "code.py", "moved.py")
    repo("commit", "-qm", "move")
    Path("new").write_text("untracked", encoding="utf-8")
    assert set(ci.changed_paths("HEAD^", worktree=False)) == {"code.py", "moved.py"}
    assert "new" in ci.changed_paths("HEAD^", worktree=True)
