# Security Policy

## Supported Versions

| Version | Supported |
| ------- | --------- |
| 0.1.x   | Yes       |

## Security Design

`cp-toolkit` is a zero-dependency Python CLI built exclusively on the Python standard library:

- **Subprocess safety (`cp_toolkit.stress`)**: Executes user-provided scripts/binaries directly via `subprocess.run` without `shell=True`, validates file paths and permissions upfront, enforces configurable timeouts, and handles non-UTF-8 output safely.
- **Network safety (`cp_toolkit.badge`)**: Enforces `https://` requests with explicit TLS certificate verification, blocks redirects to non-HTTPS or localhost/private IP targets, bounds HTTP response sizes to 2 MiB, and validates platform handles before making network calls.
- **SVG/XML safety (`cp_toolkit.badge`)**: Strips XML-illegal control characters, escapes all dynamic text/attributes with `html.escape(..., quote=True)`, and validates accent colors as hex codes.

## Reporting a Vulnerability

If you discover a security issue, please open a private security advisory on GitHub or report it responsibly at:
https://github.com/Aaryan9863/cp-toolkit/security/advisories/new
