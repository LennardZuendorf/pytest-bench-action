"""compare: base, run in real git repositories with a trivial benchmark command."""

import json
import subprocess
from pathlib import Path

import benchmark_ab as ab
import pytest
from benchmark_baseline import baseline_text

RUN = "cat numbers.json > results.json"
SAVED = ".benchmarks/baselines/main/test-cpu-x86-64-4-linux.json"


def payload(mins: dict, *, rounds: int = 5, cpu: str = "Test CPU", python: str = "3.14.0") -> dict:
    return {
        "machine_info": {
            "node": "runner-1",
            "system": "Linux",
            "python_version": python,
            "cpu": {"brand_raw": cpu, "arch": "X86_64", "count": 4},
        },
        "benchmarks": [
            {
                "name": name,
                "fullname": f"b.py::{name}",
                "stats": {"min": low, "mean": low * 2, "rounds": rounds, "data": [low] * rounds},
            }
            for name, low in mins.items()
        ],
    }


class Repo:
    """A bare origin and a clone that is checked out like the action does it."""

    def __init__(self, tmp_path: Path, monkeypatch):
        self.tmp, self.patch = tmp_path, monkeypatch
        self.origin, self.dev = tmp_path / "origin", tmp_path / "dev"
        self.git("init", "-q", "--bare", "-b", "main", str(self.origin), cwd=tmp_path)
        self.git("init", "-q", "-b", "main", str(self.dev), cwd=tmp_path)
        self.git("remote", "add", "origin", self.origin.as_uri())
        self.labels: list[str] = []
        self.head_repo = "me/project"
        self.runs = 0

    def git(self, *args, cwd=None):
        return subprocess.run(
            ["git", *args], cwd=cwd or self.dev, check=True, capture_output=True, text=True
        ).stdout.strip()

    def commit(self, files: dict) -> str:
        for name, content in files.items():
            path = self.dev / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content if isinstance(content, str) else json.dumps(content))
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "change")
        return self.git("rev-parse", "HEAD")

    def pull_request(self, base: dict, head: dict):
        """Push ``base`` to main and ``head`` to the PR branch, then merge like GitHub."""
        self.base = self.commit(base)
        self.git("push", "-q", "origin", "main")
        self.git("switch", "-q", "-c", "feature/x")
        self.head = self.commit(head)
        self.git("push", "-q", "origin", "feature/x")
        self.merge()

    def merge(self):
        self.git("switch", "-q", "--detach", "main")
        self.git("merge", "-q", "--no-ff", "-m", "merge", self.head)
        self.sha = self.git("rev-parse", "HEAD")
        self.git("push", "-q", "-f", "origin", f"{self.sha}:refs/pull/1/merge")

    def tip(self) -> str:
        return self.git("rev-parse", "feature/x", cwd=self.origin)

    def saved(self, commit: str) -> dict:
        return json.loads(self.git("show", f"{commit}:{SAVED}", cwd=self.origin))

    def run(self, event="pull_request", **env):
        """Return (exit code, outputs, report) of one run of the action's script."""
        self.runs += 1
        temp = self.tmp / f"run{self.runs}"
        work = temp / "workspace"
        work.mkdir(parents=True)
        self.git("init", "-q", cwd=work)
        self.git("remote", "add", "origin", self.origin.as_uri(), cwd=work)
        self.git("fetch", "-q", "--depth=2", "origin", self.sha, cwd=work)
        self.git("checkout", "-q", "--detach", self.sha, cwd=work)
        repo = {"full_name": self.head_repo}
        event_file = temp / "event.json"
        event_file.write_text(
            json.dumps(
                {
                    "pull_request": {
                        "head": {"sha": self.head, "ref": "feature/x", "repo": repo},
                        "base": {"ref": "main"},
                        "labels": [{"name": label} for label in self.labels],
                    }
                }
                if event == "pull_request"
                else {}
            )
        )
        values = {
            "GITHUB_EVENT_NAME": event,
            "GITHUB_EVENT_PATH": str(event_file),
            "GITHUB_OUTPUT": str(temp / "output"),
            "GITHUB_STEP_SUMMARY": str(temp / "summary.md"),
            "GITHUB_REPOSITORY": "me/project",
            "GITHUB_REF_NAME": "main",
            "GITHUB_SHA": self.sha,
            "RUNNER_TEMP": str(temp),
            "BENCH_BASE_REF": "",
            "BENCH_DATA_PATH": "",
            "BENCH_SETUP_COMMAND": "",
            "BENCH_PRE_COMMAND": "",
            "BENCH_RUN_COMMAND": RUN,
            "BENCH_RESULTS_FILE": "results.json",
            "BENCH_TOLERANCE": "20",
            "BENCH_UPDATE_TOLERANCE": "5",
            "BENCH_MIN_ROUNDS": "3",
            "BENCH_BASELINES_DIR": ".benchmarks/baselines",
            "BENCH_OVERRIDE_LABEL": "benchmark-override",
        }
        for name, value in (values | env).items():
            self.patch.setenv(name, value)
        self.patch.chdir(work)
        code = ab.main()
        lines = (temp / "output").read_text().splitlines()
        outputs = dict(line.split("=", 1) for line in lines)
        report = Path(outputs["report"]).read_text()
        assert (temp / "summary.md").read_text() == report
        return code, outputs, report


