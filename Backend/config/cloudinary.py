import asyncio

import cloudinary
import cloudinary.uploader

from config.settings import env

cloudinary.config(
    cloud_name=env("CLOUDINARY_CLOUD_NAME"),
    api_key=env("CLOUDINARY_API_KEY"),
    api_secret=env("CLOUDINARY_API_SECRET"),
)

FOLDER = "kimathi-marketplace"


async def upload_data_uri(data_uri: str) -> dict:
    return await asyncio.to_thread(cloudinary.uploader.upload, data_uri, folder=FOLDER)
