"""Headers, protection against CSRF, errors, and the files of the interface."""
import hashlib
import re
from base64 import b64encode

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app import web
from app.config import settings
from app.db.db import get_db
from main import MAX_BODY_BYTES, app, create_app
from tests.conftest import client_of
from tests.test_auth import owner, log_in  # noqa: F401

CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'self'; "
    "manifest-src 'self'; worker-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)
SITE = "https://turnos.example.com"
BLOCKED = (403, {"error": "Request blocked by the CSRF protection"})


@pytest.fixture
def production(monkeypatch, db):
    monkeypatch.setattr(settings, "production", True)
    monkeypatch.setattr(settings, "public_base_url", SITE)
    monkeypatch.setattr(settings, "allow_signup", False)
    return TestClient(create_app(), base_url=SITE, headers={"X-Requested-With": "GastroScheduler", "Origin": SITE})


@pytest.mark.parametrize("path, status_code, cache", [
    ("/auth/config", 200, "no-store"), ("/auth/me", 401, "no-store"), ("/nothing", 404, "no-store"), ("/health", 200, "no-store"),
    ("/branch/x", 401, "no-store"), ("/assets/nothing.js", 404, "no-cache"),
])
def test_headers(browser, path, status_code, cache):
    response = browser.get(path)
    assert response.status_code == status_code
    assert response.headers["content-security-policy"] == CSP
    assert response.headers["cache-control"] == cache
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert "strict-transport-security" not in response.headers


def test_documentation_in_development(browser):
    for path in ("/docs", "/redoc"):
        response = browser.get(path)
        assert response.status_code == 200
        assert "https://cdn.jsdelivr.net" in response.headers["content-security-policy"]
    assert browser.get("/openapi.json").headers["content-security-policy"] == CSP


def test_production(production, owner):  # noqa: F811
    for path in ("/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"):
        assert production.get(path).status_code == 404
    assert production.get("/auth/config").json() == {"signup_enabled": False, "email_verification": False, "support_email": None, "push_key": None, "links": {}}
    assert production.get("/health").headers["strict-transport-security"].startswith("max-age=")

    response = log_in(production)
    cookie = response.headers["set-cookie"]
    assert cookie.startswith("__Host-gs_session=")
    assert all(part in cookie for part in ("; HttpOnly", "; Path=/", "; SameSite=lax", "; Secure")) and "Domain" not in cookie
    assert production.get("/auth/me").status_code == 200
    # The name used in development, which another subdomain could set, does not count
    assert TestClient(production.app, base_url=SITE, cookies={"gs_session": production.cookies["__Host-gs_session"]}).get("/auth/me").status_code == 401

    for origin in ("https://evil.example.com", "http://turnos.example.com", "https://turnos.example.com:444", "null", ""):
        response = production.post("/auth/logout", headers={"Origin": origin})
        assert (response.status_code, response.json()) == BLOCKED, origin
    assert "__Host-gs_session" in production.post("/auth/logout").headers["set-cookie"]


def test_other_hosts_in_production(production):
    for host, status_code in (("turnos.example.com", 200), ("localhost:8000", 200), ("127.0.0.1", 200), ("evil.example.com", 400), ("turnos.example.com.evil.com", 400)):
        response = production.get("/health", headers={"Host": host})
        assert response.status_code == status_code, host
        assert response.headers["content-security-policy"] == CSP


@pytest.mark.parametrize("headers, allowed", [
    ({"X-Requested-With": "GastroScheduler"}, True),
    ({"X-Requested-With": "GastroScheduler", "Origin": "http://testserver"}, True),
    ({}, False),
    ({"Origin": "http://testserver"}, False),
    ({"X-Requested-With": "XMLHttpRequest"}, False),
    ({"X-Requested-With": "GastroScheduler", "Origin": "http://evil.example.com"}, False),
    ({"X-Requested-With": "GastroScheduler", "Origin": "http://testserver:81"}, False),
    ({"X-Requested-With": "GastroScheduler", "Origin": "null"}, False),
    ({"Authorization": "Basic abc"}, False),
])
def test_csrf(owner, headers, allowed):  # noqa: F811
    session = client_of(owner).headers["Authorization"].removeprefix("Bearer ")
    for method, url in (("POST", "/branch/"), ("PUT", "/company/1"), ("PATCH", "/branch/1"), ("DELETE", "/branch/1"), ("POST", "/auth/login"), ("POST", "/auth/signup"), ("POST", "/auth/logout")):
        client = TestClient(app, cookies={"gs_session": session})
        response = client.request(method, url, json={}, headers=headers)
        assert ((response.status_code, response.json()) == BLOCKED) is not allowed if response.content else allowed, (method, url)
    assert TestClient(app, cookies={"gs_session": session}).get("/auth/me").status_code == (200 if not allowed else 401)


