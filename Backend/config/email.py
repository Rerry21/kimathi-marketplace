import asyncio
import sys

import resend

from compat.js import js_string
from config.settings import env

FROM_ADDRESS = "Kimathi Marketplace <onboarding@resend.dev>"

_API_KEY = env("RESEND_API_KEY")
if _API_KEY:
    resend.api_key = _API_KEY

_pending: set[asyncio.Task] = set()

_ESCAPES = {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}


def escape_html(text) -> str:
    return "".join(_ESCAPES.get(char, char) for char in js_string(text))


def _send(to, subject, html):
    try:
        resend.Emails.send({"from": FROM_ADDRESS, "to": to, "subject": subject, "html": html})
    except Exception as error:
        print(f"Email send failed: {getattr(error, 'message', None) or error}", file=sys.stderr, flush=True)


def send_email(to, subject: str, html: str) -> None:
    if not _API_KEY:
        print("Email skipped: RESEND_API_KEY is not set", file=sys.stderr, flush=True)
        return
    task = asyncio.get_running_loop().create_task(asyncio.to_thread(_send, to, subject, html))
    _pending.add(task)
    task.add_done_callback(_pending.discard)
