#!/usr/bin/env python3
"""The ``compare: base`` mode: measure base and head in one job and judge head.

action.yml passes its inputs as ``BENCH_*`` variables; everything else comes from
GitHub's own variables and event file. Exit codes: 0 pass, 1 regression, 3 invalid.
Any other failure ends without a ``verdict`` output, which action.yml treats as failed.
"""

from __future__ import annotations

import json
import math
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from benchmark_baseline import baseline_text, sanitize_branch
from benchmark_compare import format_time, machine_key, percent_change

EXIT_CODES = {"pass": 0, "regression": 1, "invalid": 3}
TITLES = {"pass": "✅ pass", "regression": "❌ regression", "invalid": "⚠️ invalid"}
MARKER = "<!-- pytest-bench-action: base -->"
BOT = "github-actions[bot]"
BOT_EMAIL = "41898282+github-actions[bot]@users.noreply.github.com"


class Invalid(Exception):
    """The two runs cannot be judged; the message says why."""


def git(*args: str, stdin: str | None = None, env: dict | None = None) -> str:
    # The measured project may have installed hooks into the shared repository.
    return subprocess.run(
        ["git", "-c", "core.hooksPath=/dev/null", *args],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        input=stdin,
        env={**os.environ, **(env or {})},
    ).stdout.strip()


def try_git(*args: str) -> str | None:
    try:
        return git(*args)
    except subprocess.CalledProcessError:
        return None


def one_line(value: object) -> str:
    return " ".join(str(value).split())


# --- Measuring ---------------------------------------------------------------


def parents(commit: str) -> list[str]:
    return git("rev-list", "--parents", "-n", "1", commit).split()[1:]


def find_base(sha: str, base_ref: str, pr: dict | None) -> str:
    """The commit to measure against."""
    above = parents(sha)
    if pr and (len(above) != 2 or above[1] != pr["head"]["sha"]):
        raise Invalid(f"commit `{sha[:9]}` is not the merge of the pull request head")
    if base_ref:
        if try_git("fetch", "--depth=1", "--", "origin", base_ref) is None:
            raise Invalid(f"`base-ref` {code(base_ref)} cannot be fetched")
        return git("rev-parse", "FETCH_HEAD^{commit}")
    if not above:
        raise Invalid("the commit has no parent to compare with; set `base-ref`")
    return above[0]


def make_venv(path: Path) -> None:
    subprocess.run([sys.executable, "-m", "venv", str(path)], check=True)


def measure(side: str, commit: str, work: Path) -> dict:
    """Run the caller's commands on one commit and return the results."""
    tree, venv = work / side, work / f"{side}-venv"
    git("worktree", "add", "--detach", str(tree), commit)
    make_venv(venv)
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
    env |= {"VIRTUAL_ENV": str(venv), "PATH": f"{venv / 'bin'}{os.pathsep}{env['PATH']}"}
    results = tree / os.environ["BENCH_RESULTS_FILE"]
    for step, variable in (
        ("setup-command", "BENCH_SETUP_COMMAND"),
        ("pre-benchmark-command", "BENCH_PRE_COMMAND"),
        ("benchmark-run-command", "BENCH_RUN_COMMAND"),
    ):
        if variable == "BENCH_RUN_COMMAND":
            # A results file from the repository or the other side is not a measurement.
            results.unlink(missing_ok=True)
        print(f"::group::{side}: {step}", flush=True)
        command = ["bash", "-eo", "pipefail", "-c", os.environ[variable]]
        status = subprocess.run(command, cwd=tree, env=env).returncode
        print("::endgroup::", flush=True)
        if status:
            raise Invalid(f"`{step}` failed on {side} with exit code {status}")
    try:
        shutil.copyfile(results, work / f"{side}.json")
        data = json.loads(results.read_text(encoding="utf-8"))
        for bench in data["benchmarks"]:
            float(bench["stats"]["min"]), int(bench["stats"]["rounds"]), bench["fullname"]
        data["machine_info"].get("node")
    except (OSError, ValueError, OverflowError, KeyError, TypeError, AttributeError) as error:
        name = code(os.environ["BENCH_RESULTS_FILE"])
        raise Invalid(f"the {side} results file {name} is missing or unreadable") from error
    return data


