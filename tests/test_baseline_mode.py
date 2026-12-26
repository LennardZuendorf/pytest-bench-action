"""Runs the `compare: baseline` steps of action.yml after the benchmarks, in order.

Shell steps and the comment script run for real; the GitHub API and the commit
action are stand-ins. action.yml is read as text, because PyYAML is not a dependency.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path
from types import SimpleNamespace

import pytest
from conftest import REPO_ROOT, make_results

ACTION = (REPO_ROOT / "action.yml").read_text(encoding="utf-8")
STEPS = re.findall(r"    - name: .*\n(?:(?!    - name: ).*\n)*", ACTION)
FIRST = next(i for i, step in enumerate(STEPS) if "- name: Extract node\n" in step)

NODE_STAND_IN = """
const api = JSON.parse(process.env.API_WORKS);
const seen = { created: [], deleted: [], summary: '', warnings: [] };
const call = (action) => async (args) => {
  if (!api) throw new Error('Resource not accessible by integration');
  return action(args);
};
const old = { id: 7, user: { type: 'Bot' }, body: '## 📊 Performance Benchmark Results' };
const github = { rest: { issues: {
  listComments: call(() => ({ data: [old] })),
  deleteComment: call((args) => seen.deleted.push(args.comment_id)),
  createComment: call((args) => seen.created.push(args.body)),
} } };
const context = { repo: { owner: 'me', repo: 'project' }, issue: { number: 1 } };
const summary = { text: '', addRaw(text) { this.text += text; return this; },
  async write() { seen.summary += this.text; return this; } };
