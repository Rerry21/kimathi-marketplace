from fastapi import APIRouter, Request

from compat.http import run
from dependencies.admin import require_admin
from dependencies.auth import require_auth
from services import admin_service as admin

router = APIRouter(prefix="/admin")


@router.get("/stats")
async def stats(request: Request):
    return await run(request, require_auth, require_admin, admin.get_stats)


@router.get("/users")
async def users(request: Request):
    return await run(request, require_auth, require_admin, admin.get_users)
