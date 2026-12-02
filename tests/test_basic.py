"""Unit and safety tests for cp-toolkit."""

import io
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import MagicMock, patch

from cp_toolkit.badge import (
    MAX_RESPONSE_BYTES,
    _HttpsOnlyRedirectHandler,
    _http_request,
    generate_badge,
    render_svg,
)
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

    def test_render_svg_sanitizes_control_chars_and_invalid_color(self) -> None:
        svg = render_svg(
            [("Codeforces", "user\x00name", "1400\x07", "javascript:alert(1)")],
            title="Stats\x01Card",
        )
        self.assertNotIn("\x00", svg)
        self.assertNotIn("\x07", svg)
        self.assertNotIn("\x01", svg)
        self.assertNotIn("javascript:", svg)
        self.assertIn('fill="#58a6ff"', svg)
        self.assertIn("StatsCard", svg)

    def test_generate_badge_requires_at_least_one_handle(self) -> None:
        with self.assertRaises(ValueError):
            generate_badge()

    def test_generate_badge_rejects_unsafe_handles(self) -> None:
        for bad_handle in ["", "../admin", "user?foo=bar", "a b", "x" * 65]:
            with self.assertRaises(ValueError):
                generate_badge(codeforces=bad_handle)

    def test_generate_badge_rejects_directory_and_symlink_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            with self.assertRaises(ValueError):
                generate_badge(codeforces="cf_user", output=tmpdir)

            target = tmp / "target.svg"
            target.write_text("do-not-overwrite", encoding="utf-8")
            link = tmp / "link.svg"
            link.symlink_to(target)
            with self.assertRaises(ValueError):
                generate_badge(codeforces="cf_user", output=str(link))
            self.assertEqual(target.read_text(encoding="utf-8"), "do-not-overwrite")

    def test_generate_badge_writes_svg_with_mocked_fetchers(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            out_file = Path(tmpdir) / "nested" / "stats.svg"
            with patch("cp_toolkit.badge.fetch_codeforces", return_value="1500 (Specialist)"), patch(
                "cp_toolkit.badge.fetch_atcoder", return_value="250 solved"
            ):
                result = generate_badge(
                    codeforces="cf_user",
                    atcoder="ac_user",
                    output=str(out_file),
                )
            self.assertEqual(result, out_file)
            content = out_file.read_text(encoding="utf-8")
            self.assertIn("@cf_user", content)
            self.assertIn("1500 (Specialist)", content)
            self.assertIn("@ac_user", content)
            self.assertIn("250 solved", content)

    def test_http_request_blocks_non_https_urls(self) -> None:
        for url in [
            "http://example.com/api",
            "file:///etc/passwd",
            "ftp://example.com",
            "https://localhost/api",
            "https://127.0.0.1/api",
            "https://169.254.169.254/latest/meta-data/",
        ]:
            with self.assertRaises(ValueError):
                _http_request(url)

    def test_http_request_rejects_invalid_timeout(self) -> None:
        for bad_timeout in [0.0, -1.0, float("nan"), float("inf")]:
            with self.assertRaises(ValueError):
                _http_request("https://example.com", timeout=bad_timeout)

    def test_http_request_enforces_response_size_limit(self) -> None:
        oversized = b"x" * (MAX_RESPONSE_BYTES + 1)
        mock_resp = MagicMock()
        mock_resp.__enter__.return_value = io.BytesIO(oversized)
        mock_resp.__exit__.return_value = False
        with patch("cp_toolkit.badge._HTTPS_OPENER.open", return_value=mock_resp):
            with self.assertRaises(ValueError):
                _http_request("https://example.com/data")

    def test_redirect_handler_blocks_non_https_redirects(self) -> None:
        handler = _HttpsOnlyRedirectHandler()
        req = MagicMock()
        for bad_url in [
            "http://insecure.example.com",
            "file:///etc/passwd",
            "https://127.0.0.1/secret",
            "https://localhost/admin",
        ]:
            with self.assertRaises(urllib.error.URLError):
                handler.redirect_request(req, None, 302, "Found", {}, bad_url)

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
            fail_file = tmp / "nested" / "failed.txt"
            gen.write_text("print('4 5')\n", encoding="utf-8")
            brute.write_text("a, b = map(int, input().split())\nprint(a + b)\n", encoding="utf-8")
            sol.write_text("a, b = map(int, input().split())\nprint(a * b)\n", encoding="utf-8")

            code = run_stress_test(
                str(sol), str(brute), str(gen), runs=5, timeout=2.0, save_fail=str(fail_file)
            )
            self.assertEqual(code, 1)
            self.assertEqual(fail_file.read_text(encoding="utf-8").strip(), "4 5")

    def test_stress_test_refuses_symlink_save_fail(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            gen = tmp / "gen.py"
            brute = tmp / "brute.py"
            sol = tmp / "sol.py"
            target = tmp / "protected.txt"
            link = tmp / "failed_link.txt"
            gen.write_text("print('4 5')\n", encoding="utf-8")
            brute.write_text("print('9')\n", encoding="utf-8")
            sol.write_text("print('20')\n", encoding="utf-8")
            target.write_text("keep-me", encoding="utf-8")
            link.symlink_to(target)

            code = run_stress_test(str(sol), str(brute), str(gen), runs=1, save_fail=str(link))
            self.assertEqual(code, 1)
            self.assertEqual(target.read_text(encoding="utf-8"), "keep-me")

    def test_stress_test_validates_inputs_and_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            valid = tmp / "ok.py"
            valid.write_text("print(1)\n", encoding="utf-8")
            non_exec = tmp / "binary"
            non_exec.write_text("#!/bin/sh\necho 1\n", encoding="utf-8")
            non_exec.chmod(0o644)

            self.assertEqual(run_stress_test(str(valid), str(valid), str(valid), runs=0), 2)
            self.assertEqual(run_stress_test(str(valid), str(valid), str(valid), timeout=-1.0), 2)
            self.assertEqual(run_stress_test(str(tmp / "missing.py"), str(valid), str(valid)), 2)
            self.assertEqual(run_stress_test(str(tmpdir), str(valid), str(valid)), 2)
            self.assertEqual(run_stress_test(str(non_exec), str(valid), str(valid)), 2)

    def test_stress_test_handles_timeout_and_runtime_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            gen = tmp / "gen.py"
            brute = tmp / "brute.py"
            slow = tmp / "slow.py"
            crash = tmp / "crash.py"
            fail_file = tmp / "fail.txt"
            gen.write_text("print('1')\n", encoding="utf-8")
            brute.write_text("print(input())\n", encoding="utf-8")
            slow.write_text("import time\ntime.sleep(2)\n", encoding="utf-8")
            crash.write_text("raise RuntimeError('boom')\n", encoding="utf-8")

            self.assertEqual(
                run_stress_test(str(slow), str(brute), str(gen), runs=1, timeout=0.1, save_fail=str(fail_file)),
                1,
            )
            self.assertEqual(fail_file.read_text(encoding="utf-8").strip(), "1")

            self.assertEqual(
                run_stress_test(str(crash), str(brute), str(gen), runs=1, timeout=2.0, save_fail=str(fail_file)),
                1,
            )

    def test_cli_badge_error_returns_exit_code_2(self) -> None:
        self.assertEqual(main(["badge"]), 2)
        self.assertEqual(main(["badge", "--codeforces", "../bad"]), 2)


if __name__ == "__main__":
    unittest.main()