const core = { summary, warning: (text) => seen.warnings.push(text) };
const AsyncFunction = (async () => {}).constructor;
new AsyncFunction('github', 'context', 'core', 'require', process.env.SCRIPT)(
  github, context, core, require,
).then(() => console.log(JSON.stringify(seen)));
"""


def evaluate(expression: str, values: dict) -> object:
    """A GitHub expression made of names, strings, contains(), ==, !=, && and ||."""

    def translate(match: re.Match) -> str:
        token = match.group(0)
        if token.startswith("'"):
            return token
        return {"&&": " and ", "||": " or "}.get(token) or repr(values.get(token, ""))

    tokens = r"'[^']*'|&&|\|\||contains\([^)]*\)|[a-z][\w.-]*"
    return eval(re.sub(tokens, translate, " ".join(expression.split())))


def fill(text: str, values: dict) -> str:
    def value(match: re.Match) -> str:
        result = evaluate(match.group(1), values)
        return str(result).lower() if isinstance(result, bool) else str(result)

    return re.sub(r"\$\{\{ (.+?) \}\}", value, text)


def block(step: str, key: str, indent: int) -> str:
    """The value of a key, on its line or indented below it."""
    pad = " " * indent
    found = re.search(rf"^{pad}{key}:(?: [|>]-?)?(.*\n(?:{pad} +.*\n|\n)*)", step, re.MULTILINE)
    return textwrap.dedent(found.group(1).lstrip("\n")).strip() if found else ""


@pytest.fixture
def run_action(tmp_path):
    """Run the steps; a payload that is a string is written as it is, None is no file."""
    results = tmp_path / "results.json"
    baselines = tmp_path / "baselines"

    def _run(current, main=None, prev=None, *, enforce=False, label=False, fork=False):
        baselines.mkdir()
        paths = {"main": baselines / "_cross_baseline.json", "prev": baselines / "prev.json"}
        for path, payload in [(results, current), (paths["main"], main), (paths["prev"], prev)]:
            if payload is not None:
                text = payload if isinstance(payload, str) else json.dumps(payload)
                path.write_text(text, encoding="utf-8")
        values = {
            "github.action_path": str(REPO_ROOT),
            "github.event_name": "pull_request",
            "github.base_ref": "main",
            "github.repository": "me/project",
            "github.event.pull_request.head.repo.full_name": "you/fork" if fork else "me/project",
            "contains(github.event.pull_request.labels.*.name, inputs.override-label)": label,
            "inputs.compare": "baseline",
            "inputs.baselines-dir": str(baselines),
            "inputs.benchmark-results-file": str(results),
            "inputs.cross-branch-tolerance": "20",
            "inputs.update-tolerance": "5",
            "inputs.enforce-same-node": str(enforce).lower(),
            "inputs.override-label": "benchmark-override",
            "steps.branch.outputs.current_branch": "feature",
            "steps.load-main-baseline.outputs.main_baseline_exists": str(main is not None).lower(),
            "steps.load-main-baseline.outputs.main_baseline_path": str(paths["main"]),
            "steps.load-prev-baseline.outputs.prev_baseline_exists": str(prev is not None).lower(),
            "steps.load-prev-baseline.outputs.prev_baseline_path": str(paths["prev"]),
        }
        ran, log, code, seen = [], "", 0, None
        for step in STEPS[FIRST:]:
            condition = block(step, "if", 6) or "'always'"
            if "inputs.compare == 'base'" in condition or not evaluate(condition, values):
                continue
            name, step_id = step.partition("\n")[0].partition(": ")[2], block(step, "id", 6)
            output = tmp_path / "output"
            output.write_text("")
            env = {
                **os.environ,
                "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}",
                "GITHUB_OUTPUT": str(output),
                "GITHUB_ACTION_PATH": str(REPO_ROOT),
            }
            for line in block(step, "env", 6).splitlines():
                key, _, text = line.partition(": ")
                env[key] = fill(text, values)
            ran.append(name)
            if script := block(step, "run", 6):
                command = ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c"]
                command.append(fill(script, values))
            elif (script := block(step, "script", 8)) and shutil.which("node"):
                env |= {"SCRIPT": script, "API_WORKS": str(not fork).lower()}
                command = ["node", "-e", NODE_STAND_IN]
            else:
                values[f"steps.{step_id}.outcome"] = "success"
                continue
            done = subprocess.run(command, env=env, capture_output=True, text=True)
            log += done.stdout + done.stderr
            for line in output.read_text(encoding="utf-8").splitlines():
                key, _, text = line.partition("=")
                values[f"steps.{step_id}.outputs.{key}"] = text
            if done.returncode:
                code = done.returncode
                break
            if command[0] == "node":
                seen = SimpleNamespace(**json.loads(done.stdout))
        prefix = "steps.set-outputs.outputs."
        return SimpleNamespace(
            code=code,
            log=log,
            ran=ran,
            errors=[line for line in log.splitlines() if line.startswith("::error::")],
            out={k.removeprefix(prefix): v for k, v in values.items() if k.startswith(prefix)},
            seen=seen,
            saved=(baselines / "main.json").exists(),
        )

    return _run


SAME = make_results()
SLOW = make_results(benchmarks={"test_foo": 0.002})
OTHER_HARDWARE = make_results(node="another-machine")
BROKEN = "{not json"
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="needs node")


def reported(run) -> bool:
    """The comment and the artifact came before the end."""
    return {"Post PR comment", "Upload benchmark artifact"} <= set(run.ran)


def test_same_results_pass(run_action):
    run = run_action(SAME, main=SAME, prev=SAME)
    assert (run.code, run.errors, run.saved) == (0, [], False)
    assert run.out["regression-detected"] == "false"


def test_slowdown_fails_after_the_report(run_action):
    run = run_action(SLOW, main=SAME)
    assert run.code == 1
    assert run.out["regression-detected"] == "true"
    assert len(run.errors) == 1 and "regression" in run.errors[0]
    assert reported(run)


def test_label_waives_a_slowdown(run_action):
    run = run_action(SLOW, main=SAME, label=True)
    assert run.code == 0
    assert run.out["regression-detected"] == run.out["regression-overridden"] == "true"


@pytest.mark.parametrize("side", ["main", "prev"])
def test_other_hardware_is_skipped_by_default(run_action, side):
    run = run_action(SAME, **{side: OTHER_HARDWARE})
    assert run.code == 0
    assert (run.out["regression-detected"], run.out["comparison-skipped"]) == ("false", "true")


@pytest.mark.parametrize("label", [False, True])
@pytest.mark.parametrize("side", ["main", "prev"])
@pytest.mark.parametrize(
    ("baseline", "message"),
    [(OTHER_HARDWARE, "Different hardware"), (BROKEN, "Could not compare")],
    ids=["hardware", "unreadable"],
)
def test_impossible_comparison_fails_but_is_no_regression(
    run_action, side, baseline, message, label
):
    run = run_action(SAME, **{side: baseline}, enforce=True, label=label)
    assert run.code == 1
    assert run.out["regression-detected"] == run.out["regression-overridden"] == "false"
    assert len(run.errors) == 1 and message in run.errors[0]
    assert reported(run)


@pytest.mark.parametrize("label", [False, True])
def test_slowdown_next_to_an_impossible_comparison(run_action, label):
    run = run_action(SLOW, main=SAME, prev=BROKEN, label=label)
    assert run.code == 1
    assert run.out["regression-detected"] == "true"
    assert any("Could not compare" in error for error in run.errors)
    assert any("regression" in error for error in run.errors) is not label


@pytest.mark.parametrize("main", [None, SAME], ids=["first-run", "with-baseline"])
@pytest.mark.parametrize("current", [None, BROKEN, "{}", "[]"])
def test_unusable_results_are_reported_and_never_saved(run_action, current, main):
    run = run_action(current, main=main)
    assert run.code == 1
    assert run.out["regression-detected"] == run.out["baseline-updated"] == "false"
    assert len(run.errors) == 1 and "Could not compare" in run.errors[0]
    assert reported(run)
    assert not run.saved


@pytest.mark.parametrize("main", [BROKEN, OTHER_HARDWARE], ids=["unreadable", "hardware"])
def test_baseline_that_cannot_be_compared_is_replaced(run_action, main):
    assert run_action(SAME, main=main).saved


@needs_node
class TestReport:
    def test_comment_replaces_the_old_one(self, run_action):
        seen = run_action(SLOW, main=SAME).seen
        assert (len(seen.created), seen.deleted, seen.summary) == (1, [7], "")
        assert "Regression detected" in seen.created[0]

    def test_fork_gets_the_same_report_in_the_job_summary(self, run_action):
        run = run_action(SAME, main=SAME, fork=True)
        assert run.code == 0, run.log
        assert (run.seen.created, run.seen.deleted) == ([], [])
        assert "## 📊 Performance Benchmark Results" in run.seen.summary
        assert "| test_foo | 1.00ms |" in run.seen.summary
        assert "the report is in the job summary" in run.seen.warnings[0]

    def test_fork_with_a_slowdown_fails_for_the_slowdown(self, run_action):
        run = run_action(SLOW, main=SAME, fork=True)
        assert run.code == 1
        assert "regression" in run.errors[0]
        assert "Regression detected" in run.seen.summary

    @pytest.mark.parametrize(
        ("current", "main", "message"),
        [
            (SAME, OTHER_HARDWARE, "Different hardware"),
            (SAME, BROKEN, "Could not compare"),
            (BROKEN, SAME, "Could not compare"),
            (None, None, "Could not compare"),
        ],
    )
    def test_impossible_comparison_is_said_plainly(self, run_action, current, main, message):
        [body] = run_action(current, main=main, enforce=True).seen.created
        assert message in body
        assert "Regression detected" not in body

    def test_both_problems_are_shown(self, run_action):
        [body] = run_action(SLOW, main=SAME, prev=BROKEN, label=True).seen.created
        assert "Regression detected" in body
        assert "Could not compare" in body
        assert "job will **not** fail" not in body

    def test_unusable_results_are_not_called_unchanged(self, run_action):
        [body] = run_action(BROKEN, main=SAME).seen.created
        assert "missing or unreadable" in body
        assert "within 5% threshold" not in body
