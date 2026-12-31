"""Security headers, safe answers to unexpected errors, and the files of the interface."""
import hashlib
import logging
import mimetypes
import re
from html import escape
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException
from starlette.staticfiles import StaticFiles

from app.alerts import alert
from app.config import ROOT, settings
from app.logs import request_id

logger = logging.getLogger(__name__)

CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'self'; "
    "manifest-src 'self'; worker-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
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
    "Permissions-Policy": "camera=(), geolocation=(self), microphone=(), payment=()",
}

# On Windows any program can change these in the registry, and browsers reject scripts with another type.
for extension, mime_type in {
    ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".json": "application/json",
    ".webmanifest": "application/manifest+json", ".woff2": "font/woff2", ".png": "image/png", ".ico": "image/x-icon",
}.items():
    mimetypes.add_type(mime_type, extension)


def _headers_for(path: str):
    in_docs = not settings.production and path in ("/docs", "/redoc")
    is_file = path in ("/", "/sw.js") or path.startswith("/assets/")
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
                headers = MutableHeaders(scope=message)
                kept = headers.get("Cache-Control")  # only _Files says how long something can be kept
                headers.update({**_headers_for(scope["path"]), "X-Request-ID": name, **({"Cache-Control": kept} if kept else {})})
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
    """
    The files of the interface. The page asks for them with the mark of this version, /assets/v-<mark>/js/main.js,
    and browsers keep those for ever: a new version has other addresses. The imports between modules are relative,
    so they carry the mark too. Without the mark, or with an old one, the file is the same but it is not kept.
    """

    def __init__(self, directory):
        super().__init__(directory=directory, check_dir=False)
        self.look()

    async def check_config(self):
        """The API also works without the interface: a missing folder is a 404."""

    def look(self):
        """The mark changes when any file does. It takes some milliseconds, and only the page does it."""
        web = self.directory.parent
        files = sorted((path.relative_to(web).as_posix(), path.stat().st_size, path.stat().st_mtime_ns) for path in web.rglob("*") if path.is_file())
        self.modules = [name for name, *_ in files if name.startswith("assets/js/") and not name.startswith("assets/js/lang/") and name != "assets/js/theme.js"]
        self.mark = hashlib.sha256(repr(files).encode()).hexdigest()[:12]

    async def get_response(self, path: str, scope):
        mark, rest = MARKED.fullmatch(path).groups()
        response = await super().get_response(rest, scope)
        if mark == self.mark and response.status_code in (200, 304):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


MARKED = re.compile(r"(?:v-([0-9a-f]{12})[\\/])?(.*)", re.S)


def add_interface(app: FastAPI):
    folder = ROOT / "web"
    files = _Files(folder / "assets")

    @app.get("/", include_in_schema=False)
    def get_interface(request: Request):
        """The page, with the addresses of this version and every module announced: the browser asks for all of them at once."""
        try:
            page = (folder / "index.html").read_text(encoding="utf-8")
        except FileNotFoundError:
            raise HTTPException(404) from None
        files.look()
        headers = {"ETag": f'"{files.mark}"'}
        if files.mark in request.headers.get("if-none-match", ""):
            return Response(status_code=304, headers=headers)
        links = "".join(f'  <link rel="modulepreload" href="/{name}">\n' for name in files.modules)
        page = page.replace("</head>", f"{links}</head>").replace('"/assets/', f'"/assets/v-{files.mark}/')
        return Response(page, media_type="text/html", headers=headers)

    @app.get("/sw.js", include_in_schema=False)
    def get_notices_script():
        """What shows the notices while the application is closed. A browser only accepts it from here, for the whole site."""
        try:
            return Response((folder / "sw.js").read_bytes(), media_type="text/javascript")
        except FileNotFoundError:
            raise HTTPException(404) from None

    app.mount("/assets", files, name="assets")
