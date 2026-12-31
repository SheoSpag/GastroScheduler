"""Security headers, safe answers to unexpected errors, and the files of the interface."""
import hashlib
import logging
import mimetypes
import re
from base64 import b64encode
from html import escape
from pathlib import Path, PurePosixPath
from posixpath import normpath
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
                # Only _Files says how long something can be kept, and only the page which scripts are written inside it.
                own = {key: headers[key] for key in ("Cache-Control", "Content-Security-Policy") if key in headers}
                headers.update({**_headers_for(scope["path"]), "X-Request-ID": name, **own})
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
        self.mark = self.page = self.csp = None
        self.look()

    async def check_config(self):
        """The API also works without the interface: a missing folder is a 404."""

    def look(self):
        """The mark changes when any file does, and then the page is written again. It takes some milliseconds."""
        web = self.directory.parent
        files = sorted((path.relative_to(web).as_posix(), path.stat().st_size, path.stat().st_mtime_ns) for path in web.rglob("*") if path.is_file())
        mark = hashlib.sha256(repr(files).encode()).hexdigest()[:12]
        if mark != self.mark:
            self.page, self.csp = _write_page(web, mark) if (web / "index.html").is_file() else (None, CSP)
            self.mark = mark

    async def get_response(self, path: str, scope):
        mark, rest = MARKED.fullmatch(path).groups()
        response = await super().get_response(rest, scope)
        if mark == self.mark and response.status_code in (200, 304):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


IMPORTS = re.compile(r'^(?:import|export)\b[^;"]*"(\.[^"]+)"', re.M)

def _modules(folder: Path, *names: str) -> set[str]:
    """Those files and all that they import when they load, from the folder of the scripts."""
    found, pending = set(), list(names)
    while pending:
        name = pending.pop()
        file = folder / name
        if name in found or not file.is_file():
            continue
        found.add(name)
        pending += [normpath(f"{PurePosixPath(name).parent}/{other}") for other in IMPORTS.findall(file.read_text(encoding="utf-8"))]
    return found


def _write_page(web: Path, mark: str) -> tuple[str, str]:
    """
    index.html with the addresses of this version, and its CSP. The modules are announced, so the browser asks for all of
    them at once; those of only one kind of account, by first.js, which knows whose browser it is. The classic scripts
    are needed before anything is drawn or asked for: they go inside the page, and the browser accepts them by their hash.
    """
    js = web / "assets" / "js"
    page, hashes = (web / "index.html").read_text(encoding="utf-8"), []
    core = _modules(js, "start.js", "main.js")
    links = "".join(f'  <link rel="modulepreload" href="/assets/js/{name}">\n' for name in sorted(core))
    sides = "".join(f' data-{side}="{" ".join(sorted(_modules(js, f"views/for-{side}.js") - core))}"' for side in ("managers", "employees"))

    def inside(tag):
        code = (js / tag[1]).read_text(encoding="utf-8")
        hashes.append(b64encode(hashlib.sha256(code.encode()).digest()).decode())
        return f"<script{tag[2]}>{code}</script>"

    page = page.replace("</head>", f"{links}</head>").replace(' data-folder="', f'{sides} data-folder="').replace('"/assets/', f'"/assets/v-{mark}/')
    page = CLASSIC.sub(inside, page)
    allowed = "".join(f" 'sha256-{value}'" for value in hashes)
    return page, CSP.replace("script-src 'self'", f"script-src 'self'{allowed}")


CLASSIC = re.compile(r'<script src="[^"]*/js/(\w+\.js)"([^>]*)></script>')
MARKED = re.compile(r"(?:v-([0-9a-f]{12})[\\/])?(.*)", re.S)


def add_interface(app: FastAPI):
    folder = ROOT / "web"
    files = _Files(folder / "assets")

    @app.get("/", include_in_schema=False)
    def get_interface(request: Request):
        if not settings.production:  # there, a new version is a new server
            files.look()
        if files.page is None:
            raise HTTPException(404)
        headers = {"ETag": f'"{files.mark}"', "Content-Security-Policy": files.csp}
        if files.mark in request.headers.get("if-none-match", ""):
            return Response(status_code=304, headers=headers)
        return Response(files.page, media_type="text/html", headers=headers)

    @app.get("/sw.js", include_in_schema=False)
    def get_notices_script():
        """What shows the notices while the application is closed. A browser only accepts it from here, for the whole site."""
        try:
            return Response((folder / "sw.js").read_bytes(), media_type="text/javascript")
        except FileNotFoundError:
            raise HTTPException(404) from None

    app.mount("/assets", files, name="assets")
