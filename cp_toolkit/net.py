"""Shared HTTPS-only, SSRF-safe, size-bounded HTTP client utilities."""

from __future__ import annotations

import http.client
import ipaddress
import math
import ssl
import urllib.error
import urllib.parse
import urllib.request

from cp_toolkit import __version__

USER_AGENT = f"cp-toolkit/{__version__} (+https://github.com/Aaryan9863/cp-toolkit)"
MAX_RESPONSE_BYTES = 2 * 1024 * 1024  # 2 MiB upper bound on HTTP responses

NETWORK_ERRORS = (
    urllib.error.URLError,
    http.client.HTTPException,
    TimeoutError,
    OSError,
    ValueError,
    KeyError,
    TypeError,
)


def validate_https_url(url: str) -> urllib.parse.ParseResult:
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


class HttpsOnlyRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Reject HTTP redirects to non-HTTPS or non-public targets."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        try:
            validate_https_url(newurl)
        except ValueError as exc:
            raise urllib.error.URLError(str(exc)) from exc
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_SSL_CONTEXT = ssl.create_default_context()
_SSL_CONTEXT.minimum_version = ssl.TLSVersion.TLSv1_2
_HTTPS_OPENER = urllib.request.build_opener(
    urllib.request.HTTPSHandler(context=_SSL_CONTEXT),
    HttpsOnlyRedirectHandler,
)


def http_request(
    url: str,
    data: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 8.0,
) -> str:
    """Perform a size-bounded HTTPS request with TLS 1.2+ verification."""
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("HTTP timeout must be a positive finite number.")

    parsed = validate_https_url(url)

    req_headers = {"User-Agent": USER_AGENT}
    if headers:
        req_headers.update(headers)

    req = urllib.request.Request(url, data=data, headers=req_headers)
    with _HTTPS_OPENER.open(req, timeout=timeout) as resp:
        raw = resp.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ValueError(f"Response from {parsed.netloc} exceeded {MAX_RESPONSE_BYTES} bytes.")
    return raw.decode("utf-8", errors="replace")


def http_get(url: str, timeout: float = 8.0) -> str:
    """Perform an HTTPS GET request and return the decoded UTF-8 response body."""
    return http_request(url, timeout=timeout)
