import math
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def env(name: str, default: str | None = None) -> str | None:
    return os.environ.get(name, default)


def port() -> int:
    return int(env("PORT") or 5000)


def jwt_secret() -> str | None:
    return env("JWT_SECRET")


def expose_errors() -> bool:
    return env("EXPOSE_ERRORS") == "true"


def log_reset_links() -> bool:
    return env("LOG_RESET_LINKS") == "true"


def frontend_url() -> str:
    return (env("FRONTEND_URL") or "http://localhost:5173").rstrip("/")


def proxy_hops() -> int:
    raw = (env("TRUST_PROXY") or "").strip()
    if raw == "":
        return 0
    try:
        value = float(raw)
    except ValueError:
        return 0
    if math.isfinite(value) and value == int(value) and value > 0:
        return int(value)
    return 0
