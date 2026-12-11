"""Unit and safety tests for cp-toolkit."""

import io
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import MagicMock, patch

from cp_toolkit.badge import generate_badge, render_svg
from cp_toolkit.cli import main
from cp_toolkit.fetch import fetch_samples, parse_atcoder_samples, parse_codeforces_samples
from cp_toolkit.net import MAX_RESPONSE_BYTES, HttpsOnlyRedirectHandler, http_request
from cp_toolkit.stress import normalize_output, run_sample_tests, run_stress_test


class TestCpToolkit(unittest.TestCase):
    def test_normalize_output_strips_trailing_whitespace(self) -> None:
        raw = "  1 2 3  \n4 5  \n\n"
        self.assertEqual(normalize_output(raw), "1 2 3\n4 5")

    def test_render_svg_contains_handles_and_escapes_xml(self) -> None:
        svg = render_svg([("Codeforces", "user&1", "1300 (Pupil)", "#1f8acb")])
        self.assertIn("<svg", svg)
        self.assertIn("user&amp;1", svg)
        self.assertIn("1300 (Pupil)", svg)

    def test_render_svg_supports_light_theme_and_grid_layout(self) -> None:
        rows = [
            ("Codeforces", "cf_user", "1500 (Specialist)", "#1f8acb"),
            ("LeetCode", "lc_user", "420 solved", "#ffa116"),
            ("AtCoder", "ac_user", "250 solved", "#c9d1d9"),
        ]
        svg = render_svg(rows, title="My Stats", theme="light", layout="grid")
        self.assertIn("#ffffff", svg)
        self.assertIn('width="576"', svg)
        self.assertIn('class="card"', svg)
        self.assertIn("My Stats", svg)

    def test_render_svg_rejects_invalid_theme_or_layout(self) -> None:
        rows = [("Codeforces", "cf_user", "Unrated", "#1f8acb")]
        with self.assertRaises(ValueError):
            render_svg(rows, theme="neon")
        with self.assertRaises(ValueError):
            render_svg(rows, layout="floating")
        with self.assertRaises(ValueError):
            render_svg(rows, title="   ")
        with self.assertRaises(ValueError):
            render_svg(rows, title="x" * 121)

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
                    theme="light",
                    layout="grid",
                )
            self.assertEqual(result, out_file)
            content = out_file.read_text(encoding="utf-8")
            self.assertIn("@cf_user", content)
            self.assertIn("1500 (Specialist)", content)
            self.assertIn("@ac_user", content)
            self.assertIn("250 solved", content)
            self.assertIn("#ffffff", content)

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
                http_request(url)

    def test_http_request_rejects_invalid_timeout(self) -> None:
        for bad_timeout in [0.0, -1.0, float("nan"), float("inf")]:
            with self.assertRaises(ValueError):
                http_request("https://example.com", timeout=bad_timeout)

    def test_http_request_enforces_response_size_limit(self) -> None:
        oversized = b"x" * (MAX_RESPONSE_BYTES + 1)
        mock_resp = MagicMock()
        mock_resp.__enter__.return_value = io.BytesIO(oversized)
        mock_resp.__exit__.return_value = False
        with patch("cp_toolkit.net._HTTPS_OPENER.open", return_value=mock_resp):
            with self.assertRaises(ValueError):
                http_request("https://example.com/data")

    def test_redirect_handler_blocks_non_https_redirects(self) -> None:
        handler = HttpsOnlyRedirectHandler()
        req = MagicMock()
        for bad_url in [
            "http://insecure.example.com",
            "file:///etc/passwd",
            "https://127.0.0.1/secret",
            "https://localhost/admin",
        ]:
            with self.assertRaises(urllib.error.URLError):
                handler.redirect_request(req, None, 302, "Found", {}, bad_url)

    def test_parse_codeforces_and_atcoder_samples(self) -> None:
        cf_html = (
            '<div class="sample-test">'
            '<div class="input"><div class="title">Input</div>'
            '<pre><div class="test-example-line">1 2</div><div class="test-example-line">3 4</div></pre></div>'
            '<div class="output"><div class="title">Output</div><pre>3<br/>7</pre></div>'
            "</div>"
        )
        self.assertEqual(parse_codeforces_samples(cf_html), [("1 2\n3 4\n", "3\n7\n")])

        ac_html = (
            '<span class="lang-en">'
            "<h3>Sample Input 1</h3><pre>5 6\n</pre>"
            "<h3>Sample Output 1</h3><pre>11\n</pre>"
            '</span><span class="lang-ja"><h3>入力例 1</h3><pre>5 6\n</pre></span>'
        )
        self.assertEqual(parse_atcoder_samples(ac_html), [("5 6\n", "11\n")])

    def test_fetch_samples_writes_files_and_rejects_bad_urls_or_symlinks(self) -> None:
        with self.assertRaises(ValueError):
            fetch_samples("https://evil.example.com/contest/1/problem/A")

        cf_html = (
            '<div class="input"><div class="title">Input</div><pre>2 3</pre></div>'
            '<div class="output"><div class="title">Output</div><pre>5</pre></div>'
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            out_dir = Path(tmpdir) / "samples"
            with patch("cp_toolkit.fetch.http_get", return_value=cf_html):
                written = fetch_samples("https://codeforces.com/contest/1/problem/A", out_dir=str(out_dir))
            self.assertEqual(len(written), 1)
            self.assertEqual((out_dir / "sample_1.in").read_text(encoding="utf-8"), "2 3\n")
            self.assertEqual((out_dir / "sample_1.out").read_text(encoding="utf-8"), "5\n")

            sym_dir = Path(tmpdir) / "sym_samples"
            sym_dir.symlink_to(out_dir)
            with patch("cp_toolkit.fetch.http_get", return_value=cf_html):
                with self.assertRaises(ValueError):
                    fetch_samples("https://codeforces.com/contest/1/problem/A", out_dir=str(sym_dir))

    def test_run_sample_tests_passes_and_detects_wa(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            samples = tmp / "samples"
            samples.mkdir()
            (samples / "sample_1.in").write_text("2 3\n", encoding="utf-8")
            (samples / "sample_1.out").write_text("5\n", encoding="utf-8")

            good_sol = tmp / "good.py"
            good_sol.write_text("a, b = map(int, input().split())\nprint(a + b)\n", encoding="utf-8")
            bad_sol = tmp / "bad.py"
            bad_sol.write_text("a, b = map(int, input().split())\nprint(a * b)\n", encoding="utf-8")

            self.assertEqual(run_sample_tests(str(good_sol), samples_dir=str(samples)), 0)
            self.assertEqual(run_sample_tests(str(bad_sol), samples_dir=str(samples)), 1)
            self.assertEqual(run_sample_tests(str(good_sol), samples_dir=str(tmp / "missing")), 2)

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

    def test_fetchers_include_rating_and_solved_counts(self) -> None:
        from cp_toolkit.badge import fetch_atcoder, fetch_codechef, fetch_codeforces

        cf_info = '{"status":"OK","result":[{"rating":1304,"rank":"pupil"}]}'
        cf_status = (
            '{"status":"OK","result":['
            '{"verdict":"OK","problem":{"contestId":1,"index":"A"}},'
            '{"verdict":"OK","problem":{"contestId":1,"index":"A"}},'
            '{"verdict":"OK","problem":{"contestId":2,"index":"B"}}'
            "]}"
        )
        with patch("cp_toolkit.badge.http_get", side_effect=[cf_info, cf_status]):
            self.assertEqual(fetch_codeforces("cf_user"), "1304 (Pupil) · 2 solved")

        with patch("cp_toolkit.badge.http_get", side_effect=['[{"NewRating":479}]', '{"count":59}']):
            self.assertEqual(fetch_atcoder("ac_user"), "Rating 479 · 59 solved")

        cc_html = '<div class="rating-number">1544</div><h3>Total Problems Solved: 108</h3>'
        with patch("cp_toolkit.badge.http_request", return_value=cc_html):
            self.assertEqual(fetch_codechef("cc_user"), "Rating 1544 · 108 solved")

    def test_cli_error_codes(self) -> None:
        self.assertEqual(main(["badge"]), 2)
        self.assertEqual(main(["badge", "--codeforces", "../bad"]), 2)
        self.assertEqual(main(["fetch", "https://example.com/bad"]), 2)


if __name__ == "__main__":
    unittest.main()
