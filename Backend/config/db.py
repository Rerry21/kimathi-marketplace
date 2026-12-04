import json
import re
import ssl
from datetime import date, datetime, timezone
from urllib.parse import unquote, urlunsplit

import asyncpg

from compat.js import UNDEFINED, fix_surrogates, js_number_to_string
from config.settings import env

_pool: asyncpg.Pool | None = None

_OFFSET = re.compile(r"([+-]\d{2})(?::?(\d{2}))?(?::?(\d{2}))?$")


def _parse_timestamptz(text: str):
    if text in ("infinity", "-infinity"):
        return text
    match = _OFFSET.search(text)
    base, sign_hours = text[: match.start()], match.group(1)
    minutes = match.group(2) or "00"
    value = datetime.fromisoformat(f"{base}{sign_hours}:{minutes}")
    if match.group(3):
        from datetime import timedelta

        seconds = int(match.group(3))
        value -= timedelta(seconds=seconds if sign_hours[0] == "+" else -seconds)
    return value.replace(microsecond=value.microsecond // 1000 * 1000)


def _parse_timestamp(text: str):
    if text in ("infinity", "-infinity"):
        return text
    value = datetime.fromisoformat(text).astimezone()
    return value.replace(microsecond=value.microsecond // 1000 * 1000)


def _parse_date(text: str):
    if text in ("infinity", "-infinity"):
        return text
    day = date.fromisoformat(text)
    return datetime(day.year, day.month, day.day).astimezone()


def _same(text: str) -> str:
    return text


_DECODERS = {
    "int2": int,
    "int4": int,
    "int8": _same,
    "numeric": _same,
    "float4": float,
    "float8": float,
    "bool": lambda text: text == "t",
    "uuid": _same,
    "timestamptz": _parse_timestamptz,
    "timestamp": _parse_timestamp,
    "date": _parse_date,
    "json": json.loads,
    "jsonb": json.loads,
}


async def _init_connection(connection: asyncpg.Connection):
    for type_name, decoder in _DECODERS.items():
        await connection.set_type_codec(
            type_name, schema="pg_catalog", encoder=_same, decoder=decoder, format="text"
        )


def _date_to_string(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.astimezone()
    stamp = value.strftime("%Y-%m-%dT%H:%M:%S")
    offset = value.strftime("%z")
    return f"{stamp}.{value.microsecond // 1000:03d}{offset[:3]}:{offset[3:]}"


def _array_string(items: list) -> str:
    parts = []
    for item in items:
        if item is None or item is UNDEFINED:
            parts.append("NULL")
        elif isinstance(item, list):
            parts.append(_array_string(item))
        else:
            text = prepare_value(item)
            parts.append('"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"')
    return "{" + ",".join(parts) + "}"


def prepare_value(value):
    from compat.http import js_json

    if value is None or value is UNDEFINED:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return js_number_to_string(value)
    if isinstance(value, str):
        return fix_surrogates(value)
    if isinstance(value, datetime):
        return _date_to_string(value)
    if isinstance(value, list):
        return _array_string(value)
    if isinstance(value, dict):
        return fix_surrogates(js_json(value))
    return str(value)


def _connection_parts() -> dict:
    parts = urlsplit(env("DATABASE_URL") or "")
    return {
        "host": parts.hostname,
        "port": parts.port or 5432,
        "user": unquote(parts.username or ""),
        "password": unquote(parts.password or ""),
        "database": unquote(parts.path.lstrip("/")) or None,
    }


def _ssl_context() -> ssl.SSLContext:
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context


async def open_pool():
    global _pool
    _pool = await asyncpg.create_pool(
        **_connection_parts(),
        ssl=_ssl_context(),
        min_size=0,
        max_size=10,
        statement_cache_size=0,
        init=_init_connection,
    )


async def close_pool():
    if _pool is not None:
        await _pool.close()


def _rows(records) -> list[dict]:
    return [dict(record.items()) for record in records]


class Runner:
    def __init__(self, target):
        self.target = target

    async def query(self, sql: str, params: list | None = None) -> list[dict]:
        values = [prepare_value(value) for value in (params or [])]
        return _rows(await self.target.fetch(sql, *values))

    async def execute(self, sql: str) -> None:
        await self.target.execute(sql)


async def query(sql: str, params: list | None = None) -> list[dict]:
    if _pool is None:
        raise RuntimeError("The database pool is not open")
    return await Runner(_pool).query(sql, params)


def acquire():
    if _pool is None:
        raise RuntimeError("The database pool is not open")
    return _Acquire(_pool)


class _Acquire:
    def __init__(self, pool):
        self.pool = pool
        self.connection = None

    async def __aenter__(self) -> Runner:
        self.connection = await self.pool.acquire()
        return Runner(self.connection)

    async def __aexit__(self, *exc):
        await self.pool.release(self.connection)


def to_utc(value: datetime) -> datetime:
    return value.astimezone(timezone.utc)