def check_same_data(base: str, head: str, path: str) -> None:
    path = posixpath.normpath(path)
    trees = [try_git("rev-parse", "--verify", f"{commit}:{path}") for commit in (base, head)]
    if trees == [None, None]:
        raise Invalid(f"`data-path` {code(path)} exists on neither side")
    if trees[0] != trees[1]:
        raise Invalid(f"`data-path` {code(path)} differs between base and head")


# --- Judging -----------------------------------------------------------------


def fastest(data: dict, side: str) -> dict[str, float]:
    """The fastest round of each benchmark."""
    rows: dict[str, float] = {}
    for bench in data["benchmarks"]:
        name, low = bench["fullname"], float(bench["stats"]["min"])
        if name in rows:
            raise Invalid(f"{code(name)} is in the {side} results more than once")
        if not math.isfinite(low) or low <= 0:
            raise Invalid(f"{code(name)} on {side} has an unusable time: {low}")
        rows[name] = low
    return rows


def comparable(base: dict, head: dict, min_rounds: int) -> tuple[dict, dict]:
    """The fastest rounds of both sides, if judging them is fair."""
    keys = [machine_key(data) for data in (base, head)]
    versions = [data["machine_info"].get("python_version") for data in (base, head)]
    if None in keys or None in versions:
        raise Invalid("a results file does not say which hardware and Python it ran on")
    if keys[0] != keys[1]:
        raise Invalid(f"different hardware: base on {code(keys[0])}, head on {code(keys[1])}")
    if versions[0] != versions[1]:
        raise Invalid(f"different Python versions: base {versions[0]}, head {versions[1]}")
    for side, data in (("base", base), ("head", head)):
        for bench in data["benchmarks"]:
            if int(bench["stats"]["rounds"]) < min_rounds:
                name = code(bench["fullname"])
                raise Invalid(f"{name} ran fewer than {min_rounds} rounds on {side}")
    rows = fastest(base, "base"), fastest(head, "head")
    if not rows[0].keys() & rows[1].keys():
        raise Invalid("base and head have no benchmark in common")
    return rows


def status(base: float | None, head: float | None, tolerance: float) -> str:
    if base is None:
        return "new"
    if head is None:
        return "**removed**"
    return "**slower**" if percent_change(base, head) > tolerance else "ok"


# --- Saved results -----------------------------------------------------------


def load_saved(commit: str, path: str, key: str) -> dict[str, float] | None:
    """Earlier results for this CPU in ``commit``; None if absent or unusable."""
    try:
        data = json.loads(try_git("show", f"{commit}:{path}") or "")
        return fastest(data, "saved") if machine_key(data) == key else None
    except (ValueError, KeyError, TypeError, AttributeError, Invalid):
        return None


def is_outdated(saved: dict | None, now: dict, tolerance: float) -> bool:
    return (
        saved is None
        or saved.keys() != now.keys()
        or any(abs(percent_change(saved[name], now[name])) > tolerance for name in now)
    )


def branch_tip(branch: str) -> str:
    ref = f"refs/heads/{branch}"
    lines = [line.split("\t") for line in git("ls-remote", "origin", ref).splitlines()]
    return next((sha for sha, name in lines if name == ref), "")


def only_saves_results(commit: str, head: str, folder: str) -> bool:
    """True for the commit an earlier attempt of this run pushed onto ``head``."""
    git("fetch", "--depth=2", "origin", commit)
    paths = git("diff", "--name-only", "--no-renames", "-z", head, commit).split("\0")
    return parents(commit) == [head] and all(p.startswith(f"{folder}/") for p in paths if p)


