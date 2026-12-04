from fastapi import APIRouter, Request

from compat.http import run
from dependencies import rate_limits as limits
from dependencies.auth import require_auth
from services import messages_service as messages

router = APIRouter(prefix="/messages")


@router.post("/")
async def send_message(request: Request):
    return await run(request, require_auth, limits.send_message, messages.send_message)


@router.get("/conversations")
async def conversations(request: Request):
    return await run(request, require_auth, messages.get_conversations)


@router.get("/thread/{listingId}/{otherUserId}")
async def thread(request: Request):
    return await run(request, require_auth, messages.get_thread)


@router.get("/unread-count")
async def unread_count(request: Request):
    return await run(request, require_auth, messages.get_unread_count)
