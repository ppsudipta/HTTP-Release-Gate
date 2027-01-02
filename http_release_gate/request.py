"""Validate a loopback request before opening any connection."""
import argparse
import json
import os
import re
import ssl
from dataclasses import dataclass, field

from .shape import FIELD_TYPES, matches_field_type


@dataclass(frozen=True)
class Request:
    timeout_ms: int = 2000
    deadline_ms: int | None = None
    expected: tuple = ()
    expected_statuses: tuple[int, ...] = (200,)
    min_items: int | None = None
    max_items: int | None = None
    keep_alive: bool = False
    shape: dict | None = field(default=None, repr=False)
    ignore_fields: tuple[str, ...] = ()
    capture_shape: bool = False
    tls: ssl.SSLContext | None = None
    authorization: str | None = field(default=None, repr=False)
    headers: tuple[tuple[str, str], ...] = field(default=(), repr=False)
    body: bytes | None = field(default=None, repr=False)
    method: str = "GET"
    content_type: str | None = None
    required_header: str | None = None
    expected_type: str | None = None
    pointer: tuple[str, ...] | None = field(default=None, repr=False)
    phase_timings: bool = False
    match_header: str | None = field(default=None, repr=False)


_TOKEN = r"[A-Za-z0-9!#$%&'*+.^_`|~-]+"
_RESERVED_HEADERS = frozenset({
    "authorization",
    "proxy-authorization",
    "cookie",
    "set-cookie",
    "host",
    "forwarded",
    "x-forwarded-for",
    "x-forwarded-host",
    "x-forwarded-proto",
    "x-real-ip",
    "via",
    "content-length",
    "transfer-encoding",
    "connection",
    "keep-alive",
    "te",
    "trailer",
    "upgrade",
    "proxy-connection",
    "expect",
})


def parse_header_envs(entries, *, has_body: bool = False) -> tuple[tuple[str, str], ...]:
    """Parse repeatable NAME=VARIABLE entries, rejecting invalid, duplicate, or reserved headers."""
    seen: set[str] = set()
    parsed: list[tuple[str, str]] = []
    for entry in entries:
        name, sep, var = entry.partition("=")
        if not sep or not re.fullmatch(_TOKEN, name):
            raise ValueError("--header-env requires NAME=VARIABLE with a valid HTTP header name")
        lower = name.lower()
        if lower in _RESERVED_HEADERS:
            raise ValueError(f"header {name} is reserved")
        if has_body and lower == "content-type":
            raise ValueError("Content-Type cannot be overridden for JSON POST requests")
        if lower in seen:
            raise ValueError(f"duplicate header: {name}")
        seen.add(lower)
        value = env_value(var)
        if not value.isascii() or not value.isprintable() or len(value) > 8192:
            raise ValueError(f"header {name} value must be a single printable ASCII line of at most 8192 bytes")
        parsed.append((name, value))
    return tuple(parsed)


def header_checks(content_type, required_header):
    if content_type is not None and (not isinstance(content_type, str)
                                     or not re.fullmatch(f"{_TOKEN}/{_TOKEN}", content_type)):
        raise ValueError("expect-content-type needs a media type such as application/json")
    if required_header is not None and (not isinstance(required_header, str)
                                        or not re.fullmatch(_TOKEN, required_header)):
        raise ValueError("require-header needs one HTTP header name")
    return content_type.lower() if content_type else None, required_header


def validate_field_type(kind, key, expected, minimum, maximum):
    if kind not in FIELD_TYPES:
        raise ValueError("expect-type must be one of: " + ", ".join(FIELD_TYPES))
    if not key:
        raise ValueError("expect-type requires require-key")
    if expected and not matches_field_type(expected[0], kind):
        raise ValueError("expect-json is incompatible with expect-type")
    if kind != "array" and (minimum is not None or maximum is not None):
        raise ValueError("array bounds require expect-type array when a type is specified")


def json_pointer(value: str) -> tuple[str, ...]:
    """Split an RFC 6901 pointer into its unescaped tokens. An empty pointer is the whole document."""
    if (value and not value.startswith("/")) or re.search("~(?![01])", value):
        raise ValueError("--json-pointer needs an RFC 6901 pointer such as /items/0/state")
    return tuple(token.replace("~1", "/").replace("~0", "~") for token in value.split("/")[1:])


