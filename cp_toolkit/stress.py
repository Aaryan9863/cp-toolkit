"""Stress-testing runner comparing an optimized solution against a brute-force script."""

from __future__ import annotations

import math
import os
import subprocess
import sys
from pathlib import Path


def _build_cmd(script_path: str) -> list[str]:
    """Validate script/binary path and build the execution command list."""
    path = Path(script_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {script_path}")
    if not path.is_file():
        raise ValueError(f"Expected a file, not a directory: {script_path}")

    resolved = path.resolve()
    if resolved.suffix == ".py":
        return [sys.executable, str(resolved)]
    if not os.access(resolved, os.X_OK):
        raise PermissionError(f"Binary is not executable: {script_path}")
    return [str(resolved)]


def normalize_output(text: str) -> str:
    """Strip trailing spaces per line and outer blank lines for fair comparison."""
    return "\n".join(line.rstrip() for line in text.strip().splitlines())


def _write_failed_input(save_fail: str, test_input: str) -> bool:
    """Safely persist a failing test input to disk without crashing or following symlinks."""
    if not save_fail or not save_fail.strip():
        print("[Warning] Invalid empty save path; failing input not written.", file=sys.stderr)
        return False
    try:
        fail_path = Path(save_fail)
        if fail_path.is_symlink():
            print(f"[Warning] Refusing to overwrite symlink: {save_fail}", file=sys.stderr)
            return False
        if fail_path.exists() and fail_path.is_dir():
            print(f"[Warning] Cannot save failing input: {save_fail} is a directory.", file=sys.stderr)
            return False
        fail_path.parent.mkdir(parents=True, exist_ok=True)
        fail_path.write_text(test_input, encoding="utf-8", errors="replace")
        return True
    except OSError as exc:
        print(f"[Warning] Failed to save input to {save_fail}: {exc}", file=sys.stderr)
        return False


def run_stress_test(
    sol_path: str,
    brute_path: str,
    gen_path: str,
    runs: int = 100,
    timeout: float = 2.0,
    save_fail: str = "failed_input.txt",
) -> int:
    """Run randomized test cases until a mismatch occurs or all runs pass."""
    if runs < 1:
        print("[Error] Number of runs must be at least 1.", file=sys.stderr)
        return 2
    if not math.isfinite(timeout) or timeout <= 0:
        print("[Error] Timeout must be a positive finite number.", file=sys.stderr)
        return 2

    try:
        gen_cmd = _build_cmd(gen_path)
        sol_cmd = _build_cmd(sol_path)
        brute_cmd = _build_cmd(brute_path)
    except (OSError, ValueError) as exc:
        print(f"[Error] {exc}", file=sys.stderr)
        return 2

    run_kwargs = {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": timeout,
        "check": True,
    }

    for i in range(1, runs + 1):
        try:
            gen_proc = subprocess.run(gen_cmd, **run_kwargs)
        except (subprocess.SubprocessError, OSError) as exc:
            print(f"[Error] Generator failed on test #{i}: {exc}", file=sys.stderr)
            return 2

        test_input = gen_proc.stdout

        try:
            brute_proc = subprocess.run(brute_cmd, input=test_input, **run_kwargs)
            sol_proc = subprocess.run(sol_cmd, input=test_input, **run_kwargs)
        except subprocess.TimeoutExpired as exc:
            print(f"[TLE] Process timed out on test #{i}: {exc.cmd}", file=sys.stderr)
            if _write_failed_input(save_fail, test_input):
                print(f"Saved failing input to {save_fail}")
            return 1
        except (subprocess.SubprocessError, OSError) as exc:
            print(f"[Runtime Error] Failed on test #{i}: {exc}", file=sys.stderr)
            if _write_failed_input(save_fail, test_input):
                print(f"Saved failing input to {save_fail}")
            return 1

        expected = normalize_output(brute_proc.stdout)
        actual = normalize_output(sol_proc.stdout)

        if expected != actual:
            saved = _write_failed_input(save_fail, test_input)
            print(f"[FAIL] Mismatch found on test #{i}!")
            location_note = f" (saved to {save_fail})" if saved else ""
            print(f"\n--- Input{location_note} ---\n{test_input.strip()}")
            print(f"\n--- Expected (brute) ---\n{expected}")
            print(f"\n--- Actual (sol) ---\n{actual}")
            return 1

        if i % 10 == 0 or i == runs:
            print(f"[OK] Passed {i}/{runs} tests")

    print(f"All {runs} tests passed.")
    return 0


def run_sample_tests(
    sol_path: str,
    samples_dir: str = "samples",
    timeout: float = 2.0,
) -> int:
    """Run a solution against sample_*.in and sample_*.out pairs in samples_dir."""
    if not math.isfinite(timeout) or timeout <= 0:
        print("[Error] Timeout must be a positive finite number.", file=sys.stderr)
        return 2

    try:
        sol_cmd = _build_cmd(sol_path)
    except (OSError, ValueError) as exc:
        print(f"[Error] {exc}", file=sys.stderr)
        return 2

    root = Path(samples_dir)
    if not root.is_dir():
        print(f"[Error] Samples directory not found: {samples_dir}", file=sys.stderr)
        return 2

    in_files = sorted(root.glob("sample_*.in"))
    if not in_files:
        print(f"[Error] No sample_*.in files found in {samples_dir}", file=sys.stderr)
        return 2

    passed = 0
    total = 0
    for in_file in in_files:
        out_file = in_file.with_suffix(".out")
        if not out_file.is_file():
            continue
        total += 1
        sample_input = in_file.read_text(encoding="utf-8", errors="replace")
        expected = normalize_output(out_file.read_text(encoding="utf-8", errors="replace"))

        try:
            proc = subprocess.run(
                sol_cmd,
                input=sample_input,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                check=True,
            )
        except subprocess.TimeoutExpired:
            print(f"[TLE] {in_file.name}")
            continue
        except (subprocess.SubprocessError, OSError) as exc:
            print(f"[RE]  {in_file.name}: {exc}")
            continue

        actual = normalize_output(proc.stdout)
        if actual == expected:
            print(f"[AC]  {in_file.name}")
            passed += 1
        else:
            print(f"[WA]  {in_file.name}")
            print(f"  Expected: {expected!r}")
            print(f"  Actual:   {actual!r}")

    if total == 0:
        print(f"[Error] No matching sample_*.in/*.out pairs found in {samples_dir}", file=sys.stderr)
        return 2

    print(f"Passed {passed}/{total} samples.")
    return 0 if passed == total else 1
