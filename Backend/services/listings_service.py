from compat.http import Ctx, error_message, fail
from compat.js import UNDEFINED, is_uuid, js_includes, js_string, nullish, prop
from config import db

VALID_STATUSES = ["available", "reserved", "sold"]
MAX_IMAGES = 6


def clean_urls(value):
    if not isinstance(value, list):
        return None
    return [url for url in value if isinstance(url, str) and len(url) > 0][:MAX_IMAGES]


async def save_listing_images(listing_id, urls):
    await db.query("DELETE FROM listing_images WHERE listing_id = $1", [listing_id])
    if not urls:
        return
    placeholders = ", ".join(f"($1, ${i * 2 + 2}, ${i * 2 + 3})" for i in range(len(urls)))
    values = [listing_id]
    for position, url in enumerate(urls):
        values += [url, position]
    await db.query(
        f"INSERT INTO listing_images (listing_id, image_url, position) VALUES {placeholders}", values
    )


async def get_listings(ctx: Ctx):
    try:
        seller_id = ctx.query.get("seller_id", UNDEFINED)
        if seller_id is not UNDEFINED and (not isinstance(seller_id, str) or not is_uuid(seller_id)):
            return fail(400, "Invalid seller")

        if seller_id:
            rows = await db.query(
                """SELECT l.* FROM listings l
           LEFT JOIN users u ON u.id = l.seller_id
           WHERE l.seller_id = $1 AND COALESCE(u.is_banned, false) = false
           ORDER BY l.created_at DESC""",
                [seller_id],
            )
        else:
            rows = await db.query(
                """SELECT l.* FROM listings l
           LEFT JOIN users u ON u.id = l.seller_id
           WHERE l.status <> 'sold' AND COALESCE(u.is_banned, false) = false
           ORDER BY l.created_at DESC"""
            )
        return 200, rows
    except Exception as error:
        return fail(500, error_message(error))


async def get_listing_by_id(ctx: Ctx):
    try:
        listing_id = ctx.params["id"]
        if not is_uuid(listing_id):
            return fail(404, "Listing not found")

        rows = await db.query(
            """SELECT l.* FROM listings l
       LEFT JOIN users u ON u.id = l.seller_id
       WHERE l.id = $1 AND COALESCE(u.is_banned, false) = false""",
            [listing_id],
        )
        if not rows:
            return fail(404, "Listing not found")

        listing = rows[0]
        images = await db.query(
            "SELECT image_url FROM listing_images WHERE listing_id = $1 ORDER BY position ASC",
            [listing_id],
        )
        listing["images"] = [row["image_url"] for row in images]
        return 200, listing
    except Exception as error:
        return fail(500, error_message(error))


async def create_listing(ctx: Ctx):
    try:
        body = ctx.body
        fields = [prop(body, key) for key in ("title", "description", "price", "category", "condition", "location")]
        image_urls = prop(body, "image_urls")
        seller_id = ctx.user["id"]

        urls = clean_urls(image_urls) or []
        cover = urls[0] if urls else None

        rows = await db.query(
            """INSERT INTO listings (seller_id, title, description, price, category, condition, location, image_url)
       VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
       RETURNING *""",
            [seller_id, *fields, cover],
        )
        listing = rows[0]
        if urls:
            await save_listing_images(listing["id"], urls)
        listing["images"] = urls
        return 201, listing
    except Exception as error:
        return fail(500, error_message(error))


async def update_listing(ctx: Ctx):
    try:
        listing_id = ctx.params["id"]
        body = ctx.body
        title, description, price = prop(body, "title"), prop(body, "description"), prop(body, "price")
        category, condition, location = prop(body, "category"), prop(body, "condition"), prop(body, "location")
        status, image_urls = prop(body, "status"), prop(body, "image_urls")

        if not is_uuid(listing_id):
            return fail(404, "Listing not found")
        if status is not UNDEFINED and not js_includes(VALID_STATUSES, status):
            return fail(400, "Invalid status")

        existing = await db.query("SELECT seller_id FROM listings WHERE id = $1", [listing_id])
        if not existing:
            return fail(404, "Listing not found")
        if existing[0]["seller_id"] != ctx.user["id"]:
            return fail(403, "You can only edit your own listings")

        rows = await db.query(
            """UPDATE listings
       SET title = $1, description = $2, price = $3, category = $4,
           condition = $5, location = $6, status = COALESCE($7, status)
       WHERE id = $8
       RETURNING *""",
            [title, description, price, category, condition, location,
             None if nullish(status) else status, listing_id],
        )
        listing = rows[0]

        urls = clean_urls(image_urls)
        if urls is not None:
            cover = urls[0] if urls else None
            await db.query("UPDATE listings SET image_url = $1 WHERE id = $2", [cover, listing_id])
            await save_listing_images(listing_id, urls)
            listing["image_url"] = cover
            listing["images"] = urls
        return 200, listing
    except Exception as error:
        return fail(500, error_message(error))


async def delete_listing(ctx: Ctx):
    try:
        listing_id = ctx.params["id"]
        if not is_uuid(listing_id):
            return fail(404, "Listing not found")

        existing = await db.query("SELECT seller_id FROM listings WHERE id = $1", [listing_id])
        if not existing:
            return fail(404, "Listing not found")
        if existing[0]["seller_id"] != ctx.user["id"]:
            return fail(403, "You can only delete your own listings")

        rows = await db.query("DELETE FROM listings WHERE id = $1 RETURNING *", [listing_id])
        return 200, {"success": True, "deleted": rows[0]}
    except Exception as error:
        return fail(500, error_message(error))