def commit_on(head: str, path: str, text: str, message: str, work: Path) -> str:
    """Commit one file on top of ``head`` without touching any checkout."""
    index = {"GIT_INDEX_FILE": str(work / "index")}
    git("read-tree", head, env=index)
    blob = git("hash-object", "-w", "--stdin", stdin=text)
    git("update-index", "--add", "--cacheinfo", f"100644,{blob},{path}", env=index)
    identity = {f"GIT_{role}_NAME": BOT for role in ("AUTHOR", "COMMITTER")}
    identity |= {f"GIT_{role}_EMAIL": BOT_EMAIL for role in ("AUTHOR", "COMMITTER")}
    return git("commit-tree", git("write-tree", env=index), "-p", head, "-m", message, env=identity)


# --- Reporting ---------------------------------------------------------------


def code(value: object) -> str:
    """Inline code that cannot break out of its cell or line."""
    return "`" + one_line(value).replace("`", "'").replace("|", "\\|") + "`"


def table(before: dict, now: dict, title: str, tolerance: float | None = None) -> list[str]:
    """Markdown rows; with a ``tolerance`` they also carry a status."""
    judged = tolerance is not None
    lines = [
        f"| Benchmark | {title} | Head | Change |" + (" Status |" if judged else ""),
        "| --- | --- | --- | --- |" + (" --- |" if judged else ""),
    ]
    for name in sorted(before.keys() | now.keys()):
        old, new = before.get(name), now.get(name)
        times = " | ".join("-" if t is None else format_time(t) for t in (old, new))
        change = "-" if old is None or new is None else f"{percent_change(old, new):+.1f}%"
        line = f"| {code(name)} | {times} | {change} |"
        lines.append(line + (f" {status(old, new, tolerance)} |" if judged else ""))
    return lines


def write_outputs(**values: object) -> None:
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as handle:
        for name, value in values.items():
            text = str(value).lower() if isinstance(value, bool) else one_line(value)
            handle.write(f"{name.replace('_', '-')}={text}\n")


# --- The run -----------------------------------------------------------------


def number(name: str, variable: str, kind: type, minimum: float) -> float:
    try:
        value = kind(os.environ[variable])
    except ValueError:
        value = math.nan
    if not (math.isfinite(value) and value >= minimum):
        raise SystemExit(f"::error::{name} is not a usable number: {os.environ[variable]!r}")
    return value


def baselines_folder() -> str:
    path = posixpath.normpath(os.environ["BENCH_BASELINES_DIR"])
    if path in (".", "..") or path.startswith(("/", "../")):
        raise SystemExit("::error::baselines-dir must be a folder inside the repository")
    return path


def save(pr: dict | None, folder: str, work: Path, results: dict | None) -> tuple[str, bool, str]:
    """Push ``results`` to the PR branch if they are news.

    Returns the saved-results commit on the PR head, whether this run pushed it,
    and a sentence for the report. ``results`` is None when nothing may be saved.
    """
    if pr is None:
        return "", False, "Results not saved: only a pull request saves results."
    if (pr["head"]["repo"] or {}).get("full_name") != os.environ["GITHUB_REPOSITORY"]:
        return "", False, "Results not saved: the pull request comes from a fork."
    head, branch = pr["head"]["sha"], pr["head"]["ref"]
    try:
        tip = branch_tip(branch)
        if tip and tip != head and only_saves_results(tip, head, folder):
            return tip, False, f"An earlier attempt of this run saved results in {tip[:9]}."
        if results is None:
            return "", False, "Results not saved: this run has no accepted result."
        if not results["outdated"]:
            return "", False, "The saved results on this branch are already up to date."
        if tip != head:
            raise Invalid("the branch has moved")
        commit = commit_on(head, results["path"], results["text"], results["message"], work)
        git("push", "origin", f"{commit}:refs/heads/{branch}")
    except (subprocess.CalledProcessError, Invalid) as error:
        reason = one_line(getattr(error, "stderr", None) or error)
        print(f"::warning::Benchmark results could not be saved: {reason}")
        return "", False, "Results not saved: the push to the pull request branch failed."
    return commit, True, f"Results saved to {code(results['path'])} in {commit[:9]}."


