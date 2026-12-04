import asyncio
import base64

from starlette.datastructures import UploadFile

from compat.http import Ctx, UploadError, error_message, fail
from config.cloudinary import upload_data_uri

ALLOWED_TYPES = ["image/jpeg", "image/png", "image/webp", "image/gif"]
MAX_FILE_SIZE = 5 * 1024 * 1024


def multer(field: str, max_count: int):
    async def step(ctx: Ctx):
        content_type = ctx.headers.get("content-type", "").lower()
        if not content_type.startswith("multipart/form-data"):
            ctx.files = []
            return None
        form = await ctx.request.form(max_files=10_000, max_fields=10_000)
        files = []
        try:
            for name, value in form.multi_items():
                if not isinstance(value, UploadFile):
                    continue
                if name != field or len(files) >= max_count:
                    raise UploadError("LIMIT_UNEXPECTED_FILE")
                mimetype = (value.content_type or "text/plain").lower()
                if mimetype not in ALLOWED_TYPES:
                    raise UploadError("INVALID_FILE_TYPE", "Only JPG, PNG, WebP or GIF images are allowed")
                data = await value.read()
                if len(data) > MAX_FILE_SIZE:
                    raise UploadError("LIMIT_FILE_SIZE")
                files.append((value.content_type, data))
        finally:
            await form.close()
        ctx.files = files
        return None

    return step


def _data_uri(mimetype: str, data: bytes) -> str:
    return f"data:{mimetype};base64,{base64.b64encode(data).decode()}"


async def upload_image(ctx: Ctx):
    try:
        if not ctx.files:
            return fail(400, "No file uploaded")
        mimetype, data = ctx.files[0]
        result = await upload_data_uri(_data_uri(mimetype, data))
        return 200, {"url": result["secure_url"]}
    except Exception as error:
        return fail(500, error_message(error))


async def upload_images(ctx: Ctx):
    try:
        if not ctx.files:
            return fail(400, "No files uploaded")
        results = await asyncio.gather(
            *(upload_data_uri(_data_uri(mimetype, data)) for mimetype, data in ctx.files)
        )
        return 200, {"urls": [result["secure_url"] for result in results]}
    except Exception as error:
        return fail(500, error_message(error))
