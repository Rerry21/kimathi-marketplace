from compat.http import Ctx, error_message, fail
from compat.js import prop, truthy
from config import db


async def send_message(ctx: Ctx):
    try:
        sender_id = ctx.user["id"]
        listing_id = prop(ctx.body, "listing_id")
        receiver_id = prop(ctx.body, "receiver_id")
        body = prop(ctx.body, "body")

        if not truthy(listing_id) or not truthy(receiver_id) or not truthy(body):
            return fail(400, "Missing required fields")

        rows = await db.query(
            """INSERT INTO messages (listing_id, sender_id, receiver_id, body)
       VALUES ($1, $2, $3, $4)
       RETURNING *""",
            [listing_id, sender_id, receiver_id, body],
        )
        return 201, rows[0]
    except Exception as error:
        return fail(500, error_message(error))


async def get_conversations(ctx: Ctx):
    try:
        rows = await db.query(
            """SELECT DISTINCT ON (listing_id, other_user_id)
         m.listing_id,
         CASE WHEN m.sender_id = $1 THEN m.receiver_id ELSE m.sender_id END AS other_user_id,
         u.name AS other_user_name,
         l.title AS listing_title,
         m.body AS last_message,
         m.sender_id AS last_sender_id,
         m.created_at,
         (
           SELECT COUNT(*) FROM messages
           WHERE listing_id = m.listing_id
             AND sender_id = CASE WHEN m.sender_id = $1 THEN m.receiver_id ELSE m.sender_id END
             AND receiver_id = $1
             AND read = false
         ) AS unread_count
       FROM messages m
       JOIN users u ON u.id = CASE WHEN m.sender_id = $1 THEN m.receiver_id ELSE m.sender_id END
       JOIN listings l ON l.id = m.listing_id
       WHERE m.sender_id = $1 OR m.receiver_id = $1
       ORDER BY listing_id, other_user_id, m.created_at DESC""",
            [ctx.user["id"]],
        )
        return 200, rows
    except Exception as error:
        return fail(500, error_message(error))


async def get_thread(ctx: Ctx):
    try:
        user_id = ctx.user["id"]
        listing_id = ctx.params["listingId"]
        other_user_id = ctx.params["otherUserId"]

        rows = await db.query(
            """SELECT * FROM messages
       WHERE listing_id = $1
         AND (
           (sender_id = $2 AND receiver_id = $3)
           OR (sender_id = $3 AND receiver_id = $2)
         )
       ORDER BY created_at ASC""",
            [listing_id, user_id, other_user_id],
        )
        await db.query(
            """UPDATE messages
       SET read = true
       WHERE listing_id = $1 AND sender_id = $2 AND receiver_id = $3 AND read = false""",
            [listing_id, other_user_id, user_id],
        )
        return 200, rows
    except Exception as error:
        return fail(500, error_message(error))


async def get_unread_count(ctx: Ctx):
    try:
        rows = await db.query(
            "SELECT COUNT(*) FROM messages WHERE receiver_id = $1 AND read = false", [ctx.user["id"]]
        )
        return 200, {"count": int(rows[0]["count"])}
    except Exception as error:
        return fail(500, error_message(error))