def main() -> int:
    env = os.environ
    tolerance = number("cross-branch-tolerance", "BENCH_TOLERANCE", float, 0)
    update_tolerance = number("update-tolerance", "BENCH_UPDATE_TOLERANCE", float, 0)
    min_rounds = int(number("min-rounds", "BENCH_MIN_ROUNDS", int, 1))
    folder = baselines_folder()
    pr = None
    if env["GITHUB_EVENT_NAME"] == "pull_request":
        pr = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))["pull_request"]
    label = env["BENCH_OVERRIDE_LABEL"]
    labelled = pr is not None and label in [item["name"] for item in pr["labels"]]
    branch = pr["base"]["ref"] if pr else env["GITHUB_REF_NAME"]
    sha = env["GITHUB_SHA"]

    work = Path(tempfile.mkdtemp(prefix="bench-", dir=env["RUNNER_TEMP"]))
    # Set first, so that the artifact step finds the files after a crash too.
    write_outputs(work=work)
    git("worktree", "prune")

    head_name = f"{pr['head']['sha'][:9]} (merged as {sha[:9]})" if pr else sha[:9]
    base, facts, body, results, node = "", [f"Head {head_name}"], [], None, ""
    try:
        base = find_base(sha, env["BENCH_BASE_REF"], pr)
        facts.insert(0, f"Base {base[:9]}")
        base_data = measure("base", base, work)
        head_data = measure("head", sha, work)
        node = head_data["machine_info"].get("node", "unknown")
        if env["BENCH_DATA_PATH"]:
            check_same_data(base, sha, env["BENCH_DATA_PATH"])
        before, now = comparable(base_data, head_data, min_rounds)
    except Invalid as error:
        verdict = "invalid"
        body = [f"No comparison: {error}."]
    else:
        failed = [
            name
            for name, old in before.items()
            if status(old, now.get(name), tolerance).startswith("**")
        ]
        verdict = "regression" if failed else "pass"
        key = machine_key(head_data) or ""
        cpu = one_line(key.split("|")[0])
        facts += [code(cpu), f"Python {one_line(head_data['machine_info']['python_version'])}"]
        slug = re.sub(r"[^a-z0-9]+", "-", key.lower()).strip("-") or "unknown"
        path = f"{folder}/{sanitize_branch(branch)}/{slug}.json"
        body = [
            f"Fastest round of each benchmark. More than {tolerance:g}% slower than base, "
            "or removed, is a regression.",
            "",
            *table(before, now, "Base", tolerance),
            "",
            "### Against saved results",
            "",
        ]
        saved = load_saved(base, path, key)
        if saved is None:
            body.append("First results for this CPU.")
        else:
            body += ["From an earlier run on this CPU. For information only.", ""]
            body += table(saved, now, "Saved")
        if pr and (verdict == "pass" or labelled):
            on_head = load_saved(pr["head"]["sha"], path, key)
            results = {
                "path": path,
                "text": baseline_text(head_data, branch),
                "outdated": is_outdated(on_head, now, update_tolerance),
                "message": f'chore(benchmark): save results for branch "{branch}" ({cpu}) [skip ci]',
            }

    commit, updated, note = save(pr, folder, work, results)
    waived = labelled and verdict != "pass"
    report = [MARKER, f"## Benchmarks: {TITLES[verdict]}", ""]
    if waived:
        report += [f"The failure is waived by the {code(label)} label.", ""]
    report += [" · ".join(facts), "", *body, "", note, ""]
    report_file = work / "report.md"
    report_file.write_text("\n".join(report), encoding="utf-8")
    with open(env["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
        summary.write("\n".join(report))
    print("\n".join(report))
    if waived:
        print(f"::warning::Benchmark result '{verdict}' is waived by a label on this pull request.")
    write_outputs(
        verdict=verdict,
        waived=waived,
        report=report_file,
        node=node,
        regression_detected=verdict == "regression",
        regression_overridden=waived and verdict == "regression",
        comparison_skipped=False,
        baseline_updated=updated,
        baseline_commit=commit,
    )
    return EXIT_CODES[verdict]


if __name__ == "__main__":
    sys.exit(main())
