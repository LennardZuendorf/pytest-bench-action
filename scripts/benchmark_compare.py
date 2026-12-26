#!/usr/bin/env python3
"""Comparison engine for pytest-bench-action."""

import json
import sys
import traceback

# Exit-code contract of compare-json (exit codes are the API — see docs/spec/tech/exit-codes.md):
#   0 = all benchmarks within tolerance (or NEW)
#   1 = a real result: regression beyond tolerance and/or a MISSING benchmark
#   2 = could not compare: unreadable file, bad usage or a crash. Python itself
#       would exit with 1 on a crash, which would look like a regression.
#   3 = cannot compare: baseline and current ran on different hardware.
#       Distinct from 1 so callers can distinguish "compared and it regressed"
#       from "no valid comparison was possible". The action.yml wrapper decides
#       whether this hard-fails (enforce-same-node: true) or skips with a
#       warning (enforce-same-node: false). We NEVER emit a cross-machine
#       comparison either way.
#
# check-update decides whether a baseline is out of date: 0 = current, 1 = replace
# it, 2 = could not compare, 3 = different hardware. Unlike compare-json, it also
# reacts to benchmarks that got faster or are new.
ERROR_EXIT = 2
NODE_MISMATCH_EXIT = 3


def machine_key(data: dict) -> str | None:
    """A stable identity for the hardware a run executed on.

    Prefer the actual CPU/system identity (``machine_info.cpu``) over
    ``machine_info.node``. The ``node`` is the hostname, which GitHub-hosted
    runners randomize on every job — keying on it made every hosted-runner
    comparison after the first look like a different machine and skip/fail. The
    CPU brand + arch + core count + OS is stable across those ephemeral
    hostnames, so two ``ubuntu-latest`` runs on the same CPU model compare
    cleanly while genuinely different hardware is still rejected.

    Falls back to ``node`` when no ``cpu`` block is present (minimal or legacy
    payloads, e.g. hand-written fixtures). Returns ``None`` when neither is
    available, in which case the caller proceeds without a hardware gate.
    """
    mi = data.get("machine_info", {}) or {}
    cpu = mi.get("cpu") or {}
    if cpu:
        parts = [
            str(cpu.get("brand_raw", "")).strip(),
            str(cpu.get("arch", "")).strip(),
            str(cpu.get("count", "")).strip(),
            str(mi.get("system", "")).strip(),
        ]
        fingerprint = "|".join(p for p in parts if p)
        if fingerprint:
            return fingerprint
    # No cpu block (minimal / legacy payload): fall back to the hostname.
    node = mi.get("node")
    return node or None


def format_time(seconds: float) -> str:
    if seconds < 0.001:
        return f"{seconds * 1e6:.1f}µs"
    if seconds < 1:
        return f"{seconds * 1e3:.2f}ms"
    return f"{seconds:.4f}s"


