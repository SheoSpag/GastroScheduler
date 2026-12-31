"""
Limits of attempts, kept in the memory of the process: they start again when it restarts and are
not shared if there are several.

Logging in is limited by address, by account from one address, and by account in total. The last
one is what stops an attack from many addresses, and it does not apply to the addresses from which
the account has already logged in: a stranger cannot lock its owner out.
"""
from ipaddress import ip_address
from math import ceil
from threading import Lock
from time import monotonic

from fastapi import Request, status

from app.config import settings
from app.exceptions.customError import CustomError

HALF_HOUR, HOUR, MONTH = 30 * 60, 60 * 60, 30 * 24 * 60 * 60


class RateLimiter:
    def __init__(self, max_keys: int = 50_000, clock=monotonic):
        self._entries = {}  # key -> [count, when it is forgotten]
        self._lock = Lock()
        self._max_keys = max_keys
        self._clock = clock

    def _find(self, key):
        entry = self._entries.get(key)
        return entry if entry and entry[1] > self._clock() else None

    def _count(self, key, seconds):
        entry = self._find(key)
        if entry:
            entry[0] += 1
            return
        self._entries.pop(key, None)
        if len(self._entries) >= self._max_keys:
            now = self._clock()
            self._entries = {k: e for k, e in self._entries.items() if e[1] > now}
            while len(self._entries) >= self._max_keys:
                del self._entries[next(iter(self._entries))]  # the oldest one
        self._entries[key] = [1, self._clock() + seconds]

    def hit(self, *limits):
        """Counts an attempt in every (key, limit, seconds), or in none if one of them is exhausted."""
        with self._lock:
            waits = [entry[1] - self._clock() for key, limit, _ in limits if (entry := self._find(key)) and entry[0] >= limit]
            if waits:
                raise CustomError(
                    status.HTTP_429_TOO_MANY_REQUESTS, "Too many attempts. Try again later", {"Retry-After": str(max(1, ceil(max(waits))))},
                )
            for key, _, seconds in limits:
                self._count(key, seconds)

    def undo(self, *keys):
        with self._lock:
            for key in keys:
                if (entry := self._find(key)) and entry[0] > 0:
                    entry[0] -= 1

    def remember(self, key, seconds):
        with self._lock:
            self._entries.pop(key, None)
            self._count(key, seconds)

    def forget(self, key):
        with self._lock:
            self._entries.pop(key, None)

    def remembers(self, key) -> bool:
        with self._lock:
            return self._find(key) is not None

    def clear(self):
        with self._lock:
            self._entries.clear()


limiter = RateLimiter()


def client_address(request: Request) -> str:
    """X-Forwarded-For only counts if the request comes from a trusted proxy, read from the last hop backwards."""
    address = request.client.host if request.client else ""
    for hop in reversed(",".join(request.headers.getlist("x-forwarded-for")).split(",")):
        if not _is_trusted(address) or not _parse(hop.strip()):
            break
        address = hop.strip()

    parsed = _parse(address)
    if parsed is None:
        return address
    if parsed.version == 6:
        # One customer usually has a whole /64.
        return str(parsed.ipv4_mapped or f"{ip_address(int(parsed) >> 64 << 64)}/64")
    return str(parsed)


def _parse(text: str):
    try:
        return ip_address(text)
    except ValueError:
        return None


def _is_trusted(address: str) -> bool:
    parsed = _parse(address)
    if parsed is None:
        return False
    parsed = getattr(parsed, "ipv4_mapped", None) or parsed
    return any(parsed in network for network in settings.trusted_proxies)


class LoginAttempt:
    """It is counted before checking the password, so that simultaneous attempts cannot slip through."""

    def __init__(self, address: str, email: str):
        self.address, self.pair, self.account = ("login", address), ("login", address, email), ("login account", email)
        self.familiar = ("familiar", address, email)
        limits = [(self.address, 50, HALF_HOUR), (self.pair, 10, HALF_HOUR)]
        self.counts_for_account = not limiter.remembers(self.familiar)
        if self.counts_for_account:
            limits.append((self.account, 100, HALF_HOUR))
        limiter.hit(*limits)

    def succeeded(self):
        limiter.undo(self.address, *([self.account] if self.counts_for_account else []))
        limiter.forget(self.pair)
        limiter.remember(self.familiar, MONTH)


def limit_signup(address: str):
    limiter.hit((("signup", address), 20, HOUR))


def limit_resend(address: str, email: str, kind: str = "resend", tell: bool = False) -> bool:
    """Whether that address may get another email. Asking too much from one place is an error, but this is only told to its owner."""
    limiter.hit(((kind, address), 20, HOUR))
    try:
        limiter.hit(((kind, email), 3, HOUR))
    except CustomError:
        if tell:
            raise
        return False
    return True


def limit_link(address: str):
    """
    Opening links that arrive by email. They cannot be guessed, but checking them costs time. A whole team may
    accept its invitations from the network of the restaurant, and each one opens two of these.
    """
    limiter.hit((("link", address), 300, HOUR))


def limit_invitation(company_id: int, email: str | None):
    """Creating accounts must not be a way of flooding someone's mailbox, nor of finding out which addresses have one."""
    limits = [(("resend", email), 3, HOUR)] if email and settings.mail_enabled else []
    limiter.hit(*limits, (("invitations", company_id), 120, HOUR))


def limit_announcement(company_id: int):
    """Each one is an email for everyone in the branch."""
    limiter.hit((("announcement", company_id), 20, HOUR))


def limit_covers(company_id: int):
    """Each one tells many people at once, on their telephones."""
    limiter.hit((("covers", company_id), 60, HOUR))


def limit_generation(company_id: int):
    """Planning a week takes the whole processor for up to a minute."""
    limiter.hit((("generate", company_id), 40, HOUR))


def limit_assistant(company_id: int):
    """Somebody who talks does not write faster than this."""
    limiter.hit((("assistant", company_id), 10, 60), (("assistant hour", company_id), 80, HOUR))


def limit_password_change(account_id: int):
    """Returns what to call when the current password was right."""
    key = ("change password", account_id)
    limiter.hit((key, 10, HALF_HOUR))
    return lambda: limiter.forget(key)
