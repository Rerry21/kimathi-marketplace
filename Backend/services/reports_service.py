from compat.http import Ctx, error_message, fail
from compat.js import js_includes, js_len, js_trim, prop, truthy
from config import db

MAX_REASON_LENGTH = 600


async def create_report(ctx: Ctx):
    try:
        reported_by = ctx.user["id"]
        listing_id = prop(ctx.body, "listing_id")
        reported_user_id = prop(ctx.body, "reported_user_id")
        raw_reason = prop(ctx.body, "reason")
        reason = js_trim(raw_reason) if isinstance(raw_reason, str) else ""

        if not reason or (not truthy(listing_id) and not truthy(reported_user_id)):
            return fail(400, "A reason and either a listing or a user to report is required")
        if js_len(reason) > MAX_REASON_LENGTH:
            return fail(400, f"The report must be {MAX_REASON_LENGTH} characters or fewer")

        rows = await db.query(
            """INSERT INTO reports (reported_by, listing_id, reported_user_id, reason)
       VALUES ($1, $2, $3, $4)
       RETURNING *""",
            [
                reported_by,
                listing_id if truthy(listing_id) else None,
                reported_user_id if truthy(reported_user_id) else None,
                reason,
            ],
        )
        return 201, rows[0]
    except Exception as error:
        return fail(500, error_message(error))


async def get_my_reports(ctx: Ctx):
    try:
        rows = await db.query(
            "SELECT * FROM reports WHERE reported_by = $1 ORDER BY created_at DESC", [ctx.user["id"]]
        )
        return 200, rows
    except Exception as error:
        return fail(500, error_message(error))


async def get_all_reports(ctx: Ctx):
    try:
        rows = await db.query(
            """SELECT
         r.id, r.reason, r.status, r.created_at,
         r.listing_id, r.reported_user_id,
         reporter.name AS reported_by_name,
         reporter.email AS reported_by_email,
         l.title AS listing_title,
         l.description AS listing_description,
         l.price AS listing_price,
         l.status AS listing_status,
         l.image_url AS listing_image,
         reported_user.name AS reported_user_name,
         reported_user.email AS reported_user_email,
         reported_user.is_banned AS reported_user_banned
       FROM reports r
       JOIN users reporter ON reporter.id = r.reported_by
       LEFT JOIN listings l ON l.id = r.listing_id
       LEFT JOIN users reported_user ON reported_user.id = r.reported_user_id
       ORDER BY r.created_at DESC"""
        )
        return 200, rows
    except Exception as error:
        return fail(500, error_message(error))


async def update_report_status(ctx: Ctx):
    try:
        report_id = ctx.params["id"]
        status = prop(ctx.body, "status")

        if not js_includes(["pending", "resolved", "dismissed"], status):
            return fail(400, "Invalid status")

        rows = await db.query(
            "UPDATE reports SET status = $1 WHERE id = $2 RETURNING *", [status, report_id]
        )
        if not rows:
            return fail(404, "Report not found")
        return 200, rows[0]
    except Exception as error:
        return fail(500, error_message(error))
