import hashlib
import re
import secrets

from compat.http import Ctx, error_message, fail, log_error
from compat.js import js_len, js_trim, prop, truthy
from config import db
from config.email import escape_html, send_email
from config.settings import frontend_url, log_reset_links
from services.passwords import hash_password, password_matches, password_problem, sign_token

RESET_TTL_MINUTES = 60
TOKEN_PATTERN = re.compile(r"[a-f0-9]{64}")
INVALID_RESET = "This reset link is invalid or has expired"


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


async def signup(ctx: Ctx):
    try:
        body = ctx.body
        name, email = prop(body, "name"), prop(body, "email")
        password, location = prop(body, "password"), prop(body, "location")

        if not truthy(name) or not truthy(email) or not truthy(password):
            return fail(400, "Name, email and password are required")

        problem = password_problem(password)
        if problem:
            return fail(400, problem)

        existing = await db.query("SELECT id FROM users WHERE email = $1", [email])
        if existing:
            return fail(409, "Email already registered")

        password_hash = await hash_password(password)
        if not isinstance(name, str):
            raise TypeError("name.trim is not a function")

        rows = await db.query(
            """INSERT INTO users (name, email, password_hash, location)
       VALUES ($1, $2, $3, $4)
       RETURNING id, name, email, location, profile_image_url, is_admin, created_at""",
            [js_trim(name), email, password_hash, location],
        )
        user = rows[0]
        token = sign_token(user)

        send_email(
            user["email"],
            "Welcome to Kimathi Marketplace",
            f"""
        <div style="font-family: sans-serif; max-width: 480px; margin: 0 auto;">
          <h2 style="color: #C1561F;">Welcome, {escape_html(user["name"])}!</h2>
          <p>Your Kimathi Marketplace account is ready. You can now browse listings, message sellers, and post your own items for sale.</p>
          <p>This platform is for in-person exchange only, right on campus, between fellow Dedan Kimathi students.</p>
          <p style="color: #6B6659; font-size: 0.85rem; margin-top: 2rem;">If you didn't create this account, you can ignore this email.</p>
        </div>
      """,
        )
        return 201, {"user": user, "token": token}
    except Exception as error:
        return fail(500, error_message(error))


async def login(ctx: Ctx):
    try:
        email, password = prop(ctx.body, "email"), prop(ctx.body, "password")
        if not truthy(email) or not truthy(password):
            return fail(400, "Email and password are required")

        rows = await db.query("SELECT * FROM users WHERE email = $1", [email])
        if not rows:
            return fail(401, "Invalid email or password")

        user = rows[0]
        if not await password_matches(password, user["password_hash"]):
            return fail(401, "Invalid email or password")

        token = sign_token(user)
        return 200, {
            "user": {
                "id": user["id"],
                "name": user["name"],
                "email": user["email"],
                "location": user["location"],
                "profile_image_url": user["profile_image_url"],
                "is_admin": user["is_admin"],
                "is_banned": user["is_banned"],
            },
            "token": token,
        }
    except Exception as error:
        return fail(500, error_message(error))


