from compat.http import Ctx, error_message, fail
from compat.js import js_includes, js_slice, js_trim
from config import db


async def get_stats(ctx: Ctx):
    try:
        rows = await db.query(
            """SELECT
         (SELECT COUNT(*) FROM reports WHERE status = 'pending') AS pending_reports,
         (SELECT COUNT(*) FROM appeals WHERE status = 'pending') AS pending_appeals,
         (SELECT COUNT(*) FROM users WHERE is_banned = true) AS banned_users,
         (SELECT COUNT(*) FROM users WHERE is_admin = false) AS total_users,
         (SELECT COUNT(*) FROM listings l
            LEFT JOIN users u ON u.id = l.seller_id
            WHERE l.status = 'available' AND COALESCE(u.is_banned, false) = false) AS active_listings"""
        )
        return 200, {key: int(value) for key, value in rows[0].items()}
    except Exception as error:
        return fail(500, error_message(error))


async def get_users(ctx: Ctx):
    try:
        raw_search = ctx.query.get("search")
        search = js_slice(js_trim(raw_search), 0, 100) if isinstance(raw_search, str) else ""
        raw_status = ctx.query.get("status")
        status = raw_status if js_includes(["all", "banned", "active"], raw_status) else "all"

        rows = await db.query(
            """SELECT
         u.id, u.name, u.email, u.location, u.is_admin, u.is_banned,
         u.ban_reason, u.ban_permanent, u.banned_at, u.created_at,
         (SELECT COUNT(*) FROM listings l WHERE l.seller_id = u.id) AS listings_count,
         (SELECT COUNT(*) FROM reports r WHERE r.reported_user_id = u.id) AS reports_count
       FROM users u
       WHERE ($1::text = '' OR u.name ILIKE $2 OR u.email ILIKE $2)
         AND (
           $3::text = 'all'
           OR ($3::text = 'banned' AND u.is_banned = true)
           OR ($3::text = 'active' AND u.is_banned = false)
         )
       ORDER BY u.created_at DESC
       LIMIT 200""",
            [search, f"%{search}%", status],
        )
        for row in rows:
            row["listings_count"] = int(row["listings_count"])
            row["reports_count"] = int(row["reports_count"])
        return 200, rows
    except Exception as error:
        return fail(500, error_message(error))
