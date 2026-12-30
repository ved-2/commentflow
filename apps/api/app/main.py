import asyncio
from contextlib import asynccontextmanager

import redis.asyncio as redis
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware

from app.api.v1.router import api_router
from app.core.config import get_settings, settings
from app.core.exceptions import CommentFlowException
from app.db.session import engine
from app.services.auto_reply_service import auto_reply_poll_loop


redis_client = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global redis_client

    redis_client = redis.from_url(
        settings.REDIS_URL,
        decode_responses=True,
    )

    stop_event = asyncio.Event()
    poll_task = None
    if settings.AUTO_REPLY_ENABLED:
        poll_task = asyncio.create_task(auto_reply_poll_loop(stop_event))

    yield

    stop_event.set()
    if poll_task is not None:
        poll_task.cancel()
        try:
            await poll_task
        except asyncio.CancelledError:
            pass

    await redis_client.aclose()
    await engine.dispose()


app = FastAPI(
    title=settings.APP_NAME,
    debug=settings.DEBUG,
    lifespan=lifespan,
)

settings = get_settings()

if not settings.SESSION_SECRET_KEY:
    raise RuntimeError("SESSION_SECRET_KEY is not configured")

is_cross_site_https = settings.FRONTEND_URL.startswith("https://")
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.SESSION_SECRET_KEY,
    same_site="none" if is_cross_site_https else "lax",
    https_only=True if is_cross_site_https else not settings.DEBUG,
    max_age=600,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_URL.rstrip("/")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(
    api_router,
    prefix="/api/v1",
)


@app.exception_handler(CommentFlowException)
async def commentflow_exception_handler(
    request: Request,
    exc: CommentFlowException,
):
    status_codes = {
        "RESOURCE_NOT_FOUND": 404,
        "PERMISSION_DENIED": 403,
        "RESOURCE_CONFLICT": 409,
        "VALIDATION_ERROR": 400,
        "INTERNAL_ERROR": 500,
    }

    return JSONResponse(
        status_code=status_codes.get(exc.code, 500),
        content={
            "success": False,
            "message": exc.message,
            "code": exc.code,
        },
    )


@app.get("/", tags=["General"])
async def root():
    return {
        "message": "Welcome to CommentFlow API",
        "environment": settings.APP_ENV,
    }


@app.get("/health", tags=["Health"])
async def health_check():
    return {"status": "healthy"}


@app.get("/health/ready", tags=["Health"])
async def readiness_check():
    database_status = "healthy"
    redis_status = "healthy"

    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except Exception:
        database_status = "unhealthy"

    try:
        await redis_client.ping()
    except Exception:
        redis_status = "unhealthy"

    overall_status = (
        "healthy"
        if database_status == "healthy" and redis_status == "healthy"
        else "unhealthy"
    )

    return {
        "status": overall_status,
        "services": {
            "database": database_status,
            "redis": redis_status,
        },
    }