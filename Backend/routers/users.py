from fastapi import APIRouter, Request

from compat.http import run
from dependencies import rate_limits as limits
from dependencies.admin import require_admin
from dependencies.auth import require_auth
from services import users_service as users

router = APIRouter(prefix="/users")


@router.put("/me")
async def update_profile(request: Request):
    return await run(request, require_auth, limits.account_write, users.update_profile)


@router.get("/{id}")
async def get_user(request: Request):
    return await run(request, users.get_user_by_id)


@router.patch("/{id}/ban")
async def ban(request: Request):
    return await run(request, require_auth, require_admin, users.ban_user)


@router.patch("/{id}/unban")
async def unban(request: Request):
    return await run(request, require_auth, require_admin, users.unban_user)