@pytest.fixture
def repo(tmp_path, monkeypatch):
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "t")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "t@example.com")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    # A venv with pip takes seconds; one test below makes real ones.
    monkeypatch.setattr(ab, "make_venv", lambda path: None)
    return Repo(tmp_path, monkeypatch)


def numbers(mins, **kwargs):
    return {"numbers.json": payload(mins, **kwargs)}


def test_first_pull_request_passes_and_saves_results(repo):
    repo.pull_request(numbers({"a": 1.0}), numbers({"a": 1.2, "new": 1.0}))
    code, out, report = repo.run()
    assert (code, out["verdict"], out["regression-detected"]) == (0, "pass", "false")
    assert out["node"] == "runner-1"
    assert "First results for this CPU" in report
    assert "| `b.py::new` | - | 1.0000s | - | new |" in report
    assert "| `b.py::a` | 1.0000s | 1.2000s | +20.0% | ok |" in report

    commit = out["baseline-commit"]
    assert out["baseline-updated"] == "true"
    assert commit == repo.tip()
    log = repo.git("log", "-1", "--format=%P|%an|%cn|%s", commit, cwd=repo.origin)
    assert log == (
        f"{repo.head}|github-actions[bot]|github-actions[bot]|"
        'chore(benchmark): save results for branch "main" (Test CPU) [skip ci]'
    )
    assert repo.git("diff", "--name-only", repo.head, commit, cwd=repo.origin) == SAVED
    saved = repo.saved(commit)
    assert saved["baseline_info"]["branch"] == "main"
    assert "data" not in saved["benchmarks"][0]["stats"]


@pytest.mark.parametrize(
    "head, row",
    [
        ({"a": 1.3, "b": 1.0}, "| `b.py::a` | 1.0000s | 1.3000s | +30.0% | **slower** |"),
        ({"b": 1.0}, "| `b.py::a` | 1.0000s | - | - | **removed** |"),
    ],
    ids=["slower", "removed"],
)
def test_regression_fails_and_is_not_saved(repo, head, row):
    repo.pull_request(numbers({"a": 1.0, "b": 1.0}), numbers(head))
    code, out, report = repo.run()
    assert (code, out["verdict"], out["regression-detected"]) == (1, "regression", "true")
    assert (out["waived"], out["baseline-commit"], out["baseline-updated"]) == (
        "false",
        "",
        "false",
    )
    assert row in report
    assert repo.tip() == repo.head


def test_label_waives_a_regression_and_saves_it(repo):
    repo.pull_request(numbers({"a": 1.0}), numbers({"a": 2.0}))
    repo.labels = ["benchmark-override"]
    code, out, report = repo.run()
    assert (code, out["verdict"]) == (1, "regression")
    assert (out["waived"], out["regression-overridden"]) == ("true", "true")
    assert out["baseline-commit"] == repo.tip() != repo.head
    assert "waived by the `benchmark-override` label" in report


