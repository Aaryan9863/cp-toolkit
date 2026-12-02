"""Fetch live competitive programming stats and render a unified SVG badge."""

from __future__ import annotations

from collections.abc import Callable
import html
import http.client
import ipaddress
import json
import math
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

USER_AGENT = "cp-toolkit/0.1.0 (+https://github.com/Aaryan9863/cp-toolkit)"
MAX_RESPONSE_BYTES = 2 * 1024 * 1024  # 2 MiB upper bound on HTTP responses

_HANDLE_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
_HEX_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
_XML_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_NETWORK_ERRORS = (
    urllib.error.URLError,
    http.client.HTTPException,
    TimeoutError,
    OSError,
    ValueError,
    KeyError,
    TypeError,
)


def _validate_https_url(url: str) -> urllib.parse.ParseResult:
    """Validate that a URL is public HTTPS and does not target localhost or local IPs."""
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme.lower() != "https" or not parsed.netloc or not host:
        raise ValueError(f"Only HTTPS URLs are allowed: {url}")
    if host == "localhost" or host.endswith(".local"):
        raise ValueError(f"Blocked local host URL: {url}")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return parsed
    if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
        raise ValueError(f"Blocked non-public IP URL: {url}")
    return parsed


class _HttpsOnlyRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Reject HTTP redirects to non-HTTPS or non-public targets."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        try:
            _validate_https_url(newurl)
        except ValueError as exc:
            raise urllib.error.URLError(str(exc)) from exc
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_SSL_CONTEXT = ssl.create_default_context()
_SSL_CONTEXT.minimum_version = ssl.TLSVersion.TLSv1_2
_HTTPS_OPENER = urllib.request.build_opener(
    urllib.request.HTTPSHandler(context=_SSL_CONTEXT),
    _HttpsOnlyRedirectHandler,
)


def _http_request(
    url: str,
    data: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 8.0,
) -> str:
    """Perform a size-bounded HTTPS request with TLS verification."""
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("HTTP timeout must be a positive finite number.")

    parsed = _validate_https_url(url)

    req_headers = {"User-Agent": USER_AGENT}
    if headers:
        req_headers.update(headers)

    req = urllib.request.Request(url, data=data, headers=req_headers)
    with _HTTPS_OPENER.open(req, timeout=timeout) as resp:
        raw = resp.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ValueError(f"Response from {parsed.netloc} exceeded {MAX_RESPONSE_BYTES} bytes.")
    return raw.decode("utf-8", errors="replace")


def _http_get(url: str, timeout: float = 8.0) -> str:
    """Perform an HTTPS GET request and return the decoded UTF-8 response body."""
    return _http_request(url, timeout=timeout)


def _validate_handle(handle: str, platform: str) -> str:
    """Validate that a competitive programming handle contains only safe characters."""
    if not isinstance(handle, str) or not _HANDLE_RE.fullmatch(handle):
        raise ValueError(
            f"Invalid {platform} handle {handle!r}: must be 1-64 chars of [A-Za-z0-9_.-]."
        )
    return handle


def _sanitize_xml_text(text: str) -> str:
    """Strip XML-illegal control characters and escape special XML characters."""
    cleaned = _XML_CTRL_RE.sub("", text)
    return html.escape(cleaned, quote=True)


def _sanitize_color(color: str) -> str:
    """Allow only valid hex colors to prevent SVG attribute/CSS injection."""
    return color if _HEX_COLOR_RE.fullmatch(color) else "#58a6ff"


def fetch_codeforces(handle: str) -> str:
    """Fetch Codeforces rating and rank for a given handle."""
    try:
        safe_handle = _validate_handle(handle, "Codeforces")
        url = f"https://codeforces.com/api/user.info?handles={urllib.parse.quote(safe_handle)}"
        data = json.loads(_http_get(url))
        if isinstance(data, dict) and data.get("status") == "OK":
            result = data.get("result")
            if isinstance(result, list) and result and isinstance(result[0], dict):
                user = result[0]
                rating = user.get("rating")
                if isinstance(rating, int) and not isinstance(rating, bool):
                    rank_raw = user.get("rank", "unrated")
                    rank = rank_raw.title() if isinstance(rank_raw, str) else "Unrated"
                    return f"{rating} ({rank})"
                return "Unrated"
    except _NETWORK_ERRORS:
        pass
    return "Unavailable"


