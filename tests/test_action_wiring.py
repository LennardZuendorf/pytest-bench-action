"""Contract tests for action.yml wiring.

These guard the declarative glue that has no Python entry point but is exactly
where the two regression bugs lived: the node-mismatch skip path
(enforce-same-node) and the per-PR regression override (override-label). A full
check needs a GitHub runner; here we assert the wiring exists and stays
connected, so an accidental removal fails fast in unit CI.

action.yml is read as plain text (CI installs only pytest + pytest-benchmark,
so PyYAML is not importable here).
"""

import os
import re
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from conftest import REPO_ROOT, make_results

ACTION_YML = Path(__file__).resolve().parent.parent / "action.yml"


@pytest.fixture(scope="module")
def action_text() -> str:
    return ACTION_YML.read_text(encoding="utf-8")


class TestSanitizedTargetBranchOutput:
    def test_sanitized_target_branch_exported(self, action_text):
        assert "sanitized_target_branch=${SANITIZED_TARGET}" in action_text


class TestCheckoutRefForPRs:
    def test_checkout_uses_conditional_ref(self, action_text):
        assert (
            "ref: ${{ github.event_name == 'pull_request' && "
            "(github.event.pull_request.head.repo.full_name == github.repository && "
            "github.head_ref || github.event.pull_request.head.sha) || github.ref }}"
        ) in action_text


class TestCheckUpdateAgainstTargetBaseline:
    def _step_block(self, action_text):
        block = re.search(
            r"- name: Check whether baseline needs updating\n(?:.*\n)+?\n    - name:",
            action_text,
        )
        assert block, "step block not found"
        return block.group(0)

    def test_gated_on_pull_request(self, action_text):
        assert "if: github.event_name == 'pull_request'" in self._step_block(action_text)

    def test_compares_against_main_baseline_path(self, action_text):
        block = self._step_block(action_text)
        assert "steps.load-main-baseline.outputs.main_baseline_exists" in block
        assert "steps.load-main-baseline.outputs.main_baseline_path" in block


class TestCheckUpdateStepRuns:
    """Run the step's own shell script with its ${{ }} expressions filled in."""

    @pytest.fixture
    def should_update(self, action_text, write_json, tmp_path):
        script = re.search(r"id: check-update\n      run: \|\n((?: {8}.*\n|\n)+)", action_text)
        assert script, "check-update script not found"

        def _run(baseline: dict | None, current: dict) -> str:
            values = {
                "github.action_path": str(REPO_ROOT),
                "github.base_ref": "main",
                "steps.load-main-baseline.outputs.main_baseline_exists": str(
                    baseline is not None
                ).lower(),
                "steps.load-main-baseline.outputs.main_baseline_path": str(
                    write_json("baseline.json", baseline or {})
                ),
                "inputs.benchmark-results-file": str(write_json("current.json", current)),
                "inputs.update-tolerance": "5",
            }
            body = re.sub(
                r"\$\{\{ (.+?) \}\}",
                lambda m: values[m.group(1)],
                textwrap.dedent(script.group(1)),
            )
            output = tmp_path / "github_output"
            path = f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}"
            subprocess.run(
                ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", body],
                env={**os.environ, "PATH": path, "GITHUB_OUTPUT": str(output)},
                check=True,
            )
            return output.read_text(encoding="utf-8").strip()

        return _run

    @pytest.mark.parametrize(
        ("current", "expected"),
        [
            ({"test_foo": 100.0}, "false"),
            ({"test_foo": 110.0}, "true"),
            ({"test_foo": 90.0}, "true"),
            ({"test_foo": 100.0, "test_new": 1.0}, "true"),
            ({}, "true"),
        ],
        ids=["unchanged", "slower", "faster", "new", "missing"],
    )
    def test_decision(self, should_update, current, expected):
        baseline = make_results(benchmarks={"test_foo": 100.0})
        assert should_update(baseline, make_results(benchmarks=current)) == (
            f"should_update={expected}"
        )

    def test_no_baseline_creates_one(self, should_update):
        assert should_update(None, make_results()) == "should_update=true"

    def test_different_hardware_replaces_baseline(self, should_update):
        assert should_update(make_results(node="a"), make_results(node="b")) == (
            "should_update=true"
        )


class TestSaveBaselineForTargetBranch:
    def test_step_present(self, action_text):
        assert "- name: Save baseline for target branch (PR only)" in action_text

    def test_step_gated_and_uses_base_ref(self, action_text):
        block = re.search(
            r"- name: Save baseline for target branch \(PR only\)\n(?:.*\n)+?\n    - name:",
            action_text,
        )
        assert block, "step block not found"
        text = block.group(0)
        assert (
            "if: github.event_name == 'pull_request' && steps.check-update.outputs.should_update == 'true'"
            in text
        )
        assert 'benchmark_baseline.py" save' in text
        assert '"${{ github.base_ref }}"' in text


