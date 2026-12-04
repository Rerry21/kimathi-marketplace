import math

import jwt

from compat.http import UNDEFINED, Ctx, error_message
from config import db
from config.settings import jwt_secret


def _verify(token):
    secret = jwt_secret()
    if not isinstance(token, str) or token == "" or not secret:
        raise jwt.InvalidTokenError("jwt must be provided")
    decoded = jwt.decode(
        token,
        secret,
        algorithms=["HS256", "HS384", "HS512"],
        options={"verify_iat": False, "verify_aud": False, "verify_iss": False, "verify_sub": False, "verify_jti": False},
    )
    return decoded


async def _authenticate(ctx: Ctx, allow_banned: bool):
    header = ctx.headers.get("authorization")
    if not header or not header.startswith("Bearer"):
        return 401, {"success": False, "error": "No token provided"}

    pieces = header.split(" ")
    token = pieces[1] if len(pieces) > 1 else None
    try:
        decoded = _verify(token)
    except Exception:
        return 401, {"success": False, "error": "Invalid or expired token"}

    try:
        rows = await db.query(
            """SELECT id, email, is_admin, is_banned, ban_reason, password_changed_at
      FROM users WHERE id = $1""",
            [decoded.get("id", UNDEFINED) if isinstance(decoded, dict) else UNDEFINED],
        )
        if not rows:
            return 401, {"success": False, "error": "This account no longer exists"}

        account = rows[0]
        changed = account["password_changed_at"]
        if changed:
            changed_at = math.floor(changed.timestamp())
            iat = decoded.get("iat")
            if isinstance(iat, bool) or not isinstance(iat, (int, float)) or iat < changed_at:
                return 401, {"success": False, "error": "Your password was changed. Please log in again."}

        if account["is_banned"] and not allow_banned:
            reason = account["ban_reason"]
            suffix = f"Reason:{reason}" if reason else ""
            return 403, {"success": False, "error": f"Your account has been suspended.{suffix}"}

        ctx.user = {
            "id": account["id"],
            "email": account["email"],
            "is_admin": account["is_admin"],
            "is_banned": account["is_banned"],
        }
        return None
    except Exception as error:
        _ = error_message(error)
        return 500, {"success": False, "error": UNDEFINED}


async def require_auth(ctx: Ctx):
    return await _authenticate(ctx, False)


async def require_auth_allow_banned(ctx: Ctx):
    return await _authenticate(ctx, True)
