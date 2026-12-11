"""Fetch live competitive programming stats and render a unified SVG badge."""

from __future__ import annotations

from collections.abc import Callable
import html
import json
import math
import re
import urllib.parse
from pathlib import Path

from cp_toolkit.net import NETWORK_ERRORS, http_get, http_request

_HANDLE_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
_HEX_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
_XML_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "bg": "#0d1117",
        "border": "#30363d",
        "card": "#161b22",
        "divider": "#21262d",
        "title": "#f0f6fc",
        "platform": "#e6edf3",
        "handle": "#8b949e",
        "stat": "#58a6ff",
    },
    "light": {
        "bg": "#ffffff",
        "border": "#d0d7de",
        "card": "#f6f8fa",
        "divider": "#d8dee4",
        "title": "#1f2328",
        "platform": "#1f2328",
        "handle": "#656d76",
        "stat": "#0969da",
    },
}

VALID_LAYOUTS = ("compact", "grid")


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
    """Fetch Codeforces rating, rank, and unique solved count for a given handle."""
    try:
        safe_handle = _validate_handle(handle, "Codeforces")
        info_url = f"https://codeforces.com/api/user.info?handles={urllib.parse.quote(safe_handle)}"
        data = json.loads(http_get(info_url))
        rating_str = "Unrated"
        if isinstance(data, dict) and data.get("status") == "OK":
            result = data.get("result")
            if isinstance(result, list) and result and isinstance(result[0], dict):
                user = result[0]
                rating = user.get("rating")
                if isinstance(rating, int) and not isinstance(rating, bool):
                    rank_raw = user.get("rank", "unrated")
                    rank = rank_raw.title() if isinstance(rank_raw, str) else "Unrated"
                    rating_str = f"{rating} ({rank})"

        solved_count: int | None = None
        try:
            status_url = (
                f"https://codeforces.com/api/user.status?handle={urllib.parse.quote(safe_handle)}&from=1&count=2000"
            )
            status_data = json.loads(http_get(status_url))
            if isinstance(status_data, dict) and status_data.get("status") == "OK":
                subs = status_data.get("result")
                if isinstance(subs, list):
                    solved_problems: set[tuple[object, object]] = set()
                    for sub in subs:
                        if isinstance(sub, dict) and sub.get("verdict") == "OK":
                            prob = sub.get("problem")
                            if isinstance(prob, dict):
                                solved_problems.add((prob.get("contestId"), prob.get("index")))
                    solved_count = len(solved_problems)
        except NETWORK_ERRORS:
            pass

        if solved_count is not None:
            return f"{rating_str} · {solved_count} solved" if rating_str != "Unrated" else f"{solved_count} solved"
        return rating_str
    except NETWORK_ERRORS:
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
        body = http_request(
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
    except NETWORK_ERRORS:
        pass
    return "Unavailable"


def fetch_atcoder(handle: str) -> str:
    """Fetch AtCoder rating and accepted problem count."""
    safe_handle = _validate_handle(handle, "AtCoder")
    rating: int | None = None
    solved: int | None = None

    try:
        hist_url = f"https://atcoder.jp/users/{urllib.parse.quote(safe_handle)}/history/json"
        hist_data = json.loads(http_get(hist_url))
        if isinstance(hist_data, list) and hist_data:
            last = hist_data[-1]
            if isinstance(last, dict):
                new_rating = last.get("NewRating")
                if isinstance(new_rating, int) and not isinstance(new_rating, bool):
                    rating = new_rating
    except NETWORK_ERRORS:
        pass

    try:
        ac_url = f"https://kenkoooo.com/atcoder/atcoder-api/v3/user/ac_rank?user={urllib.parse.quote(safe_handle)}"
        ac_data = json.loads(http_get(ac_url))
        if isinstance(ac_data, dict):
            count = ac_data.get("count")
            if isinstance(count, int) and not isinstance(count, bool):
                solved = count
    except NETWORK_ERRORS:
        pass

    if rating is not None and solved is not None:
        return f"Rating {rating} · {solved} solved"
    if rating is not None:
        return f"Rating {rating}"
    if solved is not None:
        return f"{solved} solved"
    return "Unavailable"


def fetch_codechef(handle: str) -> str:
    """Fetch CodeChef rating and solved count from the user's public profile page."""
    try:
        safe_handle = _validate_handle(handle, "CodeChef")
        url = f"https://www.codechef.com/users/{urllib.parse.quote(safe_handle)}"
        page = http_request(url, headers={"Accept": "text/html,application/xhtml+xml"}, timeout=8.0)
        rating_match = re.search(r'class="rating-number">(\d+)', page)
        solved_match = re.search(r"Total Problems Solved:\s*(\d+)", page)
        if rating_match and solved_match:
            return f"Rating {rating_match.group(1)} · {solved_match.group(1)} solved"
        if rating_match:
            return f"Rating {rating_match.group(1)}"
        if solved_match:
            return f"{solved_match.group(1)} solved"
    except NETWORK_ERRORS:
        pass
    return "Unavailable"


def render_svg(
    rows: list[tuple[str, str, str, str]],
    title: str = "Competitive Programming Stats",
    theme: str = "dark",
    layout: str = "compact",
) -> str:
    """Render a themed SVG card from (platform, handle, stat, accent_color) rows."""
    if theme not in THEMES:
        raise ValueError(f"Unsupported theme {theme!r}. Choose from: {', '.join(THEMES)}.")
    if layout not in VALID_LAYOUTS:
        raise ValueError(f"Unsupported layout {layout!r}. Choose from: {', '.join(VALID_LAYOUTS)}.")
    if not isinstance(title, str) or not title.strip() or len(title) > 120:
        raise ValueError("Title must be a non-empty string of at most 120 characters.")

    palette = THEMES[theme]
    row_svg: list[str] = []

    if layout == "compact":
        width = 480
        row_height = 34
        height = 58 + max(len(rows), 1) * row_height + 16
        for idx, (platform, handle, stat, color) in enumerate(rows):
            y = 74 + idx * row_height
            safe_color = _sanitize_color(color)
            row_svg.append(
                f'  <circle cx="24" cy="{y - 5}" r="4.5" fill="{safe_color}" />\n'
                f'  <text x="38" y="{y}" class="platform">{_sanitize_xml_text(platform)}</text>\n'
                f'  <text x="148" y="{y}" class="handle">@{_sanitize_xml_text(handle)}</text>\n'
                f'  <text x="{width - 20}" y="{y}" text-anchor="end" class="stat">{_sanitize_xml_text(stat)}</text>'
            )
    else:
        width = 576
        card_w = 260
        card_h = 64
        gap_x = 16
        gap_y = 12
        grid_rows = max(math.ceil(len(rows) / 2), 1)
        height = 60 + grid_rows * card_h + max(grid_rows - 1, 0) * gap_y + 18
        for idx, (platform, handle, stat, color) in enumerate(rows):
            col = idx % 2
            grid_r = idx // 2
            x = 20 + col * (card_w + gap_x)
            y = 60 + grid_r * (card_h + gap_y)
            safe_color = _sanitize_color(color)
            row_svg.append(
                f'  <rect x="{x}" y="{y}" width="{card_w}" height="{card_h}" rx="8" class="card" />\n'
                f'  <circle cx="{x + 16}" cy="{y + 21}" r="4.5" fill="{safe_color}" />\n'
                f'  <text x="{x + 28}" y="{y + 25}" class="platform">{_sanitize_xml_text(platform)}</text>\n'
                f'  <text x="{x + card_w - 12}" y="{y + 25}" text-anchor="end" class="handle">@{_sanitize_xml_text(handle)}</text>\n'
                f'  <text x="{x + 14}" y="{y + 49}" class="stat">{_sanitize_xml_text(stat)}</text>'
            )

    body = "\n".join(row_svg)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
  <style>
    .bg {{ fill: {palette["bg"]}; stroke: {palette["border"]}; stroke-width: 1; }}
    .card {{ fill: {palette["card"]}; stroke: {palette["border"]}; stroke-width: 1; }}
    .title {{ fill: {palette["title"]}; font: 600 15px -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}
    .platform {{ fill: {palette["platform"]}; font: 600 13px -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}
    .handle {{ fill: {palette["handle"]}; font: 400 12px ui-monospace, SFMono-Regular, Menlo, monospace; }}
    .stat {{ fill: {palette["stat"]}; font: 600 13px -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}
  </style>
  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" class="bg" />
  <text x="20" y="34" class="title">{_sanitize_xml_text(title)}</text>
  <line x1="20" y1="46" x2="{width - 20}" y2="46" stroke="{palette["divider"]}" stroke-width="1" />
{body}
</svg>
"""


def generate_badge(
    codeforces: str | None = None,
    leetcode: str | None = None,
    codechef: str | None = None,
    atcoder: str | None = None,
    output: str = "cp-stats.svg",
    theme: str = "dark",
    layout: str = "compact",
    title: str = "Competitive Programming Stats",
) -> Path:
    """Fetch stats for provided handles and write the SVG badge to disk."""
    if theme not in THEMES:
        raise ValueError(f"Unsupported theme {theme!r}. Choose from: {', '.join(THEMES)}.")
    if layout not in VALID_LAYOUTS:
        raise ValueError(f"Unsupported layout {layout!r}. Choose from: {', '.join(VALID_LAYOUTS)}.")
    if not isinstance(title, str) or not title.strip() or len(title) > 120:
        raise ValueError("Title must be a non-empty string of at most 120 characters.")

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

    svg_content = render_svg(rows, title=title, theme=theme, layout=layout)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(svg_content, encoding="utf-8")
    return out_path
