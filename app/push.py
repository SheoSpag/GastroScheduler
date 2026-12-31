"""
Notices that arrive on a telephone or a computer with the application closed. The company of each browser delivers
them (Google, Mozilla, Apple or Microsoft) and none can read them: they are encrypted for that browser (RFC 8291),
and signed so that only this server can write to it (RFC 8292). There is nothing to pay nor to sign up for: it only
needs VAPID_PRIVATE_KEY, which `python -m app.cli push-key` makes. Without it, nobody is offered this.
"""
import json
import os
import re
from base64 import urlsafe_b64decode, urlsafe_b64encode
from functools import lru_cache
from time import time
from urllib.parse import urlsplit

import jwt
import requests
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Account, Push, PushSubscription

# The only places this server writes to: otherwise anybody could make it call any address.
SERVICES = ("fcm.googleapis.com", "updates.push.services.mozilla.com", "web.push.apple.com")
SERVICE_DOMAINS = (".push.apple.com", ".notify.windows.com", ".push.services.mozilla.com")
# Only plain letters up to the first bar: programs do not agree on what "https://one\.two/" means, and only one of them checks it.
_ENDPOINT = re.compile(r"https://([a-z0-9-]+(?:\.[a-z0-9-]+)+)(?::443)?/[!-\[\]-~]*")
MAX_DEVICES = 10
KEEP = 12 * 60 * 60  # seconds that they keep it for a telephone that is off
RECORD = 4096


class Gone(Exception):
    """That browser does not want them any more."""

class PushError(Exception):
    pass


def encode(data: bytes) -> str:
    return urlsafe_b64encode(data).rstrip(b"=").decode()

def decode(text: str) -> bytes:
    return urlsafe_b64decode(text + "=" * (-len(text) % 4))

def is_known_service(endpoint: str) -> bool:
    found = _ENDPOINT.fullmatch(endpoint)
    return bool(found) and (found[1] in SERVICES or found[1].endswith(SERVICE_DOMAINS))

def read_key(text: str):
    """The point of a browser. A ValueError if it is not one."""
    return ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), decode(text))

def _point(key) -> bytes:
    return key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)

def new_private_key() -> str:
    return encode(ec.generate_private_key(ec.SECP256R1()).private_numbers().private_value.to_bytes(32, "big"))

def load_private_key(text: str):
    return ec.derive_private_key(int.from_bytes(decode(text), "big"), ec.SECP256R1())

@lru_cache(maxsize=2)
def _server_key(text: str):
    return load_private_key(text)

def public_key() -> str | None:
    """What a browser needs to accept notices from this server. None if they are not in use."""
    return encode(_point(_server_key(settings.vapid_private_key).public_key())) if settings.vapid_private_key else None


def _derive(secret: bytes, salt: bytes, info: bytes, length: int) -> bytes:
    return HKDF(algorithm=SHA256(), length=length, salt=salt, info=info).derive(secret)

def encrypt(content: bytes, browser_key: str, browser_secret: str, own_key=None, salt: bytes | None = None) -> bytes:
    """RFC 8291, in a single record. The last two are only for the test, which uses the example of the RFC."""
    own_key, salt = own_key or ec.generate_private_key(ec.SECP256R1()), salt or os.urandom(16)
    browser, own_point = read_key(browser_key), _point(own_key.public_key())
    shared = own_key.exchange(ec.ECDH(), browser)
    secret = _derive(shared, decode(browser_secret), b"WebPush: info\0" + _point(browser) + own_point, 32)
    key, nonce = _derive(secret, salt, b"Content-Encoding: aes128gcm\0", 16), _derive(secret, salt, b"Content-Encoding: nonce\0", 12)
    header = salt + RECORD.to_bytes(4, "big") + bytes([len(own_point)]) + own_point
    return header + AESGCM(key).encrypt(nonce, content + b"\x02", None)

def _signature(endpoint: str) -> str:
    parts = urlsplit(endpoint)
    contact = settings.public_base_url if settings.public_base_url.startswith("https://") else "mailto:nobody@example.com"
    claims = {"aud": f"{parts.scheme}://{parts.netloc}", "exp": int(time()) + 60 * 60, "sub": contact}
    return f"vapid t={jwt.encode(claims, _server_key(settings.vapid_private_key), algorithm='ES256')}, k={public_key()}"

def send(endpoint: str, browser_key: str, browser_secret: str, notice: dict):
    if not is_known_service(endpoint):
        raise Gone
    body = encrypt(json.dumps(notice, ensure_ascii=False).encode(), browser_key, browser_secret)
    headers = {"Authorization": _signature(endpoint), "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream", "TTL": str(KEEP), "Urgency": "high"}
    try:
        answer = requests.post(endpoint, data=body, headers=headers, timeout=(5, 10), allow_redirects=False)
    except requests.RequestException as e:
        raise PushError(type(e).__name__) from None
    if answer.status_code in (404, 410):
        raise Gone
    if not answer.ok:
        raise PushError(f"status {answer.status_code}")


def queue_push(db: Session, account: Account, kind: str, **data):
    """As with the emails: it is saved with the change that causes it."""
    if not settings.vapid_private_key:
        return
    for subscription_id, in db.query(PushSubscription.id).filter(PushSubscription.account_id == account.id):
        db.add(Push(kind=kind, data=data, subscription_id=subscription_id))
        db.info["mail"] = True  # the worker sends both

def subscribe(db: Session, account: Account, endpoint: str, browser_key: str, browser_secret: str):
    """A browser belongs to whoever logged in there last."""
    found = db.query(PushSubscription).filter(PushSubscription.endpoint == endpoint).with_for_update().first()
    if not found:
        own = db.query(PushSubscription).filter(PushSubscription.account_id == account.id).order_by(PushSubscription.id).all()
        for old in own[:max(0, len(own) - MAX_DEVICES + 1)]:
            db.delete(old)
        found = PushSubscription(endpoint=endpoint)
        db.add(found)
    elif found.account_id != account.id:
        db.query(Push).filter(Push.subscription_id == found.id).delete(synchronize_session=False)  # those were for somebody else
    found.account_id, found.public_key, found.secret = account.id, browser_key, browser_secret

def unsubscribe(db: Session, account: Account, endpoint: str | None = None):
    """That browser, or all of them."""
    query = db.query(PushSubscription).filter(PushSubscription.account_id == account.id)
    if endpoint:
        query = query.filter(PushSubscription.endpoint == endpoint)
    query.delete(synchronize_session=False)
