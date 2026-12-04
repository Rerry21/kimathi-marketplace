import ipaddress
import json
import re
from urllib.parse import parse_qsl, unquote

from compat.http import GENERIC_ERROR, build_response, log_error
from compat.js import UNDEFINED
from config.cors import ALLOW_METHODS, MAX_AGE, origin_allowed
from config.settings import proxy_hops

JSON_LIMIT = 100 * 1024

HELMET_HEADERS = [
    (
        "content-security-policy",
        "default-src 'self';base-uri 'self';font-src 'self' https: data:;form-action 'self';"
        "frame-ancestors 'self';img-src 'self' data:;object-src 'none';script-src 'self';"
        "script-src-attr 'none';style-src 'self' https: 'unsafe-inline';upgrade-insecure-requests",
    ),
    ("cross-origin-opener-policy", "same-origin"),
    ("cross-origin-resource-policy", "same-origin"),
    ("origin-agent-cluster", "?1"),
    ("referrer-policy", "no-referrer"),
    ("strict-transport-security", "max-age=31536000; includeSubDomains"),
    ("x-content-type-options", "nosniff"),
    ("x-dns-prefetch-control", "off"),
    ("x-download-options", "noopen"),
    ("x-frame-options", "SAMEORIGIN"),
    ("x-permitted-cross-domain-policies", "none"),
    ("x-xss-protection", "0"),
]

_WS = " \t\n\r"


class _ParseError(Exception):
    pass


def _reject_constant(name):
    raise _ParseError(f"Unexpected token {name}")


def parse_json_body(raw: bytes):
    text = raw.decode("utf-8", "replace")
    if text.startswith("\ufeff"):
        text = text[1:]
    if text == "":
        return {}
    first = text.lstrip(_WS)[:1]
    if first not in ("{", "["):
        raise _ParseError("strict")
    try:
        return json.loads(text, parse_int=float, parse_constant=_reject_constant)
    except (ValueError, RecursionError) as error:
        raise _ParseError(str(error)) from error


def parse_query(query_string: bytes) -> dict:
    result: dict = {}
    for key, value in parse_qsl(query_string.decode("latin-1"), keep_blank_values=True, encoding="utf-8"):
        if key in result:
            if isinstance(result[key], list):
                result[key].append(value)
            else:
                result[key] = [result[key], value]
        else:
            result[key] = value
    return result


def client_ip(scope, headers: dict) -> str:
    socket_ip = (scope.get("client") or ("",))[0] or ""
    hops = proxy_hops()
    if hops <= 0:
        return socket_ip
    addresses = [socket_ip]
    forwarded = headers.get("x-forwarded-for")
    if forwarded:
        addresses += [part.strip() for part in reversed(forwarded.split(","))]
    return addresses[min(hops, len(addresses) - 1)]


def ip_key(ip: str) -> str:
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped is not None:
            return str(address.ipv4_mapped)
        network = ipaddress.ip_network(f"{address}/56", strict=False)
        return f"{network.network_address.compressed}/56"
    return ip


class _RouteEntry:
    def __init__(self, template: str, methods: set[str]):
        self.template = template
        self.methods = methods
        self.names: list[str] = []
        pattern = ""
        for piece in re.split(r"(\{[^}]+\})", template.rstrip("/")):
            if piece.startswith("{") and piece.endswith("}"):
                self.names.append(piece[1:-1])
                pattern += "([^/]+)"
            else:
                pattern += re.escape(piece)
        self.regex = re.compile(f"^{pattern}/?$", re.IGNORECASE)


def _decode_param(value: str) -> str:
    if "%" not in value:
        return value
    if re.search(r"%(?![0-9a-fA-F]{2})", value):
        raise ValueError("URI malformed")
    return unquote(value, encoding="utf-8", errors="strict")


