import base64
import hashlib
import json
import sys
from datetime import datetime, timezone

from starlette.requests import Request
from starlette.responses import Response

from compat.js import UNDEFINED, fix_surrogates, js_number_to_string
from config.settings import expose_errors

GENERIC_ERROR = "Something went wrong on our side. Please try again."


def log_error(*parts) -> None:
    print(*parts, file=sys.stderr, flush=True)


def _date_json(value: datetime) -> str:
    value = value.astimezone(timezone.utc)
    return value.strftime("%Y-%m-%dT%H:%M:%S") + f".{value.microsecond // 1000:03d}Z"


def _encode(value, out: list, in_array: bool) -> bool:
    if value is UNDEFINED:
        if in_array:
            out.append("null")
            return True
        return False
    if value is None:
        out.append("null")
    elif value is True:
        out.append("true")
    elif value is False:
        out.append("false")
    elif isinstance(value, int):
        out.append(str(value))
    elif isinstance(value, float):
        text = js_number_to_string(value)
        out.append(text if text not in ("NaN", "Infinity", "-Infinity") else "null")
    elif isinstance(value, str):
        out.append(json.dumps(fix_surrogates(value), ensure_ascii=False))
    elif isinstance(value, datetime):
        out.append('"' + _date_json(value) + '"')
    elif isinstance(value, (list, tuple)):
        out.append("[")
        for index, item in enumerate(value):
            if index:
                out.append(",")
            _encode(item, out, True)
        out.append("]")
    elif isinstance(value, dict):
        out.append("{")
        first = True
        for key, item in value.items():
            part: list = []
            if not _encode(item, part, False):
                continue
            if not first:
                out.append(",")
            first = False
            out.append(json.dumps(str(key), ensure_ascii=False) + ":")
            out.extend(part)
        out.append("}")
    else:
        out.append(json.dumps(str(value), ensure_ascii=False))
    return True


def js_json(value) -> str:
    out: list = []
    _encode(value, out, False)
    return "".join(out)


def _etag(body: bytes) -> str:
    if not body:
        return 'W/"0-2jmj7l5rSw0yVb/vl5wbqf4mqQo"'
    digest = base64.b64encode(hashlib.sha1(body).digest()).decode()[:27]
    return f'W/"{len(body):x}-{digest}"'


def _fresh(request_headers: dict, etag: str) -> bool:
    none_match = request_headers.get("if-none-match")
    if not none_match:
        return False
    cache_control = request_headers.get("cache-control", "")
    if "no-cache" in cache_control.replace(" ", "").split(","):
        return False
    if none_match.strip() == "*":
        return True
    plain = etag[2:] if etag.startswith("W/") else etag
    for tag in none_match.split(","):
        tag = tag.strip()
        if tag.startswith("W/"):
            tag = tag[2:]
        if tag == plain:
            return True
    return False


def build_response(scope, status: int, body, *, text: bool = False, extra_headers=None) -> Response:
    method = scope.get("js_method", scope["method"])
    url = scope.get("js_url", scope.get("path", ""))
    if status >= 500 and not text and not expose_errors():
        detail = body.get("error") if isinstance(body, dict) else None
        if detail is UNDEFINED or detail is None or detail == "" or detail is False:
            detail = "unknown error"
        log_error(f"[{method} {url}] {status}: {detail}")
        body = {"success": False, "error": GENERIC_ERROR}

    if text:
        payload = body.encode("utf-8")
        content_type = "text/html; charset=utf-8"
    else:
        payload = js_json(body).encode("utf-8", "surrogatepass")
        content_type = "application/json; charset=utf-8"

    headers = {"content-type": content_type}
    etag = _etag(payload)
    headers["etag"] = etag
    for name, value in extra_headers or []:
        headers[name.lower()] = value

    request_headers = scope.get("js_headers", {})
    if method in ("GET", "HEAD") and (200 <= status < 300 or status == 304):
        if _fresh(request_headers, etag):
            headers.pop("content-type", None)
            return Response(status_code=304, headers=headers)
    return Response(content=payload, status_code=status, headers=headers)


class Reply(Exception):
    def __init__(self, status: int, body):
        super().__init__(status)
        self.status = status
        self.body = body


def fail(status: int, message) -> tuple:
    return status, {"success": False, "error": message}


def error_message(error: Exception) -> str:
    message = getattr(error, "message", None)
    if isinstance(message, str) and message:
        return message
    return str(error) if str(error) else error.__class__.__name__


class Ctx:
    def __init__(self, request: Request):
        scope = request.scope
        self.request = request
        self.scope = scope
        self.method = scope["js_method"]
        self.url = scope["js_url"]
        self.headers: dict = scope["js_headers"]
        self.body = scope["js_body"]
        self.params: dict = scope["js_params"]
        self.query: dict = scope["js_query"]
        self.ip: str = scope["js_ip"]
        self.user = None
        self.files = None
        self.response_headers: list = []
        self.on_finish: list = []


async def run(request: Request, *steps) -> Response:
    ctx = Ctx(request)
    try:
        result = None
        for step in steps:
            result = await step(ctx)
            if result is not None:
                break
        if isinstance(result, Response):
            response = result
        else:
            status, body = result
            response = build_response(
                request.scope, status, body, text=isinstance(body, str),
                extra_headers=ctx.response_headers,
            )
    except Reply as reply:
        response = build_response(request.scope, reply.status, reply.body, extra_headers=ctx.response_headers)
    except Exception as error:
        response = error_handler_response(request.scope, error, ctx.response_headers)
    for callback in ctx.on_finish:
        callback(response.status_code)
    return response


class UploadError(Exception):
    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code
        self.message = message or code


def error_handler_response(scope, error: Exception, extra_headers=None) -> Response:
    if isinstance(error, UploadError):
        if error.code == "INVALID_FILE_TYPE":
            message = error.message
        elif error.code == "LIMIT_FILE_SIZE":
            message = "Each photo must be 5 MB or smaller"
        elif error.code in ("LIMIT_UNEXPECTED_FILE", "LIMIT_FILE_COUNT"):
            message = "You can upload up to 6 photos at a time"
        else:
            message = "The upload could not be processed"
        return build_response(scope, 400, {"success": False, "error": message}, extra_headers=extra_headers)

    log_error(f"[{scope.get('js_method')} {scope.get('js_url')}] {error_message(error)}")
    return build_response(scope, 500, {"success": False, "error": GENERIC_ERROR}, extra_headers=extra_headers)