def parse_status_codes(value: str) -> tuple[int, ...]:
    """Parse a comma-separated list of HTTP status codes (100-599)."""
    parts = [part.strip() for part in value.split(",")]
    if not parts or len(parts) > 10 or any(not part.isdigit() for part in parts):
        raise ValueError("expect-status must be 1 to 10 HTTP status codes separated by commas")
    codes = tuple(int(part) for part in parts)
    if any(not 100 <= code <= 599 for code in codes):
        raise ValueError("expect-status codes must be between 100 and 599")
    return codes


def path(value):
    if (not value.startswith("/") or value.startswith("//") or
            not value.isascii() or not value.isprintable() or
            any(ch in value for ch in " #") or chr(92) in value or
            re.search(r"%(?![0-9a-fA-F]{2})", value)):
        raise argparse.ArgumentTypeError("use a path such as /products?limit=5 with valid URL encoding")
    return value


def env_value(name):
    if not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", name):
        raise ValueError("provide an environment variable name")
    value = os.environ.get(name)
    if not value or not value.strip():
        raise ValueError("required environment variable is missing or empty")
    return value


def item_bound(value, field):
    """Validate a --min-items / --max-items bound: a whole number >= 0."""
    if type(value) is not int or value < 0:
        raise ValueError(f"{field} must be a whole number of 0 or more")
    return value


def parse_error_budget(value: str) -> int:
    """Parse percentage points to integer basis points without float rounding."""
    if not re.fullmatch(r"[0-9]{1,3}(?:[.][0-9]{1,2})?", value):
        raise ValueError("use a percentage with at most two decimal places")
    whole, _, fraction = value.partition(".")
    points = int(whole) * 100 + int(fraction.ljust(2, "0"))
    if points >= 10000:
        raise ValueError("error limit must be less than 100%")
    return points


def reject_constant(_):
    raise ValueError("invalid JSON number")


def request_options(args):
    match_header = None
    if args.match_header is not None:
        if len(args.match_header) != 1:
            raise ValueError("use --match-header only once")
        match_header = args.match_header[0]
        if len(match_header) > 128 or not re.fullmatch(_TOKEN, match_header):
            raise ValueError("--match-header needs an HTTP header name of at most 128 characters")
        if args.json_pointer is None or len(args.json_pointer) > 1024:
            raise ValueError("--match-header requires --json-pointer of at most 1024 characters")
    header_envs = getattr(args, "header_env", None) or ()
    if args.port is None and (args.route or args.auth_env is not None or args.https or
                              args.ca_file is not None or args.method != "GET" or
                              args.json_env is not None or header_envs):
        raise ValueError("single-route checks, authorization, custom headers, non-GET methods and HTTPS require --port")
    if args.baseline_port is not None and (args.auth_env is not None or args.method == "POST" or header_envs):
        raise ValueError("authorization, custom headers and POST require a single target")
    if (args.method == "POST") != (args.json_env is not None):
        raise ValueError("use --method POST and --json-env together")
    if args.method == "HEAD" and args.require_key is not None:
        raise ValueError("--require-key cannot be used with --method HEAD")
    if args.method == "HEAD" and args.json_pointer is not None:
        raise ValueError("--json-pointer cannot be used with --method HEAD")
    authorization = body = tls = None
    headers = parse_header_envs(header_envs, has_body=args.method == "POST") if header_envs else ()
    if args.auth_env is not None:
        authorization = env_value(args.auth_env)
        if not authorization.isascii() or not authorization.isprintable() or len(authorization) > 8192:
            raise ValueError("Authorization must be a single printable ASCII line of at most 8192 bytes")
    if args.json_env is not None:
        value = env_value(args.json_env)
        try:
            body = value.encode("utf-8")
            if len(body) > 65536:
                raise ValueError
            json.loads(value, parse_constant=reject_constant)
        except (RecursionError, ValueError):
            raise ValueError("POST requires valid JSON of at most 64 KiB") from None
    if args.ca_file is not None and (not args.https or not args.ca_file):
        raise ValueError("--ca-file requires --https and a certificate file")
    if args.https:
        try:
            tls = ssl.create_default_context(cafile=args.ca_file)
        except (OSError, ValueError):
            raise ValueError("could not load TLS trust settings") from None
    return Request(
        keep_alive=bool(getattr(args, "keep_alive", False)),
        tls=tls,
        authorization=authorization,
        headers=headers,
        body=body,
        method=args.method,
        match_header=match_header,
    )
