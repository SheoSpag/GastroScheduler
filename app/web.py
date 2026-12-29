"""Security headers, safe answers to unexpected errors, and the files of the interface."""
import logging
import mimetypes
from html import escape
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.datastructures import MutableHeaders
from starlette.staticfiles import StaticFiles

from app.alerts import alert
from app.config import ROOT, settings
from app.logs import request_id

logger = logging.getLogger(__name__)

CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'self'; "
    "manifest-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)
# Swagger UI and ReDoc, which only exist in development, come from a CDN and have inline code.
DOCS_CSP = (
    "default-src 'none'; script-src https://cdn.jsdelivr.net 'unsafe-inline'; "
    "style-src https://cdn.jsdelivr.net https://fonts.googleapis.com 'unsafe-inline'; font-src https://fonts.gstatic.com; "
    "img-src 'self' data: https://fastapi.tiangolo.com https://cdn.redoc.ly; connect-src 'self'; worker-src blob:; "
    "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)
HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "camera=(), geolocation=(), microphone=(), payment=()",
}

# On Windows any program can change these in the registry, and browsers reject scripts with another type.
for extension, mime_type in {
    ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".json": "application/json",
    ".webmanifest": "application/manifest+json", ".woff2": "font/woff2", ".png": "image/png", ".ico": "image/x-icon",
}.items():
    mimetypes.add_type(mime_type, extension)


def _headers_for(path: str):
    in_docs = not settings.production and path in ("/docs", "/redoc")
    is_file = path == "/" or path.startswith("/assets/")
    headers = {
        **HEADERS,
        "Content-Security-Policy": DOCS_CSP if in_docs else CSP,
        "Cache-Control": "no-cache" if is_file else "no-store",
    }
    if settings.production:
        headers["Strict-Transport-Security"] = "max-age=31536000"
    return headers


class SecurityMiddleware:
    """The outermost one, so that errors and rejected requests also get the headers."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        started, status, since, name = False, 500, perf_counter(), uuid4().hex[:16]
        request_id.set(name)

        async def send_with_headers(message):
            nonlocal started, status
            if message["type"] == "http.response.start":
                started, status = True, message["status"]
                MutableHeaders(scope=message).update({**_headers_for(scope["path"]), "X-Request-ID": name})
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        except Exception:
            logger.exception("Unhandled error in %s %s", scope["method"], _route(scope))
            alert(f"error in {scope['method']} {_route(scope)}", escape(f"Look for the request {name} in the log."))
            if started:
                raise
            await JSONResponse({"error": "Internal server error"}, 500)(scope, receive, send_with_headers)
        finally:
            if not scope["path"].startswith("/assets/"):
                took = round((perf_counter() - since) * 1000)
                fields = {"method": scope["method"], "route": _route(scope), "status": status, "ms": took}
                logger.info("%s %s %s %s ms", scope["method"], _route(scope), status, took, extra={"fields": fields})


def _route(scope) -> str:
    """The route without its values, such as /employee/{employee_id}."""
    route = scope.get("route")
    return getattr(route, "path_format", None) or getattr(route, "path", None) or "(unknown)"


class _Files(StaticFiles):
    async def check_config(self):
        """The API also works without the interface: a missing folder is a 404."""


def add_interface(app: FastAPI):
    pages = _Files(directory=ROOT / "web", check_dir=False)

    @app.get("/", include_in_schema=False)
    async def get_interface(request: Request):
        return await pages.get_response("index.html", request.scope)

    app.mount("/assets", _Files(directory=ROOT / "web" / "assets", check_dir=False), name="assets")
