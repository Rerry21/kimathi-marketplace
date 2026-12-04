import math
import time

from compat.http import Ctx
from compat.js import js_string, js_trim, prop, truthy
from compat.middleware import ip_key

MINUTE = 60 * 1000
HOUR = 60 * MINUTE


def _now_ms() -> float:
    return time.time() * 1000


class Limiter:
    def __init__(self, window_ms, limit, message, key=None, skip_successful=False):
        self.window_ms = window_ms
        self.limit = limit
        self.message = message
        self.key = key
        self.skip_successful = skip_successful
        self.hits: dict[str, list] = {}
        self.next_prune = 0.0

    def _prune(self, now):
        if now >= self.next_prune:
            self.hits = {k: v for k, v in self.hits.items() if v[1] > now}
            self.next_prune = now + self.window_ms

    async def __call__(self, ctx: Ctx):
        key = self.key(ctx) if self.key else ip_key(ctx.ip)
        now = _now_ms()
        self._prune(now)
        record = self.hits.get(key)
        if record is None or record[1] <= now:
            record = [0, now + self.window_ms]
            self.hits[key] = record
        record[0] += 1
        total, reset_at = record

        reset_seconds = max(0, math.ceil((reset_at - now) / 1000))
        ctx.response_headers.append(("RateLimit-Policy", f"{self.limit};w={self.window_ms // 1000}"))
        ctx.response_headers.append(
            ("RateLimit", f"limit={self.limit}, remaining={max(self.limit - total, 0)}, reset={reset_seconds}")
        )

        if self.skip_successful:
            def undo(status, record=record, key=key):
                if status < 400 and self.hits.get(key) is record and record[0] > 0:
                    record[0] -= 1
            ctx.on_finish.append(undo)

        if total > self.limit:
            ctx.response_headers.append(("Retry-After", str(reset_seconds)))
            minutes = max(1, math.ceil((reset_at - _now_ms()) / MINUTE))
            wait = f"{minutes} minute{'' if minutes == 1 else 's'}"
            return 429, {"success": False, "error": f"{self.message} Please try again in {wait}."}
        return None


def _by_user(ctx: Ctx) -> str:
    return js_string(ctx.user["id"])


def _login_account_key(ctx: Ctx) -> str:
    email = prop(ctx.body, "email") if truthy(ctx.body) else None
    email = js_trim(js_string(email if truthy(email) else "")).lower()
    return f"{ip_key(ctx.ip)}|{email}"


login_ip = Limiter(15 * MINUTE, 60, "Too many failed login attempts from this network.", skip_successful=True)
login_account = Limiter(
    15 * MINUTE, 8, "Too many failed login attempts for this account.",
    key=_login_account_key, skip_successful=True,
)
signup = Limiter(HOUR, 20, "Too many accounts were created from this network.")
forgot_password = Limiter(HOUR, 10, "Too many password reset requests.")
reset_password = Limiter(HOUR, 20, "Too many password reset attempts.")
send_message = Limiter(MINUTE, 20, "You're sending messages too quickly.", key=_by_user)
create_listing = Limiter(HOUR, 15, "You've posted a lot of listings in a short time.", key=_by_user)
upload = Limiter(HOUR, 30, "You've uploaded a lot of photos in a short time.", key=_by_user)
report = Limiter(HOUR, 10, "You've submitted a lot of reports in a short time.", key=_by_user)
account_write = Limiter(15 * MINUTE, 60, "You're making changes too quickly.", key=_by_user)
