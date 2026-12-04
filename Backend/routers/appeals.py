from fastapi import APIRouter, Request

from compat.http import run
from dependencies.admin import require_admin
from dependencies.auth import require_auth, require_auth_allow_banned
from services import appeals_service as appeals

router = APIRouter(prefix="/appeals")


@router.get("/status")
async def status(request: Request):
    return await run(request, require_auth_allow_banned, appeals.get_my_appeal_status)


@router.post("/")
async def submit(request: Request):
    return await run(request, require_auth_allow_banned, appeals.submit_appeal)


@router.get("/admin")
async def all_appeals(request: Request):
    return await run(request, require_auth, require_admin, appeals.get_all_appeals)


@router.patch("/{id}/decision")
async def decide(request: Request):
    return await run(request, require_auth, require_admin, appeals.decide_appeal)
