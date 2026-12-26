#!/usr/bin/env sh
# Local end-to-end harness for pytest-bench-action.
#
# Mirrors the core action.yml steps (run benchmarks -> extract node -> compare ->
# save baseline -> list -> detect regression, then the whole `compare: base` mode)
# against REAL pytest-benchmark output, so the full pipeline can be validated without GitHub Actions.
#
# Usage: sh scripts/selftest.sh
# Exits 0 only if every stage behaves as expected. Leaves no artifacts behind.

set -eu

REPO_ROOT=$(cd "$(dirname "$0")/.." && pwd)
SCRIPTS="${REPO_ROOT}/scripts"
WORK=$(mktemp -d)
trap 'rm -rf "${WORK}"' EXIT

RESULTS="${WORK}/results.json"
REGRESSED="${WORK}/regressed.json"
BASELINES="${WORK}/baselines"

fail() { echo "SELFTEST FAIL: $1" >&2; exit 1; }
ok()   { echo "  ok: $1"; }

echo "[1/9] run real benchmark suite"
python3 -m pytest "${REPO_ROOT}/bench/" --benchmark-only \
  --benchmark-json="${RESULTS}" -q >/dev/null 2>&1 \
  || fail "benchmark run did not exit 0"
[ -s "${RESULTS}" ] || fail "no results JSON produced"
ok "results.json written"

