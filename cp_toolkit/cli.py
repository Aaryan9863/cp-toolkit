"""Command-line interface for cp-toolkit."""

from __future__ import annotations

import argparse
import sys

from cp_toolkit import __version__
from cp_toolkit.badge import generate_badge
from cp_toolkit.stress import run_stress_test


def build_parser() -> argparse.ArgumentParser:
    """Create and configure the top-level CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="cp-toolkit",
        description="Stress-testing CLI and unified coding profile SVG badge generator.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    stress_p = sub.add_parser("stress", help="Stress-test a solution against a brute-force script.")
    stress_p.add_argument("--sol", required=True, help="Path to your solution script or binary.")
    stress_p.add_argument("--brute", required=True, help="Path to the brute-force reference.")
    stress_p.add_argument("--gen", required=True, help="Path to the random test generator.")
    stress_p.add_argument("--runs", type=int, default=100, help="Number of test cases (default: 100).")
    stress_p.add_argument("--timeout", type=float, default=2.0, help="Seconds per run (default: 2.0).")
    stress_p.add_argument(
        "--save-fail",
        default="failed_input.txt",
        help="File path to save failing input (default: failed_input.txt).",
    )

    badge_p = sub.add_parser("badge", help="Generate a unified SVG coding profile badge.")
    badge_p.add_argument("--codeforces", help="Codeforces handle.")
    badge_p.add_argument("--leetcode", help="LeetCode username.")
    badge_p.add_argument("--codechef", help="CodeChef username.")
    badge_p.add_argument("--atcoder", help="AtCoder username.")
    badge_p.add_argument("--output", default="cp-stats.svg", help="Output SVG file path.")

    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point for the cp-toolkit CLI."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "stress":
        return run_stress_test(
            sol_path=args.sol,
            brute_path=args.brute,
            gen_path=args.gen,
            runs=args.runs,
            timeout=args.timeout,
            save_fail=args.save_fail,
        )

    if args.command == "badge":
        try:
            out_path = generate_badge(
                codeforces=args.codeforces,
                leetcode=args.leetcode,
                codechef=args.codechef,
                atcoder=args.atcoder,
                output=args.output,
            )
            print(f"Saved SVG badge to {out_path}")
            return 0
        except (ValueError, OSError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
