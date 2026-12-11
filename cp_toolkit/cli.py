"""Command-line interface for cp-toolkit."""

from __future__ import annotations

import argparse
import sys

from cp_toolkit import __version__
from cp_toolkit.badge import THEMES, VALID_LAYOUTS, generate_badge
from cp_toolkit.fetch import fetch_samples
from cp_toolkit.net import NETWORK_ERRORS
from cp_toolkit.stress import run_sample_tests, run_stress_test


def build_parser() -> argparse.ArgumentParser:
    """Create and configure the top-level CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="cp-toolkit",
        description="Stress-testing CLI, sample test-case fetcher, and unified coding profile SVG badge generator.",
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

    fetch_p = sub.add_parser("fetch", help="Fetch sample test cases from a Codeforces or AtCoder problem URL.")
    fetch_p.add_argument("url", help="Problem URL (Codeforces or AtCoder).")
    fetch_p.add_argument("--out-dir", default="samples", help="Directory to save sample_*.in/out files (default: samples).")
    fetch_p.add_argument("--timeout", type=float, default=10.0, help="HTTP timeout in seconds (default: 10.0).")

    test_p = sub.add_parser("test", help="Run a solution against fetched sample_*.in/out test cases.")
    test_p.add_argument("--sol", required=True, help="Path to your solution script or binary.")
    test_p.add_argument("--dir", default="samples", help="Directory containing sample_*.in/out files (default: samples).")
    test_p.add_argument("--timeout", type=float, default=2.0, help="Seconds per sample (default: 2.0).")

    badge_p = sub.add_parser("badge", help="Generate a unified SVG coding profile badge.")
    badge_p.add_argument("--codeforces", help="Codeforces handle.")
    badge_p.add_argument("--leetcode", help="LeetCode username.")
    badge_p.add_argument("--codechef", help="CodeChef username.")
    badge_p.add_argument("--atcoder", help="AtCoder username.")
    badge_p.add_argument("--output", default="cp-stats.svg", help="Output SVG file path.")
    badge_p.add_argument("--theme", choices=tuple(THEMES.keys()), default="dark", help="SVG theme (default: dark).")
    badge_p.add_argument("--layout", choices=VALID_LAYOUTS, default="compact", help="SVG layout (default: compact).")
    badge_p.add_argument("--title", default="Competitive Programming Stats", help="Custom SVG card title.")

    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point for the cp-toolkit CLI."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "stress":
            return run_stress_test(
                sol_path=args.sol,
                brute_path=args.brute,
                gen_path=args.gen,
                runs=args.runs,
                timeout=args.timeout,
                save_fail=args.save_fail,
            )

        if args.command == "fetch":
            try:
                written = fetch_samples(url=args.url, out_dir=args.out_dir, timeout=args.timeout)
                for in_path, out_path in written:
                    print(f"Saved {in_path} and {out_path}")
                print(f"Fetched {len(written)} sample(s) into {args.out_dir}.")
                return 0
            except NETWORK_ERRORS as exc:
                print(f"Error: {exc}", file=sys.stderr)
                return 2

        if args.command == "test":
            return run_sample_tests(
                sol_path=args.sol,
                samples_dir=args.dir,
                timeout=args.timeout,
            )

        if args.command == "badge":
            try:
                out_path = generate_badge(
                    codeforces=args.codeforces,
                    leetcode=args.leetcode,
                    codechef=args.codechef,
                    atcoder=args.atcoder,
                    output=args.output,
                    theme=args.theme,
                    layout=args.layout,
                    title=args.title,
                )
                print(f"Saved SVG badge to {out_path}")
                return 0
            except (ValueError, OSError) as exc:
                print(f"Error: {exc}", file=sys.stderr)
                return 2
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