def test_label_waives_an_invalid_result_but_never_saves_it(repo):
    repo.pull_request(numbers({"a": 1.0}), numbers({"a": 1.0}, rounds=1))
    repo.labels = ["benchmark-override"]
    code, out, report = repo.run()
    assert (code, out["verdict"], out["waived"]) == (3, "invalid", "true")
    assert out["regression-overridden"] == "false"
    assert "invalid" in report
    assert repo.tip() == repo.head


@pytest.mark.parametrize(
    "head, reason",
    [
        (payload({"a": 1.0}, cpu="Other CPU"), "different hardware"),
        (payload({"a": 1.0}, python="3.13.0"), "different Python versions"),
        (payload({"a": 1.0}, rounds=2), "fewer than 3 rounds on head"),
        (payload({"a": float("nan")}), "head has an unusable time"),
        (payload({"a": 0.0}), "head has an unusable time"),
        (payload({"other": 1.0}), "no benchmark in common"),
        (payload({}), "no benchmark in common"),
        ({**payload({}), "benchmarks": payload({"a": 1.0})["benchmarks"] * 2}, "more than once"),
        ({**payload({"a": 1.0}), "machine_info": {}}, "does not say which hardware"),
        ("not json", "head results file `results.json` is missing or unreadable"),
        ({"benchmarks": [{"name": "a"}]}, "missing or unreadable"),
    ],
    ids=[
        "hardware",
        "python",
        "rounds",
        "nan",
        "zero",
        "no-common",
        "empty",
        "duplicate",
        "no-machine",
        "not-json",
        "malformed",
    ],
)
def test_unusable_results_are_invalid(repo, head, reason):
    repo.pull_request(numbers({"a": 1.0}), {"numbers.json": head})
    code, out, report = repo.run()
    assert (code, out["verdict"], out["waived"]) == (3, "invalid", "false")
    assert (out["regression-detected"], out["baseline-commit"]) == ("false", "")
    assert reason in report
    assert repo.tip() == repo.head


@pytest.mark.parametrize("side", ["base", "head"])
@pytest.mark.parametrize(
    "variable, step",
    [
        ("BENCH_SETUP_COMMAND", "setup-command"),
        ("BENCH_PRE_COMMAND", "pre-benchmark-command"),
        ("BENCH_RUN_COMMAND", "benchmark-run-command"),
    ],
)
def test_failed_command_names_side_and_step(repo, side, variable, step):
    repo.pull_request(
        numbers({"a": 1.0}) | {"state": "broken" if side == "base" else "fine"},
        {"state": "broken" if side == "head" else "fine"},
    )
    # The pipe hides the failure unless pipefail is set.
    command = f"grep -q fine state | cat; {RUN}"
    code, out, report = repo.run(**{variable: command})
    assert (code, out["verdict"]) == (3, "invalid")
    assert f"`{step}` failed on {side}" in report


def test_results_file_in_the_repository_is_not_taken_for_a_measurement(repo):
    files = numbers({"a": 1.0}) | {"results.json": payload({"a": 1.0})}
    repo.pull_request(files, {"x": ""})
    code, _, report = repo.run(BENCH_RUN_COMMAND="true")
    assert code == 3
    assert "base results file `results.json` is missing or unreadable" in report


@pytest.mark.parametrize(
    "head_files, path, valid",
    [
        ({"data/x": "2"}, "data", False),
        ({"data/x": "2"}, "./data/", False),
        ({"code": "2"}, "data", True),
        ({"code": "2"}, "nope", False),
    ],
    ids=["changed", "changed-dot-path", "unchanged", "missing-folder"],
)
def test_changed_test_data_is_invalid(repo, head_files, path, valid):
    repo.pull_request(numbers({"a": 1.0}) | {"data/x": "1"}, head_files)
    code, _, report = repo.run(BENCH_DATA_PATH=path)
    assert code == (0 if valid else 3)
    assert ("`data-path`" in report) is not valid