def load_run(path: str, label: str) -> dict:
    """Read a benchmark JSON file. Exits if it does not hold a benchmark run."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict) or not isinstance(data.get("benchmarks"), list):
            raise ValueError("it has no list of benchmarks")
    except Exception as e:
        print(f"ERROR: cannot load {label} file '{path}': {e}", file=sys.stderr)
        sys.exit(ERROR_EXIT)
    return data


def load_means(baseline_file: str, current_file: str) -> tuple[dict[str, float], dict[str, float]]:
    """Load both files as name → mean maps. Exits if they cannot be compared."""
    baseline_data = load_run(baseline_file, "baseline")
    current_data = load_run(current_file, "current results")

    # Hardware consistency check. We compare on the CPU/system fingerprint, not
    # the hostname, so the same hardware compares cleanly even when the runner's
    # node name changes between jobs (as it does on GitHub-hosted runners).
    baseline_key = machine_key(baseline_data)
    current_key = machine_key(current_data)
    if baseline_key and current_key and baseline_key != current_key:
        print(
            f"ERROR: cross-machine comparison is invalid.\n"
            f"  Baseline machine: {baseline_key}\n"
            f"  Current machine:  {current_key}\n"
            "Benchmarks must be run on the same hardware for meaningful comparison.",
            file=sys.stderr,
        )
        sys.exit(NODE_MISMATCH_EXIT)

    # Build name → mean maps
    def build_map(data: dict) -> dict[str, float]:
        result = {}
        for bench in data.get("benchmarks", []):
            name = bench.get("name", "")
            mean = bench.get("stats", {}).get("mean")
            if name and mean is not None:
                result[name] = mean
        return result

    return build_map(baseline_data), build_map(current_data)


def percent_change(baseline_mean: float, current_mean: float) -> float:
    if baseline_mean == 0:
        return 0.0
    return (current_mean - baseline_mean) / baseline_mean * 100


def baseline_is_current(baseline_file: str, current_file: str, tolerance: float) -> bool:
    """True if both runs have the same benchmarks and none moved beyond tolerance."""
    baseline_map, current_map = load_means(baseline_file, current_file)
    return baseline_map.keys() == current_map.keys() and all(
        abs(percent_change(mean, current_map[name])) <= tolerance
        for name, mean in baseline_map.items()
    )


def compare_json(baseline_file: str, current_file: str, tolerance: float) -> bool:
    """Compare two benchmark JSON files. Returns True if all passed."""
    baseline_map, current_map = load_means(baseline_file, current_file)

    all_names = sorted(set(baseline_map) | set(current_map))

    col_w = max((len(n) for n in all_names), default=10) + 2
    col_w = max(col_w, 42)

    header = f"{'Benchmark':<{col_w}} {'Baseline':<13} {'Current':<13} {'Change':<13} Status"
    separator = "-" * (col_w + 13 + 13 + 13 + 12)
    print(header)
    print(separator)

    all_passed = True
    for name in all_names:
        if name not in baseline_map:
            print(
                f"{name:<{col_w}} {'N/A':<13} {format_time(current_map[name]):<13} {'NEW':<13} ⚪ NEW"
            )
            continue

        if name not in current_map:
            print(
                f"{name:<{col_w}} {format_time(baseline_map[name]):<13} {'MISSING':<13} {'N/A':<13} ❌ MISSING"
            )
            all_passed = False
            continue

        baseline_mean = baseline_map[name]
        current_mean = current_map[name]
        change_pct = percent_change(baseline_mean, current_mean)

        change_str = f"{change_pct:+.1f}%"
        if change_pct > tolerance:
            status = "❌ FAIL"
            all_passed = False
        else:
            status = "✅ PASS"

        print(
            f"{name:<{col_w}} {format_time(baseline_mean):<13} {format_time(current_mean):<13} {change_str:<13} {status}"
        )

    print(separator)
    if all_passed:
        print(f"All benchmarks within {tolerance}% tolerance.")
    else:
        print(f"One or more benchmarks exceeded {tolerance}% tolerance or are MISSING.")

    return all_passed


def main() -> None:
    if len(sys.argv) < 2:
        print(
            "Usage: benchmark_compare.py <compare-json|check-update> <baseline> <current> [--tolerance=N]"
        )
        sys.exit(ERROR_EXIT)

    command = sys.argv[1]

    if command in ("compare-json", "check-update"):
        if len(sys.argv) < 4:
            print(
                f"Usage: benchmark_compare.py {command} <baseline-file> <current-file> [--tolerance=N]"
            )
            sys.exit(ERROR_EXIT)

        baseline_file = sys.argv[2]
        current_file = sys.argv[3]
        tolerance = 20.0
        for arg in sys.argv[4:]:
            if arg.startswith("--tolerance="):
                try:
                    tolerance = float(arg.split("=", 1)[1])
                except ValueError:
                    print(f"ERROR: invalid tolerance value: {arg}", file=sys.stderr)
                    sys.exit(ERROR_EXIT)

        check = compare_json if command == "compare-json" else baseline_is_current
        passed = check(baseline_file, current_file, tolerance)
        sys.exit(0 if passed else 1)

    else:
        print(f"Unknown command: {command}. Use compare-json or check-update.")
        sys.exit(ERROR_EXIT)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(ERROR_EXIT)