class TestBaselineCommitLandsOnPRBranch:
    def test_step_renamed(self, action_text):
        assert "- name: Commit staged baseline to PR branch (same-repo PRs only)" in action_text
        assert "Commit baseline (push events only)" not in action_text

    def test_gated_on_same_repo_pull_request(self, action_text):
        block = re.search(
            r"- name: Commit staged baseline to PR branch \(same-repo PRs only\)\n(?:.*\n)+?\n    - name:",
            action_text,
        )
        assert block, "step block not found"
        text = block.group(0)
        assert "github.event_name == 'pull_request'" in text
        assert "steps.check-update.outputs.should_update == 'true'" in text
        assert "github.event.pull_request.head.repo.full_name == github.repository" in text

    def test_commit_scoped_to_single_baseline_file(self, action_text):
        assert (
            'add: "${{ inputs.baselines-dir }}/${{ steps.load-main-baseline.outputs.sanitized_target_branch }}.json"'
            in action_text
        )


class TestBaselineUpdatedOutputGate:
    def test_gated_on_same_repo_pull_request(self, action_text):
        assert (
            "SAME_REPO_PR=\"${{ github.event_name == 'pull_request' && "
            'github.event.pull_request.head.repo.full_name == github.repository }}"'
        ) in action_text
        assert '[ "${UPDATE}" = "true" ] && [ "${SAME_REPO_PR}" = "true" ]' in action_text

    def test_old_push_gate_removed(self, action_text):
        assert (
            '[ "${{ github.event_name }}" = "push" ] && [ "${UPDATE}" = "true" ]' not in action_text
        )


class TestForkAwareBaselineNote:
    def test_is_fork_env_wired(self, action_text):
        assert (
            "IS_FORK: ${{ github.event.pull_request.head.repo.full_name != github.repository }}"
            in action_text
        )

    def test_update_note_branches_on_fork(self, action_text):
        assert "process.env.IS_FORK === 'true'" in action_text
        assert "can't be committed back" in action_text


class TestNewInputs:
    def test_enforce_same_node_declared(self, action_text):
        assert re.search(r"^\s{2}enforce-same-node:$", action_text, re.MULTILINE)

    def test_enforce_same_node_defaults_to_false(self, action_text):
        # Opt-in safety: must default to hosted-runner-friendly skip, not fail.
        block = re.search(r"^\s{2}enforce-same-node:\n(?:\s{4}.*\n)+", action_text, re.MULTILINE)
        assert block and re.search(r'default:\s*"false"', block.group(0))

    def test_override_label_declared_with_default(self, action_text):
        block = re.search(r"^\s{2}override-label:\n(?:\s{4}.*\n)+", action_text, re.MULTILINE)
        assert block and re.search(r"default:\s*benchmark-override", block.group(0))


class TestNewOutputs:
    def test_comparison_skipped_output(self, action_text):
        assert re.search(r"^\s{2}comparison-skipped:$", action_text, re.MULTILINE)
        assert "steps.set-outputs.outputs.comparison-skipped" in action_text

    def test_regression_overridden_output(self, action_text):
        assert re.search(r"^\s{2}regression-overridden:$", action_text, re.MULTILINE)
        assert "steps.set-outputs.outputs.regression-overridden" in action_text


class TestNodeMismatchSkipPath:
    def test_both_compare_steps_handle_exit_3(self, action_text):
        # exit 3 (NODE_MISMATCH_EXIT) is branched on in each compare step.
        assert action_text.count('"$EXIT_CODE" -eq 3') == 2

    def test_skip_is_gated_on_enforce_same_node(self, action_text):
        assert '[ "${{ inputs.enforce-same-node }}" != "true" ]' in action_text

    def test_skip_emits_warning_and_sets_skip_flags(self, action_text):
        assert action_text.count("::warning::") >= 2
        assert "main_comparison_skipped=true" in action_text
        assert "prev_comparison_skipped=true" in action_text

    def test_skip_is_not_a_regression(self, action_text):
        # In the skip branch, regression must be forced false.
        skip_branch = re.search(r"-eq 3.*?main_comparison_skipped=true", action_text, re.DOTALL)
        assert skip_branch and "main_regression=false" in skip_branch.group(0)