def fetch_leetcode(handle: str) -> str:
    """Fetch total solved problem count from LeetCode's public GraphQL API."""
    try:
        safe_handle = _validate_handle(handle, "LeetCode")
        query = (
            "query($username: String!) { matchedUser(username: $username) "
            "{ submitStats: submitStatsGlobal { acSubmissionNum { difficulty count } } } }"
        )
        payload = json.dumps({"query": query, "variables": {"username": safe_handle}}).encode("utf-8")
        body = _http_request(
            "https://leetcode.com/graphql",
            data=payload,
            headers={"Content-Type": "application/json"},
            timeout=8.0,
        )
        data = json.loads(body)
        nums = data["data"]["matchedUser"]["submitStats"]["acSubmissionNum"]
        if isinstance(nums, list):
            for item in nums:
                if isinstance(item, dict) and item.get("difficulty") == "All":
                    count = item.get("count")
                    if isinstance(count, int) and not isinstance(count, bool):
                        return f"{count} solved"
    except _NETWORK_ERRORS:
        pass
    return "Unavailable"


def fetch_atcoder(handle: str) -> str:
    """Fetch accepted problem count for an AtCoder user via kenkoooo's API."""
    try:
        safe_handle = _validate_handle(handle, "AtCoder")
        url = f"https://kenkoooo.com/atcoder/atcoder-api/v3/user/ac_rank?user={urllib.parse.quote(safe_handle)}"
        data = json.loads(_http_get(url))
        if isinstance(data, dict):
            count = data.get("count")
            if isinstance(count, int) and not isinstance(count, bool):
                return f"{count} solved"
    except _NETWORK_ERRORS:
        pass
    return "Unavailable"


def fetch_codechef(handle: str) -> str:
    """Fetch CodeChef rating from the user's public profile page."""
    try:
        safe_handle = _validate_handle(handle, "CodeChef")
        url = f"https://www.codechef.com/users/{urllib.parse.quote(safe_handle)}"
        page = _http_get(url)
        match = re.search(r'class="rating-number">(\d+)', page)
        if match:
            return f"Rating {match.group(1)}"
    except _NETWORK_ERRORS:
        pass
    return "Unavailable"


def render_svg(rows: list[tuple[str, str, str, str]], title: str = "Competitive Programming Stats") -> str:
    """Render a clean dark-themed SVG card from (platform, handle, stat, accent_color) rows."""
    width = 460
    row_height = 34
    height = 58 + max(len(rows), 1) * row_height + 16

    row_svg = []
    for idx, (platform, handle, stat, color) in enumerate(rows):
        y = 74 + idx * row_height
        safe_color = _sanitize_color(color)
        row_svg.append(
            f'  <circle cx="24" cy="{y - 5}" r="4.5" fill="{safe_color}" />\n'
            f'  <text x="38" y="{y}" class="platform">{_sanitize_xml_text(platform)}</text>\n'
            f'  <text x="148" y="{y}" class="handle">@{_sanitize_xml_text(handle)}</text>\n'
            f'  <text x="{width - 20}" y="{y}" text-anchor="end" class="stat">{_sanitize_xml_text(stat)}</text>'
        )

    body = "\n".join(row_svg)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
  <style>
    .bg {{ fill: #0d1117; stroke: #30363d; stroke-width: 1; }}
    .title {{ fill: #f0f6fc; font: 600 15px -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}
    .platform {{ fill: #e6edf3; font: 600 13px -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}
    .handle {{ fill: #8b949e; font: 400 12px ui-monospace, SFMono-Regular, Menlo, monospace; }}
    .stat {{ fill: #58a6ff; font: 600 13px -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}
  </style>
  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" class="bg" />
  <text x="20" y="34" class="title">{_sanitize_xml_text(title)}</text>
  <line x1="20" y1="46" x2="{width - 20}" y2="46" stroke="#21262d" stroke-width="1" />
{body}
</svg>
"""


def generate_badge(
    codeforces: str | None = None,
    leetcode: str | None = None,
    codechef: str | None = None,
    atcoder: str | None = None,
    output: str = "cp-stats.svg",
) -> Path:
    """Fetch stats for provided handles and write the SVG badge to disk."""
    platforms: list[tuple[str, str | None, Callable[[str], str], str]] = [
        ("Codeforces", codeforces, fetch_codeforces, "#1f8acb"),
        ("LeetCode", leetcode, fetch_leetcode, "#ffa116"),
        ("CodeChef", codechef, fetch_codechef, "#9b7653"),
        ("AtCoder", atcoder, fetch_atcoder, "#c9d1d9"),
    ]

    selected = [
        (name, _validate_handle(handle, name), fetcher, color)
        for name, handle, fetcher, color in platforms
        if handle is not None
    ]

    if not selected:
        raise ValueError("Provide at least one platform handle.")

    if not output or not output.strip():
        raise ValueError("Output path must not be empty.")

    out_path = Path(output)
    if out_path.is_symlink():
        raise ValueError(f"Refusing to overwrite symlink output path: {output}")
    if out_path.exists() and out_path.is_dir():
        raise ValueError(f"Output path is a directory, expected a file path: {output}")

    rows: list[tuple[str, str, str, str]] = [
        (name, handle, fetcher(handle), color)
        for name, handle, fetcher, color in selected
    ]

    svg_content = render_svg(rows)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(svg_content, encoding="utf-8")
    return out_path
