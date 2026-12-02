"""Unit tests for cp-toolkit."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cp_toolkit.badge import generate_badge, render_svg
from cp_toolkit.cli import main
from cp_toolkit.stress import normalize_output, run_stress_test


class TestCpToolkit(unittest.TestCase):
    def test_normalize_output_strips_trailing_whitespace(self) -> None:
        raw = "  1 2 3  \n4 5  \n\n"
        self.assertEqual(normalize_output(raw), "1 2 3\n4 5")

    def test_render_svg_contains_handles_and_escapes_xml(self) -> None:
        svg = render_svg([("Codeforces", "user&1", "1300 (Pupil)", "#1f8acb")])
        self.assertIn("<svg", svg)
        self.assertIn("user&amp;1", svg)
        self.assertIn("1300 (Pupil)", svg)

    def test_generate_badge_requires_at_least_one_handle(self) -> None:
        with self.assertRaises(ValueError):
            generate_badge()

    def test_generate_badge_writes_svg_with_mocked_fetchers(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            out_file = Path(tmpdir) / "nested" / "stats.svg"
            with (
                patch("cp_toolkit.badge.fetch_codeforces", return_value="1500 (Specialist)"),
                patch("cp_toolkit.badge.fetch_atcoder", return_value="250 solved"),
            ):
                result = generate_badge(
                    codeforces="__Aaryan_",
                    atcoder="Aaryan01",
                    output=str(out_file),
                )
            self.assertEqual(result, out_file)
            content = out_file.read_text(encoding="utf-8")
            self.assertIn("@__Aaryan_", content)
            self.assertIn("1500 (Specialist)", content)
            self.assertIn("@Aaryan01", content)
            self.assertIn("250 solved", content)

    def test_stress_test_passes_matching_solutions(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            gen = tmp / "gen.py"
            brute = tmp / "brute.py"
            sol = tmp / "sol.py"
            gen.write_text("print('2 3')\n", encoding="utf-8")
            brute.write_text("a, b = map(int, input().split())\nprint(a + b)\n", encoding="utf-8")
            sol.write_text("a, b = map(int, input().split())\nprint(f'{a + b}  ')\n", encoding="utf-8")

            code = run_stress_test(str(sol), str(brute), str(gen), runs=3, timeout=2.0)
            self.assertEqual(code, 0)

    def test_stress_test_detects_mismatch_and_saves_input(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            gen = tmp / "gen.py"
            brute = tmp / "brute.py"
            sol = tmp / "sol.py"
            fail_file = tmp / "failed.txt"
            gen.write_text("print('4 5')\n", encoding="utf-8")
            brute.write_text("a, b = map(int, input().split())\nprint(a + b)\n", encoding="utf-8")
            sol.write_text("a, b = map(int, input().split())\nprint(a * b)\n", encoding="utf-8")

            code = run_stress_test(
                str(sol), str(brute), str(gen), runs=5, timeout=2.0, save_fail=str(fail_file)
            )
            self.assertEqual(code, 1)
            self.assertEqual(fail_file.read_text(encoding="utf-8").strip(), "4 5")

    def test_cli_badge_error_returns_exit_code_2(self) -> None:
        self.assertEqual(main(["badge"]), 2)


if __name__ == "__main__":
    unittest.main()
