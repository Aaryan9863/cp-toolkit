"""Stress-testing runner comparing an optimized solution against a brute-force script."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def _build_cmd(script_path: str) -> list[str]:
    """Build the command list for executing a Python script or compiled binary."""
    path = Path(script_path)
    if path.suffix == ".py":
        return [sys.executable, str(path)]
    return [str(path)]


def normalize_output(text: str) -> str:
    """Strip trailing spaces per line and outer blank lines for fair comparison."""
    return "\n".join(line.rstrip() for line in text.strip().splitlines())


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

    gen_cmd = _build_cmd(gen_path)
    sol_cmd = _build_cmd(sol_path)
    brute_cmd = _build_cmd(brute_path)

    for i in range(1, runs + 1):
        try:
            gen_proc = subprocess.run(
                gen_cmd, capture_output=True, text=True, timeout=timeout, check=True
            )
        except (subprocess.SubprocessError, OSError) as exc:
            print(f"[Error] Generator failed on test #{i}: {exc}", file=sys.stderr)
            return 2

        test_input = gen_proc.stdout

        try:
            brute_proc = subprocess.run(
                brute_cmd, input=test_input, capture_output=True, text=True, timeout=timeout, check=True
            )
            sol_proc = subprocess.run(
                sol_cmd, input=test_input, capture_output=True, text=True, timeout=timeout, check=True
            )
        except subprocess.TimeoutExpired as exc:
            print(f"[TLE] Process timed out on test #{i}: {exc.cmd}", file=sys.stderr)
            Path(save_fail).write_text(test_input, encoding="utf-8")
            print(f"Saved failing input to {save_fail}")
            return 1
        except (subprocess.SubprocessError, OSError) as exc:
            print(f"[Runtime Error] Failed on test #{i}: {exc}", file=sys.stderr)
            Path(save_fail).write_text(test_input, encoding="utf-8")
            print(f"Saved failing input to {save_fail}")
            return 1

        expected = normalize_output(brute_proc.stdout)
        actual = normalize_output(sol_proc.stdout)

        if expected != actual:
            Path(save_fail).write_text(test_input, encoding="utf-8")
            print(f"[FAIL] Mismatch found on test #{i}!")
            print(f"\n--- Input (saved to {save_fail}) ---\n{test_input.strip()}")
            print(f"\n--- Expected (brute) ---\n{expected}")
            print(f"\n--- Actual (sol) ---\n{actual}")
            return 1

        if i % 10 == 0 or i == runs:
            print(f"[OK] Passed {i}/{runs} tests")

    print(f"All {runs} tests passed.")
    return 0