class ExpressCompat:
    def __init__(self, app, routes):
        self.app = app
        self._table = [_RouteEntry(path, set(methods)) for path, methods in routes]

    def _routes(self, scope) -> list[_RouteEntry]:
        return self._table

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = scope["method"].upper()
        headers: dict = {}
        for name, value in scope["headers"]:
            key = name.decode("latin-1").lower()
            text = value.decode("latin-1")
            headers[key] = f"{headers[key]}, {text}" if key in headers and key != "cookie" else text

        raw_path = (scope.get("raw_path") or scope["path"].encode()).decode("latin-1")
        query_string = scope.get("query_string", b"")
        url = raw_path + ("?" + query_string.decode("latin-1") if query_string else "")

        state = dict(scope)
        state["js_method"] = method
        state["js_url"] = url
        state["js_headers"] = headers

        origin = headers.get("origin")
        cors_ok = origin_allowed(origin)
        added: list[tuple[str, str]] = list(HELMET_HEADERS)
        if cors_ok:
            if origin:
                added.append(("access-control-allow-origin", origin))

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                existing = {name.lower() for name, _ in message.get("headers", [])}
                extra = [(n.encode(), v.encode("latin-1")) for n, v in added if n.encode() not in existing]
                vary = ["Origin"] if cors_ok else []
                if cors_ok and method == "OPTIONS":
                    vary.append("Access-Control-Request-Headers")
                if vary:
                    extra.append((b"vary", ", ".join(vary).encode()))
                message = dict(message)
                message["headers"] = [
                    (n, v) for n, v in message.get("headers", []) if n.lower() != b"server"
                ] + extra
            elif message["type"] == "http.response.body" and method == "HEAD":
                message = dict(message)
                message["body"] = b""
            await send(message)

        async def answer(response):
            await response(state, receive, send_with_headers)

        if method == "OPTIONS" and cors_ok:
            added.append(("access-control-allow-methods", ALLOW_METHODS))
            requested = headers.get("access-control-request-headers")
            if requested:
                added.append(("access-control-allow-headers", requested))
            added.append(("access-control-max-age", MAX_AGE))
            await send_with_headers({
                "type": "http.response.start", "status": 204,
                "headers": [(b"content-length", b"0")],
            })
            await send_with_headers({"type": "http.response.body", "body": b""})
            return

        body = UNDEFINED
        body_bytes = None
        content_type = headers.get("content-type", "")
        media_type = content_type.split(";")[0].strip().lower()
        has_body = "transfer-encoding" in headers or headers.get("content-length", "").strip().isdigit()
        if has_body and media_type == "application/json":
            charset = ""
            for param in content_type.split(";")[1:]:
                name, _, value = param.strip().partition("=")
                if name.strip().lower() == "charset":
                    charset = value.strip().strip('"').lower()
            if charset and not charset.startswith("utf-"):
                log_error(f"[{method} {url}] unsupported charset \"{charset.upper()}\"")
                await answer(build_response(state, 500, {"success": False, "error": GENERIC_ERROR}))
                return
            length = headers.get("content-length", "").strip()
            if length.isdigit() and int(length) > JSON_LIMIT:
                await answer(build_response(state, 413, {"success": False, "error": "The request is too large"}))
                return
            chunks = []
            size = 0
            too_large = False
            more = True
            while more:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                chunk = message.get("body", b"")
                size += len(chunk)
                if size > JSON_LIMIT:
                    too_large = True
                else:
                    chunks.append(chunk)
                more = message.get("more_body", False)
            if too_large:
                await answer(build_response(state, 413, {"success": False, "error": "The request is too large"}))
                return
            body_bytes = b"".join(chunks)
            try:
                body = parse_json_body(body_bytes)
            except _ParseError:
                await answer(build_response(state, 400, {"success": False, "error": "Invalid JSON in the request body"}))
                return

        match_method = "GET" if method == "HEAD" else method
        chosen = None
        allowed_methods: set[str] = set()
        for entry in self._routes(scope):
            found = entry.regex.match(raw_path)
            if not found:
                continue
            allowed_methods |= entry.methods
            if chosen is None and match_method in entry.methods:
                chosen = (entry, found)

        if chosen is None:
            if method == "OPTIONS" and allowed_methods:
                names = set(allowed_methods)
                if "GET" in names:
                    names.add("HEAD")
                allow = ", ".join(sorted(names))
                await send_with_headers({
                    "type": "http.response.start", "status": 200,
                    "headers": [
                        (b"allow", allow.encode()),
                        (b"content-length", str(len(allow)).encode()),
                        (b"content-type", b"text/plain; charset=utf-8"),
                    ],
                })
                await send_with_headers({"type": "http.response.body", "body": allow.encode()})
                return
            await answer(build_response(state, 404, {"success": False, "error": "Not found"}))
            return

        entry, found = chosen
        try:
            params = {name: _decode_param(value) for name, value in zip(entry.names, found.groups())}
        except (ValueError, UnicodeDecodeError):
            log_error(f"[{method} {url}] Failed to decode param")
            await answer(build_response(state, 500, {"success": False, "error": GENERIC_ERROR}))
            return

        state["js_body"] = body
        state["js_params"] = params
        state["js_query"] = parse_query(query_string)
        state["js_ip"] = client_ip(scope, headers)
        state["method"] = match_method
        state["path"] = entry.template
        state["raw_path"] = entry.template.encode()
        state["root_path"] = ""

        if body_bytes is not None:
            replayed = False

            async def replay():
                nonlocal replayed
                if not replayed:
                    replayed = True
                    return {"type": "http.request", "body": body_bytes, "more_body": False}
                return await receive()

            await self.app(state, replay, send_with_headers)
        else:
            await self.app(state, receive, send_with_headers)