class TestRegressionOverridePath:
    def test_override_reads_pr_labels(self, action_text):
        assert (
            "contains(github.event.pull_request.labels.*.name, inputs.override-label)"
            in action_text
        )

    def test_override_only_active_on_pull_request(self, action_text):
        assert "github.event_name == 'pull_request' && contains(" in action_text

    def test_fail_step_is_gated_on_override(self, action_text):
        # The final fail step must NOT fire when the regression is overridden.
        assert "steps.set-outputs.outputs.regression-detected == 'true'" in action_text
        assert "steps.set-outputs.outputs.regression-overridden != 'true'" in action_text

    def test_override_still_reports_but_does_not_fail(self, action_text):
        # Visible-but-non-blocking: the PR comment gets the override state.
        assert "REGRESSION_OVERRIDDEN:" in action_text
        assert "overridden" in action_text.lower()


class TestSinglePrComment:
    def test_dedup_marker_and_delete_then_create(self, action_text):
        # Exactly one comment per run: delete prior bot comment, then create.
        assert "## 📊 Performance Benchmark Results" in action_text
        assert "deleteComment" in action_text
        assert "createComment" in action_text
        # delete must come before create in the script.
        assert action_text.index("deleteComment") < action_text.index("createComment")


class TestBaselineCommitPushFailureIsNonFatal:
    def _commit_step_block(self, action_text):
        block = re.search(
            r"- name: Commit staged baseline to PR branch \(same-repo PRs only\)\n(?:.*\n)+?\n    - name:",
            action_text,
        )
        assert block, "step block not found"
        return block.group(0)

    def test_commit_step_has_id_and_continue_on_error(self, action_text):
        block = self._commit_step_block(action_text)
        assert "id: commit-baseline" in block
        assert "continue-on-error: true" in block

    def test_warning_step_exists_and_gated_on_failure(self, action_text):
        assert "- name: Warn on baseline commit push failure" in action_text
        block = re.search(
            r"- name: Warn on baseline commit push failure\n(?:.*\n)+?(?=\n    - name:|\Z)",
            action_text,
        )
        assert block, "warning step block not found"
        text = block.group(0)
        assert "if: steps.commit-baseline.outcome == 'failure'" in text
        assert "::warning::" in text


class TestCompareBase:
    def _steps(self, action_text):
        return re.findall(r"    - name: .*\n(?:(?!    - name: ).*\n)*", action_text)

    def test_every_script_variable_is_set_by_the_action(self, action_text):
        step = next(step for step in self._steps(action_text) if "id: ab\n" in step)
        script = (REPO_ROOT / "scripts" / "benchmark_ab.py").read_text(encoding="utf-8")
        assert set(re.findall(r"^ {8}(BENCH_\w+):", step, re.MULTILINE)) == set(
            re.findall(r"BENCH_[A-Z_]*[A-Z]", script)
        )

    def test_inputs_never_become_shell_text(self, action_text):
        steps = [step for step in self._steps(action_text) if "inputs.compare == 'base'" in step]
        assert len(steps) == 5
        for step in steps:
            assert "${{" not in step.partition("      run: ")[2]

    @pytest.mark.parametrize(
        ("verdict", "message"),
        [("regression", "regression"), ("invalid", "Invalid"), ("", "without a verdict")],
    )
    def test_last_step_fails_with_its_own_message(self, action_text, verdict, message):
        script = textwrap.dedent(self._steps(action_text)[-1].partition("run: |\n")[2])
        result = subprocess.run(
            ["bash", "-eo", "pipefail", "-c", script],
            env={**os.environ, "VERDICT": verdict},
            capture_output=True,
            text=True,
        )
        assert result.returncode == 1
        assert message in result.stdout


class TestFailedBaselinePushIsReported:
    """A rejected push must not be announced as a staged baseline."""

    @pytest.mark.parametrize(("outcome", "updated"), [("success", "true"), ("failure", "false")])
    def test_output_follows_the_push(self, action_text, tmp_path, outcome, updated):
        script = re.search(r'^ {8}UPDATE="(?:.*\n)+?^ {8}fi\n', action_text, re.MULTILINE)
        assert script, "baseline-updated script not found"
        body = re.sub(
            r"\$\{\{ (.+?) \}\}",
            lambda m: outcome if m.group(1).endswith(".outcome") else "true",
            textwrap.dedent(script.group(0)),
        )
        output = tmp_path / "github_output"
        env = {**os.environ, "GITHUB_OUTPUT": str(output)}
        subprocess.run(["bash", "-eo", "pipefail", "-c", body], env=env, check=True)
        assert output.read_text(encoding="utf-8").strip() == f"baseline-updated={updated}"

    def test_comment_knows_about_a_failed_push(self, action_text):
        assert "PUSH_OUTCOME: ${{ steps.commit-baseline.outcome }}" in action_text
        assert "process.env.PUSH_OUTCOME === 'failure'" in action_text
