from fastapi import APIRouter, Request

from compat.http import run
from dependencies import rate_limits as limits
from dependencies.admin import require_admin
from dependencies.auth import require_auth
from services import reports_service as reports

router = APIRouter(prefix="/reports")


@router.post("/")
async def create_report(request: Request):
    return await run(request, require_auth, limits.report, reports.create_report)


@router.get("/mine")
async def my_reports(request: Request):
    return await run(request, require_auth, reports.get_my_reports)


@router.get("/admin")
async def all_reports(request: Request):
    return await run(request, require_auth, require_admin, reports.get_all_reports)


@router.patch("/{id}/status")
async def update_status(request: Request):
    return await run(request, require_auth, require_admin, reports.update_report_status)
