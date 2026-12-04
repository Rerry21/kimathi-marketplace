from fastapi import APIRouter, Request

from compat.http import run
from dependencies import rate_limits as limits
from dependencies.auth import require_auth
from services import listings_service as listings

router = APIRouter(prefix="/listings")


@router.get("/")
async def get_listings(request: Request):
    return await run(request, listings.get_listings)


@router.post("/")
async def create_listing(request: Request):
    return await run(request, require_auth, limits.create_listing, listings.create_listing)


@router.get("/{id}")
async def get_listing(request: Request):
    return await run(request, listings.get_listing_by_id)


@router.put("/{id}")
async def update_listing(request: Request):
    return await run(request, require_auth, limits.account_write, listings.update_listing)


@router.delete("/{id}")
async def delete_listing(request: Request):
    return await run(request, require_auth, limits.account_write, listings.delete_listing)