def test_large_bodies(browser, owner):  # noqa: F811
    log_in(browser)
    def chunks():
        for _ in range(MAX_BODY_BYTES // 1000 + 2):
            yield b"x" * 1000
    for content in (b"x" * (MAX_BODY_BYTES + 1), chunks()):
        response = browser.post("/branch/", content=content, headers={"Content-Type": "application/json"})
        assert response.status_code == 413
        assert response.headers["content-security-policy"] == CSP
    assert browser.post("/auth/token", content=chunks(), headers={"Content-Type": "application/x-www-form-urlencoded"}).status_code == 413


def test_unexpected_errors_do_not_tell_anything(browser, monkeypatch, caplog):
    def fail():
        raise RuntimeError("private detail")
        yield
    monkeypatch.setitem(app.dependency_overrides, get_db, fail)
    response = browser.get("/health")
    assert (response.status_code, response.json()) == (500, {"error": "Internal server error"})
    assert response.headers["content-security-policy"] == CSP
    assert "private detail" in caplog.text


def test_health_without_a_database(browser, monkeypatch):
    class Down:
        def execute(self, _):
            raise OperationalError("SELECT 1", {}, Exception("connection refused"))
    monkeypatch.setitem(app.dependency_overrides, get_db, Down)
    response = browser.get("/health")
    assert response.status_code == 503
    assert "refused" not in response.text


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(web, "ROOT", tmp_path)
    return tmp_path

def test_interface(folder):
    (folder / "web" / "assets").mkdir(parents=True)
    (folder / "web" / "index.html").write_text("<!DOCTYPE html>")
    (folder / "web" / "private.txt").write_text("private")
    (folder / "web" / "assets" / "app.js").write_text("export {}")
    (folder / "web" / "assets" / "app.webmanifest").write_text("{}")
    browser = TestClient(create_app())

    for path, content_type in (("/", "text/html"), ("/assets/app.js", "text/javascript"), ("/assets/app.webmanifest", "application/manifest+json")):
        response = browser.get(path)
        assert response.status_code == 200
        assert response.headers["content-type"].startswith(content_type)
        assert response.headers["cache-control"] == "no-cache"
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["content-security-policy"] == CSP
        assert browser.get(path, headers={"If-None-Match": response.headers["etag"]}).status_code == 304
    for path in ("/assets/../private.txt", "/assets/%2e%2e/private.txt", "/assets/..%5cprivate.txt", "/private.txt", "/assets/", "/assets/nul", "/assets/a%00b"):
        assert browser.get(path).status_code == 404, path


def test_files_are_kept_until_the_version_changes(folder):
    (folder / "web" / "assets" / "js" / "views").mkdir(parents=True)
    (folder / "web" / "index.html").write_text('<head><link href="/assets/a.css"></head><script type="module" src="/assets/js/main.js"></script>')
    (folder / "web" / "assets" / "js" / "main.js").write_text('import "./views/week.js"')
    (folder / "web" / "assets" / "js" / "theme.js").write_text("")  # it is not a module
    (folder / "web" / "assets" / "js" / "views" / "week.js").write_text("export {}")
    browser = TestClient(create_app())

    def links():
        page = browser.get("/")
        assert page.headers["cache-control"] == "no-cache" and 'rel="modulepreload"' in page.text and "theme.js" not in page.text
        return re.findall(r'(?:href|src)="([^"]+)"', page.text), page.headers["etag"]
    addresses, etag = links()
    base = addresses[0].removesuffix("a.css")
    assert re.fullmatch(r"/assets/v-[0-9a-f]{12}/", base)
    assert addresses == [base + name for name in ("a.css", "js/main.js", "js/views/week.js", "js/main.js")]

    kept = browser.get(base + "js/views/week.js")
    assert (kept.status_code, kept.headers["cache-control"]) == (200, "public, max-age=31536000, immutable")
    assert kept.headers["content-security-policy"] == CSP
    # What does not exist, or belongs to another version, is not kept
    assert (browser.get(base + "js/nothing.js").status_code, browser.get(base + "js/nothing.js").headers["cache-control"]) == (404, "no-cache")
    assert browser.get("/assets/v-0123456789ab/js/main.js").headers["cache-control"] == "no-cache"
    assert browser.get(base + "../index.html").status_code == 404

    (folder / "web" / "assets" / "js" / "views" / "week.js").write_text("export const changed = true")
    assert browser.get("/", headers={"If-None-Match": etag}).status_code == 200
    changed, _ = links()
    assert changed[0] != addresses[0]
    assert browser.get(base + "js/main.js").headers["cache-control"] == "no-cache"
    assert browser.get(changed[1]).headers["cache-control"].endswith("immutable")


def test_the_first_scripts_go_inside_the_page(browser):
    """And nothing else that is written in the page can run: the browser only accepts those hashes."""
    page = browser.get("/")
    inside = re.findall(r"<script(?: data-[^>]*)?>(.+?)</script>", page.text, re.S)
    hashes = [f"'sha256-{b64encode(hashlib.sha256(code.encode()).digest()).decode()}'" for code in inside]
    assert len(inside) == 2 and page.text.count("<script") == 3  # the other one is the module
    assert page.headers["content-security-policy"] == CSP.replace("script-src 'self'", " ".join(["script-src 'self'", *hashes]))
    assert browser.get("/", headers={"If-None-Match": page.headers["etag"]}).headers["content-security-policy"] == page.headers["content-security-policy"]


def test_the_page_announces_what_each_kind_of_account_needs(browser):
    page = browser.get("/").text
    core = {address.split("/js/")[1] for address in re.findall(r'rel="modulepreload" href="([^"]+)"', page)}
    sides = {name: set(re.search(rf' data-{name}="([^"]+)"', page)[1].split()) for name in ("managers", "employees")}
    assert {"start.js", "main.js", "views/auth.js"} <= core
    assert "views/week.js" in sides["managers"] and "views/portal.js" in sides["employees"]
    assert not core & (sides["managers"] | sides["employees"])
    assert not {f"views/{name}.js" for name in ("time", "planner", "team", "account", "portal-clock")} & core  # nor by mistake, from another one
    assert "views/week.js" not in sides["employees"] and "views/portal.js" not in sides["managers"]
    base = re.search(r' data-folder="([^"]+)"', page)[1]
    for name in core | sides["managers"] | sides["employees"]:
        assert browser.get(base + name).headers["cache-control"].endswith("immutable"), name


def test_in_production_the_page_is_written_once(folder, monkeypatch):
    (folder / "web" / "assets" / "js").mkdir(parents=True)
    (folder / "web" / "index.html").write_text("<head></head>one")
    monkeypatch.setattr(settings, "production", True)
    monkeypatch.setattr(settings, "public_base_url", SITE)
    browser = TestClient(create_app(), base_url=SITE)
    (folder / "web" / "index.html").write_text("<head></head>another")
    assert browser.get("/").text.endswith("one")


def test_the_api_works_without_the_interface(folder):
    browser = TestClient(create_app())
    assert browser.get("/").status_code == 404
    assert browser.get("/assets/app.js").status_code == 404
    assert browser.get("/health").status_code == 200


def test_errors_of_other_kinds_have_the_same_format(browser):
    assert browser.get("/nothing").json() == {"error": "Not Found"}
    assert browser.delete("/health").json() == {"error": "Method Not Allowed"}
    response = browser.post("/auth/login", content="{", headers={"Content-Type": "application/json"})
    assert response.status_code == 422 and response.json()["detail"][0]["type"] == "json_invalid"
