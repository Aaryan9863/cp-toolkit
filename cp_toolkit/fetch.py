"""Fetch sample input/output test cases from competitive programming problem URLs."""

from __future__ import annotations

import html
import re
import urllib.parse
from pathlib import Path

from cp_toolkit.net import http_get, validate_https_url

_CF_URL_RE = re.compile(
    r"^/(?:contest/\d+/problem/[A-Za-z0-9]+|problemset/problem/\d+/[A-Za-z0-9]+|gym/\d+/problem/[A-Za-z0-9]+)/?$"
)
_ATCODER_URL_RE = re.compile(r"^/contests/[A-Za-z0-9_-]+/tasks/[A-Za-z0-9_-]+/?$")

_CF_BLOCK_RE = re.compile(
    r'<div class="(input|output)">\s*<div class="title">[^<]*</div>\s*<pre[^>]*>(.*?)</pre>\s*</div>',
    re.DOTALL | re.IGNORECASE,
)
_ATCODER_BLOCK_RE = re.compile(
    r"<h3>\s*(?:Sample Input|Sample Output|入力例|出力例)\s*(\d+)\s*</h3>\s*(?:<[^>]+>\s*)*<pre[^>]*>(.*?)</pre>",
    re.DOTALL | re.IGNORECASE,
)
_ATCODER_KIND_RE = re.compile(
    r"<h3>\s*(Sample Input|Sample Output|入力例|出力例)\s*\d+\s*</h3>",
    re.IGNORECASE,
)
_LINE_DIV_RE = re.compile(r"<div[^>]*class=\"[^\"]*test-example-line[^\"]*\"[^>]*>(.*?)</div>", re.DOTALL | re.IGNORECASE)
_BR_RE = re.compile(r"<br\s*/?>", re.IGNORECASE)
_TAG_RE = re.compile(r"<[^>]+>")


def _clean_pre_html(raw_html: str) -> str:
    """Convert HTML inside a <pre> block into clean plain-text test data."""
    text = _LINE_DIV_RE.sub(lambda m: m.group(1) + "\n", raw_html)
    text = _BR_RE.sub("\n", text)
    text = _TAG_RE.sub("", text)
    text = html.unescape(text)
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").splitlines()]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return ("\n".join(lines) + "\n") if lines else ""


def parse_codeforces_samples(page_html: str) -> list[tuple[str, str]]:
    """Extract (input, output) sample pairs from a Codeforces problem HTML page."""
    inputs: list[str] = []
    outputs: list[str] = []
    for kind, content in _CF_BLOCK_RE.findall(page_html):
        cleaned = _clean_pre_html(content)
        if kind.lower() == "input":
            inputs.append(cleaned)
        else:
            outputs.append(cleaned)
    return list(zip(inputs, outputs))


def parse_atcoder_samples(page_html: str) -> list[tuple[str, str]]:
    """Extract (input, output) sample pairs from an AtCoder task HTML page."""
    # Prefer English section if bilingual page includes both <span class="lang-en"> and <span class="lang-ja">
    lang_en_match = re.search(r'<span class="lang-en">(.*?)</span>\s*<span class="lang-ja">', page_html, re.DOTALL)
    scoped_html = lang_en_match.group(1) if lang_en_match else page_html

    inputs: dict[str, str] = {}
    outputs: dict[str, str] = {}
    for match in _ATCODER_BLOCK_RE.finditer(scoped_html):
        idx = match.group(1)
        cleaned = _clean_pre_html(match.group(2))
        kind_match = _ATCODER_KIND_RE.search(match.group(0))
        kind = kind_match.group(1).lower() if kind_match else ""
        if "input" in kind or "入力" in kind:
            inputs.setdefault(idx, cleaned)
        else:
            outputs.setdefault(idx, cleaned)

    pairs: list[tuple[str, str]] = []
    for idx in sorted(inputs.keys(), key=int):
        if idx in outputs:
            pairs.append((inputs[idx], outputs[idx]))
    return pairs


def _detect_platform(url: str) -> str:
    """Validate problem URL against supported competitive programming judges."""
    parsed = validate_https_url(url)
    host = (parsed.hostname or "").lower()
    path = parsed.path

    if host in {"codeforces.com", "www.codeforces.com"} and _CF_URL_RE.fullmatch(path):
        return "codeforces"
    if host == "atcoder.jp" and _ATCODER_URL_RE.fullmatch(path):
        return "atcoder"
    raise ValueError(
        "Unsupported problem URL. Supported formats:\n"
        "  - https://codeforces.com/contest/<id>/problem/<index>\n"
        "  - https://codeforces.com/problemset/problem/<id>/<index>\n"
        "  - https://atcoder.jp/contests/<contest>/tasks/<task>"
    )


def fetch_samples(url: str, out_dir: str = "samples", timeout: float = 10.0) -> list[tuple[Path, Path]]:
    """Fetch sample test cases from a problem URL and save them to out_dir."""
    if not out_dir or not out_dir.strip():
        raise ValueError("Output directory must not be empty.")

    platform = _detect_platform(url)
    page_html = http_get(url, timeout=timeout)

    if platform == "codeforces":
        samples = parse_codeforces_samples(page_html)
    else:
        samples = parse_atcoder_samples(page_html)

    if not samples:
        raise ValueError(
            "No sample test cases found on the page (the problem may require login or Cloudflare verification)."
        )

    target_dir = Path(out_dir)
    if target_dir.is_symlink():
        raise ValueError(f"Refusing to write into symlink directory: {out_dir}")
    if target_dir.exists() and not target_dir.is_dir():
        raise ValueError(f"Output path exists and is not a directory: {out_dir}")
    target_dir.mkdir(parents=True, exist_ok=True)

    written: list[tuple[Path, Path]] = []
    for idx, (sample_in, sample_out) in enumerate(samples, start=1):
        in_path = target_dir / f"sample_{idx}.in"
        out_path = target_dir / f"sample_{idx}.out"
        for file_path in (in_path, out_path):
            if file_path.is_symlink():
                raise ValueError(f"Refusing to overwrite symlink file: {file_path}")
        in_path.write_text(sample_in, encoding="utf-8")
        out_path.write_text(sample_out, encoding="utf-8")
        written.append((in_path, out_path))

    return written
