"""FastAPI application factory. Run with: uvicorn src.main:app --reload"""

import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response, status
from fastapi.responses import JSONResponse

from src.api.router import api_router
from src.core.cache import close_redis, init_redis
from src.core.database import SessionFactory, engine
from src.core.settings import settings
from src.services.exceptions import (
    AuthenticationError,
    ConflictError,
    InvalidReferenceError,
    NotFoundError,
    ServiceError,
)
from src.services.platform_clients import MockPlatformClient

logging.basicConfig(level=logging.DEBUG if settings.debug else logging.INFO)

_ERROR_STATUS: dict[type[ServiceError], int] = {
    NotFoundError: status.HTTP_404_NOT_FOUND,
    ConflictError: status.HTTP_409_CONFLICT,
    InvalidReferenceError: status.HTTP_422_UNPROCESSABLE_ENTITY,
    AuthenticationError: status.HTTP_401_UNAUTHORIZED,
}


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    await init_redis()
    yield
    await close_redis()
    await engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        description="Unified catalog of movies and shows across OTT platforms.",
        lifespan=lifespan,
    )
    # Overridable in tests.
    app.state.session_factory = SessionFactory
    app.state.platform_client = MockPlatformClient()

    @app.exception_handler(ServiceError)
    async def service_error_handler(_: Request, exc: ServiceError) -> JSONResponse:
        code = _ERROR_STATUS.get(type(exc), status.HTTP_400_BAD_REQUEST)
        headers = {"WWW-Authenticate": "Bearer"} if code == 401 else None
        return JSONResponse(status_code=code, content={"detail": exc.message}, headers=headers)

    @app.middleware("http")
    async def timing_header(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        start = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Process-Time-Ms"] = f"{(time.perf_counter() - start) * 1000:.1f}"
        return response

    app.include_router(api_router, prefix=settings.api_v1_prefix)
    return app


app = create_app()
