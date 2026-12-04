import re

from compat.js import js_trim
from config.settings import env

PRIVATE_NETWORK_ORIGIN = re.compile(
    r"https?://(localhost|127\.0\.0\.1|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}"
    r"|172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})(:\d+)?"
)

ALLOW_METHODS = "GET,HEAD,PUT,PATCH,POST,DELETE"
MAX_AGE = "600"


def read_cors_config():
    allowed = []
    for origin in (env("ALLOWED_ORIGINS") or "").split(","):
        origin = js_trim(origin).rstrip("/")
        if origin:
            allowed.append(origin)
    return allowed, env("ALLOW_LAN_ORIGINS") == "true"


def origin_allowed(origin: str | None) -> bool:
    if not origin:
        return True
    allowed, allow_private = read_cors_config()
    if origin in allowed:
        return True
    return allow_private and PRIVATE_NETWORK_ORIGIN.fullmatch(origin) is not None


def describe_cors() -> str:
    allowed, allow_private = read_cors_config()
    parts = []
    if allowed:
        parts.append(", ".join(allowed))
    if allow_private:
        parts.append("local network origins (development only)")
    if parts:
        return f"CORS allows: {' + '.join(parts)}"
    return "CORS allows: no browser origins. Set ALLOWED_ORIGINS in .env"
