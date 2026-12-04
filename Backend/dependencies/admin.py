from compat.http import Ctx


async def require_admin(ctx: Ctx):
    if not ctx.user or not ctx.user.get("is_admin"):
        return 403, {"success": False, "error": "Admin access required"}
    return None
