"""Fetch live competitive programming stats and render a unified SVG badge."""

from __future__ import annotations

from collections.abc import Callable
import html
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

USER_AGENT = "cp-toolkit/0.1.0 (+https://github.com/Aaryan9863/cp-toolkit)"


def _http_get(url: str, timeout: float = 8.0) -> str:
    """Perform an HTTP GET request and return the decoded UTF-8 response body."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def fetch_codeforces(handle: str) -> str:
    """Fetch Codeforces rating and rank for a given handle."""
    try:
        url = f"https://codeforces.com/api/user.info?handles={urllib.parse.quote(handle)}"
        data = json.loads(_http_get(url))
        if data.get("status") == "OK" and data.get("result"):
            user = data["result"][0]
            rating = user.get("rating", "Unrated")
            rank = user.get("rank", "unrated").title()
            return f"{rating} ({rank})" if rating != "Unrated" else "Unrated"
    except Exception:
        pass
    return "Unavailable"


def fetch_leetcode(handle: str) -> str:
    """Fetch total solved problem count from LeetCode's public GraphQL API."""
    try:
        query = (
            "query($username: String!) { matchedUser(username: $username) "
            "{ submitStats: submitStatsGlobal { acSubmissionNum { difficulty count } } } }"
        )
        payload = json.dumps({"query": query, "variables": {"username": handle}}).encode("utf-8")
        req = urllib.request.Request(
            "https://leetcode.com/graphql",
            data=payload,
            headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
        )
        with urllib.request.urlopen(req, timeout=8.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        nums = data["data"]["matchedUser"]["submitStats"]["acSubmissionNum"]
        for item in nums:
            if item.get("difficulty") == "All":
                return f"{item['count']} solved"
    except Exception:
        pass
    return "Unavailable"


def fetch_atcoder(handle: str) -> str:
    """Fetch accepted problem count for an AtCoder user via kenkoooo's API."""
    try:
        url = f"https://kenkoooo.com/atcoder/atcoder-api/v3/user/ac_rank?user={urllib.parse.quote(handle)}"
        data = json.loads(_http_get(url))
        if "count" in data:
            return f"{data['count']} solved"
    except Exception:
        pass
    return "Unavailable"


def fetch_codechef(handle: str) -> str:
    """Fetch CodeChef rating from the user's public profile page."""
    try:
        url = f"https://www.codechef.com/users/{urllib.parse.quote(handle)}"
        page = _http_get(url)
        match = re.search(r'class="rating-number">(\d+)', page)
        if match:
            return f"Rating {match.group(1)}"
    except Exception:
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
        row_svg.append(
            f'  <circle cx="24" cy="{y - 5}" r="4.5" fill="{html.escape(color)}" />\n'
            f'  <text x="38" y="{y}" class="platform">{html.escape(platform)}</text>\n'
            f'  <text x="148" y="{y}" class="handle">@{html.escape(handle)}</text>\n'
            f'  <text x="{width - 20}" y="{y}" text-anchor="end" class="stat">{html.escape(stat)}</text>'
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
  <text x="20" y="34" class="title">{html.escape(title)}</text>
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
    rows: list[tuple[str, str, str, str]] = [
        (name, handle, fetcher(handle), color)
        for name, handle, fetcher, color in platforms
        if handle
    ]

    if not rows:
        raise ValueError("Provide at least one platform handle.")

    svg_content = render_svg(rows)
    out_path = Path(output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(svg_content, encoding="utf-8")
    return out_path
