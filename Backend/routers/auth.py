from fastapi import APIRouter, Request

from compat.http import run
from dependencies import rate_limits as limits
from services import auth_service as auth

router = APIRouter(prefix="/auth")


@router.post("/signup")
async def signup(request: Request):
    return await run(request, limits.signup, auth.signup)


@router.post("/login")
async def login(request: Request):
    return await run(request, limits.login_ip, limits.login_account, auth.login)


@router.post("/forgot-password")
async def forgot_password(request: Request):
    return await run(request, limits.forgot_password, auth.forgot_password)


@router.post("/reset-password")
async def reset_password(request: Request):
    return await run(request, limits.reset_password, auth.reset_password)
