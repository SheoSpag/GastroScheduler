import logging
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import DataError, IntegrityError, OperationalError, TimeoutError as PoolTimeoutError
from sqlalchemy.orm.exc import StaleDataError
from starlette.exceptions import HTTPException
from starlette.middleware.body_limit import RequestBodyLimitMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import logs, worker
from app.auth.sessions import DB, check_csrf
from app.config import settings
from app.db.errors import DEADLOCK, FOREIGN_KEY, LOCKED, UNIQUE, error_code
from app.exceptions.customError import CustomError
from app.routes.idex_router import router
from app.web import SecurityMiddleware, add_interface

logger = logging.getLogger(__name__)

MAX_BODY_BYTES = 1024 * 1024


def error(status_code: int, detail, headers=None):
    return JSONResponse({"error": detail}, status_code, headers)

async def custom_error_handler(request: Request, exc: CustomError):
    return error(exc.status_code, exc.detail, exc.headers)

async def http_error_handler(request: Request, exc: HTTPException):
    return error(exc.status_code, exc.detail, exc.headers)

async def validation_error_handler(request: Request, exc: RequestValidationError):
    # Without the received value, which may be a password.
    details = [{key: item[key] for key in ("loc", "msg", "type", "ctx") if key in item} for item in exc.errors()]
    return JSONResponse({"detail": jsonable_encoder(details)}, 422)

async def out_of_range_handler(request: Request, exc: Exception):
    return error(422, "A value is out of range")

async def conflict_handler(request: Request, exc: Exception):
    """Two requests changed the same thing at once and the database only accepted one."""
    if isinstance(exc, IntegrityError) and error_code(exc) not in UNIQUE | FOREIGN_KEY:
        raise exc
    return error(409, "Someone else has just changed this. Reload and try again")

async def database_unavailable_handler(request: Request, exc: Exception):
    if isinstance(exc, OperationalError) and error_code(exc) in LOCKED | DEADLOCK:
        return await conflict_handler(request, exc)
    # Only its first line: the next ones can have whole rows.
    logger.error("The database is not available: %s", str(exc).splitlines()[0])
    return error(503, "The service is not available right now. Try again in a minute")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logs.configure(settings.json_logs)
    threads = worker.start() if settings.run_worker else []
    yield
    if threads:
        worker.stop(threads)


def create_app() -> FastAPI:
    docs = {"docs_url": None, "redoc_url": None, "openapi_url": None} if settings.production else {}
    app = FastAPI(title="GastroScheduler", dependencies=[Depends(check_csrf)], lifespan=lifespan, **docs)

    app.add_exception_handler(CustomError, custom_error_handler)
    app.add_exception_handler(HTTPException, http_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(DataError, out_of_range_handler)
    app.add_exception_handler(OverflowError, out_of_range_handler)
    app.add_exception_handler(IntegrityError, conflict_handler)
    app.add_exception_handler(StaleDataError, conflict_handler)
    app.add_exception_handler(OperationalError, database_unavailable_handler)
    app.add_exception_handler(PoolTimeoutError, database_unavailable_handler)

    # The last one added is the first one to see the request.
    app.add_middleware(RequestBodyLimitMiddleware, max_body_size=MAX_BODY_BYTES)
    if settings.production:
        # localhost, for the health check from inside the server
        hosts = [urlsplit(settings.public_base_url).hostname, "localhost", "127.0.0.1"]
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts, www_redirect=False)
    app.add_middleware(SecurityMiddleware)

    @app.get("/health")
    def health(db: DB):
        """"ok", or "degraded" if the site works but emails are not going out. Without a database it is a 503."""
        db.execute(text("SELECT 1"))
        return {"status": "ok" if worker.is_healthy(db) else "degraded"}

    app.include_router(router)
    add_interface(app)
    return app


app = create_app()