def test_merge_commit_of_another_head_is_invalid(repo):
    repo.pull_request(numbers({"a": 1.0}), {"x": ""})
    repo.head = repo.base
    code, _, report = repo.run()
    assert code == 3
    assert "is not the merge of the pull request head" in report


def test_plain_commit_on_a_pull_request_is_invalid(repo):
    repo.pull_request(numbers({"a": 1.0}), {"x": ""})
    repo.sha = repo.head
    assert repo.run()[0] == 3


def test_first_commit_needs_a_base_ref(repo):
    repo.sha = repo.commit(numbers({"a": 1.0}))
    repo.git("push", "-q", "origin", "main")
    code, _, report = repo.run(event="schedule")
    assert code == 3
    assert "set `base-ref`" in report


def test_push_compares_with_the_first_parent_and_saves_nothing(repo):
    repo.commit(numbers({"a": 1.0}))
    repo.sha = repo.commit(numbers({"a": 2.0}))
    repo.git("push", "-q", "origin", "main")
    code, out, report = repo.run(event="push")
    assert (code, out["baseline-commit"]) == (1, "")
    assert "only a pull request saves results" in report


@pytest.mark.parametrize("kind", ["tag", "branch", "sha"])
def test_base_ref_replaces_the_first_parent(repo, kind):
    old = repo.commit(numbers({"a": 1.0}))
    repo.git("tag", "-a", "v1.0", "-m", "release")
    repo.git("branch", "old")
    for _ in range(3):
        repo.sha = repo.commit(numbers({"a": 2.0}) | {"x": str(_)})
    repo.git("push", "-q", "origin", "main", "old", "v1.0")
    ref = {"tag": "v1.0", "branch": "old", "sha": old}[kind]
    code, _, report = repo.run(event="schedule", BENCH_BASE_REF=ref)
    assert code == 1
    assert old[:9] in report
    assert repo.run(event="schedule")[0] == 0


def test_unknown_base_ref_is_invalid(repo):
    repo.pull_request(numbers({"a": 1.0}), {"x": ""})
    code, _, report = repo.run(BENCH_BASE_REF="--upload-pack=touch pwned")
    assert code == 3
    assert "cannot be fetched" in report


def test_drift_is_shown_and_never_decides(repo):
    saved = baseline_text(payload({"a": 0.5}), "main")
    repo.pull_request(numbers({"a": 1.0}) | {SAVED: saved}, {"x": ""})
    code, out, report = repo.run()
    assert code == 0
    assert "| `b.py::a` | 500.00ms | 1.0000s | +100.0% |" in report
    assert repo.saved(out["baseline-commit"])["benchmarks"][0]["stats"]["min"] == 1.0


@pytest.mark.parametrize("before", [0.97, 1.04])
def test_current_results_on_the_head_are_not_committed_again(repo, before):
    saved = baseline_text(payload({"a": before}), "main")
    repo.pull_request(numbers({"a": 1.0}), {SAVED: saved})
    code, out, report = repo.run()
    assert (code, out["baseline-commit"], out["baseline-updated"]) == (0, "", "false")
    assert "already up to date" in report
    # The base has no saved results yet, so there is nothing to show drift against.
    assert "First results for this CPU" in report
    assert repo.tip() == repo.head


@pytest.mark.parametrize("saved", [{"a": 1.0, "b": 1.0}, {"a": 1.1}, {"a": 0.9}, None])
def test_outdated_results_on_the_head_are_replaced(repo, saved):
    text = "broken" if saved is None else baseline_text(payload(saved), "main")
    repo.pull_request(numbers({"a": 1.0}), {SAVED: text})
    _, out, _ = repo.run()
    assert out["baseline-updated"] == "true"
    assert repo.saved(out["baseline-commit"])["benchmarks"][0]["stats"]["min"] == 1.0


def test_next_run_after_a_save_commits_nothing(repo):
    repo.pull_request(numbers({"a": 1.0}), {"x": ""})
    repo.head = repo.run()[1]["baseline-commit"]
    repo.git("fetch", "-q", "origin")
    repo.merge()
    code, out, _ = repo.run()
    assert (code, out["baseline-commit"]) == (0, "")
    assert repo.tip() == repo.head