async def forgot_password(ctx: Ctx):
    raw_email = prop(ctx.body, "email")
    email = js_trim(raw_email) if isinstance(raw_email, str) else ""

    if not email or js_len(email) > 254:
        return fail(400, "Enter your email address")

    same_reply = {
        "success": True,
        "message": "If an account exists for that email, we've sent a password reset link.",
    }

    try:
        found = await db.query(
            "SELECT id, name, email FROM users WHERE lower(email) = lower($1) LIMIT 1", [email]
        )
        if not found:
            return 200, same_reply

        account = found[0]
        recent = await db.query(
            """SELECT
         COUNT(*) FILTER (WHERE created_at > now() - interval '1 hour') AS last_hour,
         COALESCE(bool_or(created_at > now() - interval '60 seconds'), false) AS too_soon
       FROM password_resets
       WHERE user_id = $1""",
            [account["id"]],
        )
        if int(recent[0]["last_hour"]) >= 5 or recent[0]["too_soon"]:
            return 200, same_reply

        token = secrets.token_hex(32)

        await db.query(
            "UPDATE password_resets SET used_at = now() WHERE user_id = $1 AND used_at IS NULL",
            [account["id"]],
        )
        await db.query(
            """INSERT INTO password_resets (user_id, token_hash, expires_at)
       VALUES ($1, $2, now() + make_interval(mins => $3::int))""",
            [account["id"], hash_token(token), RESET_TTL_MINUTES],
        )
        await db.query("DELETE FROM password_resets WHERE created_at < now() - interval '7 days'")

        link = f"{frontend_url()}/reset-password?token={token}"
        if log_reset_links():
            print(f"[dev] Password reset link for {account['email']}: {link}", flush=True)

        send_email(
            account["email"],
            "Reset your Kimathi Marketplace password",
            f"""
        <div style="font-family: sans-serif; max-width: 480px; margin: 0 auto;">
          <h2 style="color: #C1561F;">Reset your password</h2>
          <p>Hi {escape_html(account["name"])},</p>
          <p>We got a request to reset the password for your Kimathi Marketplace account. Use the button below to choose a new one. The link works once and expires in {RESET_TTL_MINUTES} minutes.</p>
          <p style="margin: 1.5rem 0;">
            <a href="{escape_html(link)}" style="background: #C1561F; color: #ffffff; padding: 12px 22px; border-radius: 4px; text-decoration: none; display: inline-block;">Reset password</a>
          </p>
          <p style="color: #6B6659; font-size: 0.85rem;">Or paste this link into your browser:<br>{escape_html(link)}</p>
          <p style="color: #6B6659; font-size: 0.85rem;">If you didn't ask for this, you can ignore this email. Your password won't change.</p>
        </div>
      """,
        )
        return 200, same_reply
    except Exception as error:
        log_error("forgotPassword failed:", error_message(error))
        return 200, same_reply


async def reset_password(ctx: Ctx):
    token, password = prop(ctx.body, "token"), prop(ctx.body, "password")

    if not isinstance(token, str) or not TOKEN_PATTERN.fullmatch(token):
        return fail(400, INVALID_RESET)

    problem = password_problem(password)
    if problem:
        return fail(400, problem)

    async with db.acquire() as client:
        try:
            await client.execute("BEGIN")
            found = await client.query(
                """SELECT pr.id, pr.user_id, u.name, u.email
       FROM password_resets pr
       JOIN users u ON u.id = pr.user_id
       WHERE pr.token_hash = $1 AND pr.used_at IS NULL AND pr.expires_at > now()
       FOR UPDATE OF pr""",
                [hash_token(token)],
            )
            if not found:
                await client.execute("ROLLBACK")
                return fail(400, INVALID_RESET)

            reset = found[0]
            password_hash = await hash_password(password)

            await client.query(
                "UPDATE users SET password_hash = $1, password_changed_at = now() WHERE id = $2",
                [password_hash, reset["user_id"]],
            )
            await client.query(
                "UPDATE password_resets SET used_at = now() WHERE user_id = $1 AND used_at IS NULL",
                [reset["user_id"]],
            )
            await client.execute("COMMIT")

            send_email(
                reset["email"],
                "Your Kimathi Marketplace password was changed",
                f"""
        <div style="font-family: sans-serif; max-width: 480px; margin: 0 auto;">
          <h2 style="color: #C1561F;">Password changed</h2>
          <p>Hi {escape_html(reset["name"])},</p>
          <p>The password for your Kimathi Marketplace account was just changed, and you were logged out of your other devices.</p>
          <p style="color: #6B6659; font-size: 0.85rem;">If this wasn't you, reset your password again right away.</p>
        </div>
      """,
            )
            return 200, {"success": True}
        except Exception as error:
            try:
                await client.execute("ROLLBACK")
            except Exception:
                pass
            return fail(500, error_message(error))
