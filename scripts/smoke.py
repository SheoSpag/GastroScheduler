"""
End-to-end check of a running deployment, only with the standard library:

    python scripts/smoke.py https://localhost --insecure                         creates a company, if sign-up is enabled
    python scripts/smoke.py https://localhost --login owner@example.com < file   plans a week as that owner; the file has the password
    python scripts/smoke.py https://turnos.example.com --only-public             changes nothing: for the real one

It uses the browser session (cookie) for everything.
"""
import argparse
import http.cookiejar
import json
import secrets
import ssl
import sys
import urllib.error
import urllib.request
from datetime import date, timedelta

parser = argparse.ArgumentParser()
parser.add_argument("base_url")
parser.add_argument("--insecure", action="store_true", help="accept a self-signed certificate")
parser.add_argument("--login", metavar="EMAIL", help="use this owner; the password is read from the standard input")
parser.add_argument("--only-public", action="store_true", help="only what anyone can see")
args = parser.parse_args()

BASE = args.base_url.rstrip("/")
context = ssl._create_unverified_context() if args.insecure else ssl.create_default_context()


def browser():
    return urllib.request.build_opener(urllib.request.HTTPSHandler(context=context), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def call(session, method, path, body=None, expected=200, headers=None):
    request = urllib.request.Request(BASE + path, method=method, data=None if body is None else json.dumps(body).encode())
    for name, value in {"Content-Type": "application/json", "X-Requested-With": "GastroScheduler", "Origin": BASE, **(headers or {})}.items():
        request.add_header(name, value)
    try:
        response = session.open(request, timeout=120)
    except urllib.error.HTTPError as e:
        response = e
    text = response.read().decode()
    assert response.status == expected, f"{method} {path}: {response.status} instead of {expected}: {text[:500]}"
    return (json.loads(text) if text.startswith(("{", "[")) else text), response.headers


owner, stranger = browser(), browser()
page, headers = call(stranger, "GET", "/")
assert "<html" in page and "script-src 'self'" in headers["Content-Security-Policy"]
health, _ = call(stranger, "GET", "/health")
call(stranger, "GET", "/branch/", expected=401)
if args.only_public:
    call(stranger, "GET", "/openapi.json", expected=404)
    assert BASE.startswith("https") and headers["Strict-Transport-Security"], "Browsers are not told to use only HTTPS"
    assert health["status"] == "ok", "The site works, but emails are not going out"
    print("The site answers and is closed to whoever has no account")
    sys.exit()

if args.login:
    enter, body, expected = "/auth/login", {"email": args.login, "password": sys.stdin.readline().rstrip("\n")}, 200
else:
    enter, expected = "/auth/signup", 201
    body = {"company_name": "Smoke test", "email": f"smoke-{secrets.token_hex(6)}@example.com", "password": secrets.token_urlsafe(16)}
call(owner, "POST", enter, body, expected=403, headers={"Origin": "https://evil.example"})
_, headers = call(owner, "POST", enter, body, expected=expected)
if BASE.startswith("https"):
    cookie = headers["Set-Cookie"]
    assert cookie.startswith("__Host-") and "Secure" in cookie and "HttpOnly" in cookie, "The session cookie is not protected"
me, _ = call(owner, "GET", "/auth/me")

branch, _ = call(owner, "POST", "/branch/", {"address": "Smoke street 1", "company_id": me["company"]["id"]}, expected=201)
area, _ = call(owner, "POST", "/area/", {"name": "Kitchen", "opening_time": "18:00", "closing_time": "02:00", "minimum_staff": 1, "maximum_staff": 2, "branch_id": branch["id"]}, expected=201)
role, _ = call(owner, "POST", "/role/", {"name": "Cook", "area_id": area["id"]}, expected=201)
for name in ("Ana", "Beto", "Caro"):
    employee, _ = call(owner, "POST", "/employee/", {"name": name, "monthly_hours": 160, "hourly_wage": None, "branch_id": branch["id"]}, expected=201)
    call(owner, "POST", f"/employee/{employee['id']}/role/{role['id']}", expected=201)

monday = date.today() + timedelta(days=7 - date.today().weekday())
week, _ = call(owner, "POST", f"/branch/{branch['id']}/schedule/generate", {"week_start": str(monday), "replace_existing": False}, expected=201)
saved, _ = call(owner, "GET", f"/branch/{branch['id']}/shifts?from={monday}&to={monday + timedelta(days=6)}")
assert len(saved) == len(week["shifts"]) >= 7, "The generated shifts were not saved"

draft, _ = call(owner, "GET", f"/branch/{branch['id']}/schedule/{monday}")
call(owner, "POST", f"/branch/{branch['id']}/schedule/{monday}/publish", {"revision": draft["revision"], "accept_issues": False}, expected=201)

call(owner, "POST", "/auth/logout", expected=204)
call(owner, "GET", "/auth/me", expected=401)
print(f"Everything works: {len(saved)} shifts planned and published")
