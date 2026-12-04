from compat.http import Ctx, error_message, fail
from compat.js import UNDEFINED, is_uuid, js_len, js_trim, prop
from config import db
from config.email import escape_html, send_email


async def update_profile(ctx: Ctx):
    try:
        rows = await db.query(
            """UPDATE users
       SET name = COALESCE($1, name),
           location = COALESCE($2, location),
           profile_image_url = COALESCE($3, profile_image_url)
       WHERE id = $4
       RETURNING id, name, email, location, profile_image_url, is_admin, created_at""",
            [prop(ctx.body, "name"), prop(ctx.body, "location"), prop(ctx.body, "profile_image_url"), ctx.user["id"]],
        )
        return 200, rows[0] if rows else UNDEFINED
    except Exception as error:
        return fail(500, error_message(error))


async def get_user_by_id(ctx: Ctx):
    try:
        user_id = ctx.params["id"]
        if not is_uuid(user_id):
            return fail(404, "User not found")
        rows = await db.query(
            "SELECT id, name, location, profile_image_url, is_banned, created_at FROM users WHERE id = $1",
            [user_id],
        )
        if not rows:
            return fail(404, "User not found")
        return 200, rows[0]
    except Exception as error:
        return fail(500, error_message(error))


async def ban_user(ctx: Ctx):
    try:
        user_id = ctx.params["id"]
        raw_reason = prop(ctx.body, "reason")
        reason = js_trim(raw_reason) if isinstance(raw_reason, str) else ""
        permanent = prop(ctx.body, "permanent") is True

        if not is_uuid(user_id):
            return fail(404, "User not found")
        if not reason:
            return fail(400, "A ban reason is required")
        if js_len(reason) > 300:
            return fail(400, "The ban reason must be 300 characters or fewer")

        target = await db.query("SELECT id, is_admin FROM users WHERE id = $1", [user_id])
        if not target:
            return fail(404, "User not found")
        if target[0]["is_admin"]:
            return fail(400, "Admin accounts can't be banned")

        rows = await db.query(
            """UPDATE users
       SET banned_at = CASE WHEN is_banned THEN COALESCE(banned_at, now()) ELSE now() END,
           ban_permanent = ($2::boolean OR (is_banned AND ban_permanent)),
           ban_reason = $1,
           is_banned = true
       WHERE id = $3
       RETURNING id, name, email, is_banned, ban_reason, ban_permanent""",
            [reason, permanent, user_id],
        )
        banned_user = rows[0]

        await db.query(
            "UPDATE reports SET status = 'resolved' WHERE reported_user_id = $1 AND status = 'pending'",
            [user_id],
        )
        if permanent:
            await db.query(
                """UPDATE appeals
         SET status = 'denied',
             admin_reply = 'This account has been permanently banned.',
             decided_at = now()
         WHERE user_id = $1 AND status = 'pending'""",
                [user_id],
            )

        closing = (
            "<p>This suspension is permanent.</p>"
            if banned_user["ban_permanent"]
            else "<p>If you believe this was a mistake, log in to Kimathi Marketplace to submit an appeal.</p>"
        )
        send_email(
            banned_user["email"],
            "Your Kimathi Marketplace account has been suspended",
            f"""
        <div style="font-family: sans-serif; max-width: 480px; margin: 0 auto;">
          <h2 style="color: #8C3A2B;">Account suspended</h2>
          <p>Hi {escape_html(banned_user["name"])},</p>
          <p>Your Kimathi Marketplace account has been suspended.</p>
          <p><strong>Reason:</strong> {escape_html(banned_user["ban_reason"])}</p>
          {closing}
        </div>
      """,
        )
        return 200, banned_user
    except Exception as error:
        return fail(500, error_message(error))


async def unban_user(ctx: Ctx):
    try:
        user_id = ctx.params["id"]
        if not is_uuid(user_id):
            return fail(404, "User not found")

        rows = await db.query(
            """UPDATE users
       SET is_banned = false, ban_reason = NULL, ban_permanent = false
       WHERE id = $1
       RETURNING id, name, is_banned""",
            [user_id],
        )
        if not rows:
            return fail(404, "User not found")

        await db.query(
            """UPDATE appeals
       SET status = 'approved',
           admin_reply = COALESCE(admin_reply, 'Your suspension was lifted by an administrator.'),
           decided_at = now()
       WHERE user_id = $1 AND status = 'pending'""",
            [user_id],
        )
        return 200, rows[0]
    except Exception as error:
        return fail(500, error_message(error))