echo "[2/9] extract node (same snippet as action.yml)"
NODE=$(python3 -c "
import json
try:
    data = json.load(open('${RESULTS}'))
    print(data.get('machine_info', {}).get('node', 'unknown'))
except Exception:
    print('unknown')
")
[ -n "${NODE}" ] || fail "node extraction returned empty"
[ "${NODE}" != "unknown" ] || fail "node resolved to 'unknown' on real output"
ok "node=${NODE}"

echo "[3/9] compare results vs themselves (zero drift -> pass)"
python3 "${SCRIPTS}/benchmark_compare.py" compare-json \
  "${RESULTS}" "${RESULTS}" --tolerance=5 >/dev/null \
  || fail "self-comparison did not exit 0"
ok "self-comparison passed"

echo "[4/9] save baseline (strip data, inject baseline_info)"
python3 "${SCRIPTS}/benchmark_baseline.py" save \
  "selftest-branch" "${RESULTS}" --baselines-dir="${BASELINES}" >/dev/null \
  || fail "baseline save failed"
BASELINE_FILE="${BASELINES}/selftest-branch.json"
[ -s "${BASELINE_FILE}" ] || fail "baseline file not written"
python3 -c "
import json, sys
d = json.load(open('${BASELINE_FILE}'))
assert 'baseline_info' in d, 'baseline_info missing'
assert d['baseline_info']['branch'] == 'selftest-branch'
for b in d['benchmarks']:
    assert 'data' not in b['stats'], 'raw data not stripped'
" || fail "baseline contents invalid"
ok "baseline saved, data stripped, baseline_info injected"

echo "[5/9] list baselines"
python3 "${SCRIPTS}/benchmark_baseline.py" list "${BASELINES}" \
  | grep -q "selftest-branch" || fail "saved baseline not listed"
ok "baseline listed"

echo "[6/9] inject 2x regression -> compare must fail"
python3 -c "
import json
d = json.load(open('${RESULTS}'))
d['benchmarks'][0]['stats']['mean'] *= 2
json.dump(d, open('${REGRESSED}', 'w'))
"
EXIT_CODE=0
python3 "${SCRIPTS}/benchmark_compare.py" compare-json \
  "${RESULTS}" "${REGRESSED}" --tolerance=10 >/dev/null 2>&1 || EXIT_CODE=$?
[ "${EXIT_CODE}" -eq 1 ] || fail "injected regression must exit 1 (got ${EXIT_CODE})"
ok "regression correctly detected (exit 1)"

echo "[7/9] hardware fingerprint gate (different hostname compares; different CPU cannot)"
# (7a) Same CPU, different hostname = the GitHub-hosted-runner case. Must still
# compare — we key on hardware, not the ephemeral node name.
SAME_HW="${WORK}/same_hw_diff_host.json"
python3 -c "
import json
d = json.load(open('${RESULTS}'))
d.setdefault('machine_info', {})['node'] = 'a-totally-different-hostname'
json.dump(d, open('${SAME_HW}', 'w'))
"
python3 "${SCRIPTS}/benchmark_compare.py" compare-json \
  "${RESULTS}" "${SAME_HW}" --tolerance=5 >/dev/null 2>&1 \
  || fail "same CPU with a different hostname must still compare (hosted-runner case)"
ok "different hostname, same CPU -> comparison runs (not skipped)"

# (7b) Different CPU model -> cannot compare (exit 3), distinct from regression (1).
DIFF_HW="${WORK}/diff_hw.json"
python3 -c "
import json
d = json.load(open('${RESULTS}'))
d.setdefault('machine_info', {}).setdefault('cpu', {})['brand_raw'] = 'Selftest Different CPU @ 9.99GHz'
json.dump(d, open('${DIFF_HW}', 'w'))
"
EXIT_CODE=0
python3 "${SCRIPTS}/benchmark_compare.py" compare-json \
  "${RESULTS}" "${DIFF_HW}" --tolerance=5 >/dev/null 2>&1 || EXIT_CODE=$?
[ "${EXIT_CODE}" -eq 3 ] || fail "different CPU model must exit 3 (cannot compare), got ${EXIT_CODE}"
ok "different CPU model -> cannot compare (exit 3, distinct from regression)"

echo "[8/9] baseline update check (unchanged -> keep; faster -> update)"
python3 "${SCRIPTS}/benchmark_compare.py" check-update \
  "${RESULTS}" "${RESULTS}" --tolerance=5 \
  || fail "unchanged results must not update the baseline"
EXIT_CODE=0
python3 "${SCRIPTS}/benchmark_compare.py" check-update \
  "${REGRESSED}" "${RESULTS}" --tolerance=5 || EXIT_CODE=$?
[ "${EXIT_CODE}" -eq 1 ] || fail "2x faster results must update the baseline (got ${EXIT_CODE})"
ok "faster results update the baseline, unchanged results do not"

echo "[9/9] compare: base (measures both sides, saves results, then finds a slowdown)"
PYTHON=$(python3 -c "import sys; print(sys.executable)")
export PYTHON GIT_CONFIG_GLOBAL=/dev/null
export GIT_AUTHOR_NAME=selftest GIT_AUTHOR_EMAIL=selftest@example.com
export GIT_COMMITTER_NAME=selftest GIT_COMMITTER_EMAIL=selftest@example.com
REPO="${WORK}/repo"
git init -q --bare "${WORK}/origin"
git init -q -b main "${REPO}"
cd "${REPO}"
git remote add origin "${WORK}/origin"
cp -R "${REPO_ROOT}/bench" bench
git add bench/*.py
git commit -qm base
git push -q origin main

# Usage: compare_base <branch>. Merges it like GitHub does and runs the mode.
compare_base() {
  HEAD_SHA=$(git rev-parse "$1")
  git checkout -q --detach main
  git merge -q --no-ff -m merge "$1"
  printf '{"pull_request": {"head": {"sha": "%s", "ref": "%s", "repo": {"full_name": "a/b"}}, "base": {"ref": "main"}, "labels": []}}' \
    "${HEAD_SHA}" "$1" > "${WORK}/event.json"
  : > "${WORK}/output"
  EXIT_CODE=0
  # The tolerance is wide because this machine may be busy; the injected slowdown is not.
  env GITHUB_EVENT_NAME=pull_request GITHUB_EVENT_PATH="${WORK}/event.json" \
    GITHUB_OUTPUT="${WORK}/output" GITHUB_STEP_SUMMARY="${WORK}/summary.md" \
    GITHUB_REPOSITORY=a/b GITHUB_REF_NAME=1/merge GITHUB_SHA="$(git rev-parse HEAD)" \
    RUNNER_TEMP="${WORK}" BENCH_BASE_REF= BENCH_DATA_PATH= \
    BENCH_SETUP_COMMAND= BENCH_PRE_COMMAND= \
    BENCH_RUN_COMMAND='"$PYTHON" -m pytest bench/ --benchmark-only --benchmark-json=results.json -q' \
    BENCH_RESULTS_FILE=results.json BENCH_TOLERANCE=400 BENCH_UPDATE_TOLERANCE=5 \
    BENCH_MIN_ROUNDS=3 BENCH_BASELINES_DIR=.benchmarks/baselines \
    BENCH_OVERRIDE_LABEL=benchmark-override \
    python3 "${SCRIPTS}/benchmark_ab.py" > "${WORK}/log" 2>&1 || EXIT_CODE=$?
}

git checkout -q -b same
echo change > README
git add README
git commit -qm same
git push -q origin same
compare_base same
[ "${EXIT_CODE}" -eq 0 ] || { cat "${WORK}/log"; fail "unchanged code must pass (got ${EXIT_CODE})"; }
SAVED=$(sed -n 's/^baseline-commit=//p' "${WORK}/output")
[ -n "${SAVED}" ] || fail "results were not saved"
[ "$(git --git-dir="${WORK}/origin" rev-parse same)" = "${SAVED}" ] || fail "saved results were not pushed"
ok "unchanged code passes, results are on the PR branch"

git checkout -q -b slow main
sed -i.bak 's/return sum(range(n))/return [sum(range(n)) for _ in range(20)][0]/' bench/test_sample_benchmark.py
git add bench/test_sample_benchmark.py
git commit -qm slow
git push -q origin slow
compare_base slow
[ "${EXIT_CODE}" -eq 1 ] || { cat "${WORK}/log"; fail "a 20x slowdown must exit 1 (got ${EXIT_CODE})"; }
grep -q '^verdict=regression$' "${WORK}/output" || fail "verdict output is missing"
[ "$(git --git-dir="${WORK}/origin" rev-parse slow)" = "$(git rev-parse slow)" ] || fail "a regression was saved"
ok "a 20x slowdown is a regression and is not saved"

echo "SELFTEST PASS: full pipeline validated against real pytest-benchmark output"
