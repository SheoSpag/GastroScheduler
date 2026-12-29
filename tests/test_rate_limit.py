from ipaddress import ip_network
from threading import Barrier, Thread

import pytest
from starlette.requests import Request

from app.auth.rate_limit import RateLimiter, client_address
from app.config import settings
from app.exceptions.customError import CustomError
from tests.conftest import PASSWORD

OK, WRONG, BLOCKED = 200, 401, 429


@pytest.fixture
def log_in(browser, client, monkeypatch):
    def ask(address, password=PASSWORD, email="owner@example.com", url="/auth/login"):
        monkeypatch.setattr("app.routes.auth_routes.client_address", lambda request: address)
        if url == "/auth/token":
            return browser.post(url, data={"username": email, "password": password})
        return browser.post(url, json={"email": email, "password": password})
    return ask


def test_guessing_from_one_address(log_in):
    assert {log_in("1.1.1.1", "wrong password").status_code for _ in range(9)} == {WRONG}
    assert log_in("1.1.1.1", "wrong password", url="/auth/token").status_code == WRONG
    response = log_in("1.1.1.1")
    assert (response.status_code, response.json()) == (BLOCKED, {"error": "Too many attempts. Try again later"})
    assert 0 < int(response.headers["Retry-After"]) <= 30 * 60
    assert log_in("1.1.1.1", url="/auth/token").status_code == BLOCKED
    # Neither the owner from another place nor another account from there is affected
    assert log_in("2.2.2.2").status_code == OK
    assert log_in("1.1.1.1", email="other@example.com").status_code == WRONG


def test_trying_many_accounts_from_one_address(log_in):
    assert {log_in("1.1.1.1", email=f"user{n}@example.com").status_code for n in range(50)} == {WRONG}
    assert log_in("1.1.1.1").status_code == BLOCKED
    assert log_in("2.2.2.2").status_code == OK


def test_guessing_from_many_addresses(log_in):
    assert log_in("9.9.9.9").status_code == OK
    answers = [log_in(f"1.1.{a}.{b}", "wrong password").status_code for a in range(20) for b in range(6)]
    assert answers == [WRONG] * 100 + [BLOCKED] * 20
    # The place from which they usually log in still works; a new one does not, even with the right password
    assert log_in("9.9.9.9").status_code == OK
    assert log_in("8.8.8.8").status_code == BLOCKED


def test_logging_in_correctly_is_not_limited(log_in):
    assert {log_in("1.1.1.1").status_code for _ in range(60)} == {OK}


def test_other_limits(browser, client):
    signups = [browser.post("/auth/signup", json={"company_name": "X", "email": "owner@example.com", "password": PASSWORD}).status_code for _ in range(21)]
    assert signups == [409] * 20 + [BLOCKED]
    resends = [browser.post("/auth/resend-verification", json={"email": f"user{n}@example.com"}).status_code for n in range(21)]
    assert resends == [202] * 20 + [BLOCKED]


class Clock:
    now = 0.0
    def __call__(self):
        return self.now

def blocked(limiter, *limits):
    try:
        limiter.hit(*limits)
    except CustomError:
        return True
    return False

def test_limits_expire_and_a_blocked_attempt_does_not_count():
    clock = Clock()
    limiter = RateLimiter(clock=clock)
    a, b = ("a", 2, 100), ("b", 3, 100)
    assert [blocked(limiter, a) for _ in range(3)] == [False, False, True]
    assert [blocked(limiter, a, b) for _ in range(5)] == [True] * 5
    assert [blocked(limiter, b) for _ in range(4)] == [False] * 3 + [True]
    clock.now = 100
    assert not blocked(limiter, a)

def test_memory_is_bounded():
    clock = Clock()
    limiter = RateLimiter(max_keys=100, clock=clock)
    for number in range(1000):
        limiter.hit((number, 5, 60))
        limiter.remember(("known", number), 60)
    assert len(limiter._entries) == 100
    clock.now = 60
    limiter.hit(("new", 5, 60))
    assert len(limiter._entries) == 1

def test_simultaneous_attempts_are_all_counted():
    limiter, barrier, passed = RateLimiter(), Barrier(20), []
    def attempt():
        barrier.wait()
        for _ in range(50):
            if not blocked(limiter, ("key", 100, 60)):
                passed.append(1)
    threads = [Thread(target=attempt) for _ in range(20)]
    for thread in threads: thread.start()
    for thread in threads: thread.join()
    assert len(passed) == 100


@pytest.mark.parametrize("peer, forwarded, expected", [
    ("1.2.3.4", ["9.9.9.9"], "1.2.3.4"),  # not through the proxy
    ("10.0.0.1", [], "10.0.0.1"),
    ("10.0.0.1", ["9.9.9.9"], "9.9.9.9"),
    ("10.0.0.1", ["6.6.6.6, 9.9.9.9"], "9.9.9.9"),  # the first one was written by the client
    ("10.0.0.1", ["6.6.6.6", "9.9.9.9, 10.0.0.2"], "9.9.9.9"),
    ("10.0.0.1", ["6.6.6.6, garbage"], "10.0.0.1"),
    ("::ffff:10.0.0.1", ["9.9.9.9"], "9.9.9.9"),
    ("2001:db8:1:2:3::4", [], "2001:db8:1:2::/64"),
    ("::ffff:1.2.3.4", [], "1.2.3.4"),
    ("testclient", ["9.9.9.9"], "testclient"),
])
def test_client_address(monkeypatch, peer, forwarded, expected):
    monkeypatch.setattr(settings, "trusted_proxies", (ip_network("10.0.0.0/8"),))
    headers = [(b"x-forwarded-for", value.encode()) for value in forwarded]
    assert client_address(Request({"type": "http", "headers": headers, "client": (peer, 1)})) == expected
