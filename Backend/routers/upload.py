from fastapi import APIRouter, Request

from compat.http import run
from dependencies import rate_limits as limits
from dependencies.auth import require_auth
from services import upload_service as upload

router = APIRouter(prefix="/upload")


@router.post("/")
async def upload_one(request: Request):
    return await run(request, require_auth, limits.upload, upload.multer("image", 1), upload.upload_image)


@router.post("/multiple")
async def upload_many(request: Request):
    return await run(request, require_auth, limits.upload, upload.multer("images", 6), upload.upload_images)
