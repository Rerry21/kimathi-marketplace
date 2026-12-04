from datetime import datetime, timezone

import asyncpg

from compat.http import Ctx, error_message, fail
from compat.js import is_uuid, js_includes, js_len, js_trim, prop, truthy
from config import db

MAX_APPEALS = 2
MIN_LENGTH = 20
MAX_LENGTH = 1000
MAX_REPLY_LENGTH = 500
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def _js_and(*values):
    for value in values:
        if not truthy(value):
            return value
    return values[-1]


async def get_ban_state(user_id):
    accounts = await db.query(
        "SELECT is_banned, ban_reason, ban_permanent, banned_at FROM users WHERE id = $1", [user_id]
    )
    if not accounts:
        return None

    account = accounts[0]
    since = account["banned_at"] or EPOCH

    count = await db.query(
        "SELECT COUNT(*) FROM appeals WHERE user_id = $1 AND created_at >= $2", [user_id, since]
    )
    latest_rows = await db.query(
        """SELECT id, message, status, admin_reply, created_at, decided_at
     FROM appeals
     WHERE user_id = $1 AND created_at >= $2
     ORDER BY created_at DESC
     LIMIT 1""",
        [user_id, since],
    )

    used = int(count[0]["count"])
    latest = latest_rows[0] if latest_rows else None
    pending = latest is not None and latest["status"] == "pending"

    return {
        "is_banned": account["is_banned"],
        "ban_reason": account["ban_reason"],
        "ban_permanent": account["ban_permanent"],
        "appeals_used": used,
        "appeals_remaining": max(MAX_APPEALS - used, 0),
        "can_appeal": _js_and(
            account["is_banned"], not truthy(account["ban_permanent"]), not pending, used < MAX_APPEALS
        ),
        "latest_appeal": latest,
    }


async def get_my_appeal_status(ctx: Ctx):
    try:
        state = await get_ban_state(ctx.user["id"])
        if not state:
            return fail(404, "Account not found")
        return 200, state
    except Exception as error:
        return fail(500, error_message(error))


async def submit_appeal(ctx: Ctx):
    try:
        raw_message = prop(ctx.body, "message")
        message = js_trim(raw_message) if isinstance(raw_message, str) else ""

        if js_len(message) < MIN_LENGTH or js_len(message) > MAX_LENGTH:
            return fail(400, f"Your appeal must be between {MIN_LENGTH} and {MAX_LENGTH} characters")

        state = await get_ban_state(ctx.user["id"])
        if not state:
            return fail(404, "Account not found")
        if not truthy(state["is_banned"]):
            return fail(400, "Your account is not suspended")
        if truthy(state["ban_permanent"]):
            return fail(403, "This suspension is permanent and can't be appealed")
        if state["latest_appeal"] and state["latest_appeal"]["status"] == "pending":
            return fail(409, "You already have an appeal waiting for review")
        if state["appeals_used"] >= MAX_APPEALS:
            return fail(403, "You have used all of your appeals")

        try:
            await db.query("INSERT INTO appeals (user_id, message) VALUES ($1, $2)", [ctx.user["id"], message])
        except asyncpg.PostgresError as insert_error:
            if insert_error.sqlstate == "23505":
                return fail(409, "You already have an appeal waiting for review")
            raise

        return 201, await get_ban_state(ctx.user["id"])
    except Exception as error:
        return fail(500, error_message(error))


async def get_all_appeals(ctx: Ctx):
    try:
        rows = await db.query(
            """SELECT
         a.id, a.message, a.status, a.admin_reply, a.created_at, a.decided_at, a.user_id,
         u.name AS user_name, u.email AS user_email,
         u.ban_reason, u.ban_permanent, u.is_banned,
         (SELECT COUNT(*) FROM appeals a2
            WHERE a2.user_id = a.user_id
              AND a2.created_at >= COALESCE(u.banned_at, '1970-01-01'::timestamptz)) AS appeals_used
       FROM appeals a
       JOIN users u ON u.id = a.user_id
       ORDER BY (a.status = 'pending') DESC, a.created_at DESC"""
        )
        for row in rows:
            row["appeals_used"] = int(row["appeals_used"])
        return 200, rows
    except Exception as error:
        return fail(500, error_message(error))


async def decide_appeal(ctx: Ctx):
    appeal_id = ctx.params["id"]
    decision = prop(ctx.body, "decision")
    raw_reply = prop(ctx.body, "reply")
    reply = js_trim(raw_reply) if isinstance(raw_reply, str) else ""

    if not is_uuid(appeal_id):
        return fail(404, "Appeal not found")
    if not js_includes(["approved", "denied"], decision):
        return fail(400, "Invalid decision")
    if decision == "denied" and not reply:
        return fail(400, "A reply is required when denying an appeal")
    if js_len(reply) > MAX_REPLY_LENGTH:
        return fail(400, f"The reply must be {MAX_REPLY_LENGTH} characters or fewer")

    async with db.acquire() as client:
        try:
            await client.execute("BEGIN")
            found = await client.query("SELECT * FROM appeals WHERE id = $1 FOR UPDATE", [appeal_id])
            if not found:
                await client.execute("ROLLBACK")
                return fail(404, "Appeal not found")

            appeal = found[0]
            if appeal["status"] != "pending":
                await client.execute("ROLLBACK")
                return fail(409, "This appeal has already been decided")

            updated = await client.query(
                """UPDATE appeals
       SET status = $1, admin_reply = $2, decided_at = now()
       WHERE id = $3
       RETURNING *""",
                [decision, reply or None, appeal_id],
            )

            if decision == "approved":
                await client.query(
                    """UPDATE users
         SET is_banned = false, ban_reason = NULL, ban_permanent = false
         WHERE id = $1""",
                    [appeal["user_id"]],
                )
            else:
                owner = await client.query(
                    "SELECT banned_at, is_banned FROM users WHERE id = $1", [appeal["user_id"]]
                )
                if owner and owner[0]["is_banned"]:
                    since = owner[0]["banned_at"] or EPOCH
                    count = await client.query(
                        "SELECT COUNT(*) FROM appeals WHERE user_id = $1 AND created_at >= $2",
                        [appeal["user_id"], since],
                    )
                    if int(count[0]["count"]) >= MAX_APPEALS:
                        await client.query(
                            "UPDATE users SET ban_permanent = true WHERE id = $1", [appeal["user_id"]]
                        )

            await client.execute("COMMIT")
            return 200, updated[0]
        except Exception as error:
            try:
                await client.execute("ROLLBACK")
            except Exception:
                pass
            return fail(500, error_message(error))
