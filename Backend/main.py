from contextlib import asynccontextmanager

from fastapi import FastAPI, Request

from compat.http import error_message, fail, run
from compat.middleware import ExpressCompat
from config import db
from config.cors import describe_cors
from config.settings import port
from routers import admin, appeals, auth, listings, messages, reports, upload, users


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await db.open_pool()
    print(f"Server running on port {port()}", flush=True)
    print(describe_cors(), flush=True)
    yield
    await db.close_pool()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False)


async def _root(_ctx):
    return 200, "Kimathi Marketplace API is running"


async def _db_test(_ctx):
    try:
        await db.query("SELECT 1")
        return 200, {"success": True}
    except Exception as error:
        return fail(500, error_message(error))


@app.get("/")
async def root(request: Request):
    return await run(request, _root)


@app.get("/db-test")
async def db_test(request: Request):
    return await run(request, _db_test)


ROUTE_TABLE = [("/", {"GET"}), ("/db-test", {"GET"})]
for router_module in (listings, auth, messages, upload, reports, users, appeals, admin):
    app.include_router(router_module.router)
    ROUTE_TABLE += [(route.path, route.methods) for route in router_module.router.routes]

app = ExpressCompat(app, ROUTE_TABLE)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=port(), server_header=False)
