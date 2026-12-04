import asyncio
import time

import bcrypt
import jwt

from compat.js import fix_surrogates, js_len, utf8_len
from config.settings import jwt_secret

MAX_PASSWORD_BYTES = 72
TOKEN_LIFETIME_SECONDS = 7 * 24 * 60 * 60


def password_problem(password):
    if not isinstance(password, str) or js_len(password) < 8:
        return "Password must be at least 8 characters"
    if utf8_len(fix_surrogates(password)) > MAX_PASSWORD_BYTES:
        return "Password is too long"
    return None


async def hash_password(password: str) -> str:
    data = fix_surrogates(password).encode("utf-8")
    hashed = await asyncio.to_thread(bcrypt.hashpw, data, bcrypt.gensalt(10))
    return hashed.decode()


async def password_matches(password, password_hash) -> bool:
    if not isinstance(password, str) or not isinstance(password_hash, str):
        raise TypeError("data must be a string or Buffer and hash must be a string")
    data = fix_surrogates(password).encode("utf-8")[:MAX_PASSWORD_BYTES]
    try:
        return await asyncio.to_thread(bcrypt.checkpw, data, password_hash.encode())
    except ValueError:
        return False


def sign_token(user: dict) -> str:
    secret = jwt_secret()
    if not secret:
        raise ValueError("secretOrPrivateKey must have a value")
    issued_at = int(time.time())
    payload = {"id": user["id"], "email": user["email"], "iat": issued_at, "exp": issued_at + TOKEN_LIFETIME_SECONDS}
    return jwt.encode(payload, secret, algorithm="HS256")