def test_rerun_reports_the_commit_of_the_first_attempt(repo):
    repo.pull_request(numbers({"a": 1.0}), {"x": ""})
    first = repo.run()[1]["baseline-commit"]
    code, out, _ = repo.run()
    assert (code, out["baseline-commit"], out["baseline-updated"]) == (0, first, "false")
    assert repo.tip() == first


@pytest.mark.parametrize("change", ["moved", "deleted", "read-only"])
def test_failed_push_is_a_warning(repo, change, capsys):
    repo.pull_request(numbers({"a": 1.0}), {"x": ""})
    if change == "moved":
        repo.git("switch", "-q", "feature/x")
        moved = repo.commit({"code": "newer"})
        repo.git("push", "-q", "origin", "feature/x")
    elif change == "deleted":
        repo.git("push", "-q", "origin", ":feature/x")
    else:
        hook = repo.origin / "hooks" / "pre-receive"
        hook.write_text("#!/bin/sh\necho denied >&2\nexit 1\n")
        hook.chmod(0o755)
    code, out, report = repo.run()
    assert (code, out["baseline-commit"], out["baseline-updated"]) == (0, "", "false")
    assert "::warning::" in capsys.readouterr().out
    assert "Results not saved" in report
    if change == "moved":
        assert repo.tip() == moved
    elif change == "deleted":
        assert "feature/x" not in repo.git("branch", cwd=repo.origin)


@pytest.mark.parametrize("head_repo", ["someone/fork", None])
def test_fork_pull_request_commits_nothing(repo, head_repo):
    repo.pull_request(numbers({"a": 1.0}), {"x": ""})
    repo.head_repo = head_repo
    code, out, report = repo.run()
    assert (code, out["baseline-commit"], out["baseline-updated"]) == (0, "", "false")
    assert "fork" in report
    assert repo.tip() == repo.head


def test_each_side_runs_in_its_own_worktree_and_venv(repo, monkeypatch, tmp_path):
    monkeypatch.undo()
    for name in ("GIT_AUTHOR", "GIT_COMMITTER"):
        monkeypatch.setenv(f"{name}_NAME", "t")
        monkeypatch.setenv(f"{name}_EMAIL", "t@example.com")
    monkeypatch.setenv("PYTHONPATH", "/nowhere")
    repo.pull_request(numbers({"a": 1.0}), {"x": ""})
    log = tmp_path / "log"
    code, _, _ = repo.run(
        BENCH_SETUP_COMMAND=(
            'echo "$(python -c "import sys; print(sys.prefix)")'
            f'|$VIRTUAL_ENV|$(pwd)|${{PYTHONPATH-unset}}" >> {log}; python -m pip --version'
        )
    )
    assert code == 0
    base, head = (line.split("|") for line in log.read_text().splitlines())
    for prefix, venv, _, pythonpath in (base, head):
        assert prefix == venv
        assert pythonpath == "unset"
    assert base[0] != head[0]
    assert base[2] != head[2]


def test_values_from_results_cannot_forge_outputs_or_table_cells(repo):
    data = payload({"a|b`c\nd": 1.0})
    data["machine_info"]["node"] = "x\nverdict=forged"
    repo.pull_request({"numbers.json": data}, {"x": ""})
    _, out, report = repo.run()
    assert out["verdict"] == "pass"
    assert out["node"] == "x verdict=forged"
    assert "| `b.py::a\\|b'c d` |" in report


@pytest.mark.parametrize(
    "variable, value",
    [
        ("BENCH_TOLERANCE", "nan"),
        ("BENCH_TOLERANCE", "-1"),
        ("BENCH_UPDATE_TOLERANCE", "five"),
        ("BENCH_MIN_ROUNDS", "0"),
        ("BENCH_BASELINES_DIR", "../elsewhere"),
        ("BENCH_BASELINES_DIR", "/abs"),
    ],
)
def test_bad_input_stops_without_a_verdict(repo, variable, value):
    repo.pull_request(numbers({"a": 1.0}), {"x": ""})
    with pytest.raises(SystemExit, match="::error::"):
        repo.run(**{variable: value})
