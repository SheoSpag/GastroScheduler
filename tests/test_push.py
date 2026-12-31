"""Notices for telephones: that a browser can read them, that this server only writes to who it should, and when they stop."""
import json
import re
from datetime import timedelta

import jwt
import pytest
import requests
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app import push, worker
from app.config import ConfigError, load_settings, settings
from app.mail.texts import HELLO, TEXTS
from app.models import Company, Push, PushSubscription
from app.utils.clock import utcnow
from tests.conftest import add_account, client_of

ENDPOINT = "https://fcm.googleapis.com/fcm/send/abc"


class Browser:
    """What a browser does with what arrives (RFC 8291)."""
    def __init__(self):
        self.key, self.secret = ec.generate_private_key(ec.SECP256R1()), b"0123456789abcdef"
        self.data = {"endpoint": ENDPOINT, "public_key": push.encode(push._point(self.key.public_key())), "secret": push.encode(self.secret)}

    def read(self, body):
        salt, size, length = body[:16], int.from_bytes(body[16:20], "big"), body[20]
        point, content = body[21:21 + length], body[21 + length:]
        shared = self.key.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), point))
        secret = push._derive(shared, self.secret, b"WebPush: info\0" + push._point(self.key.public_key()) + point, 32)
        key, nonce = push._derive(secret, salt, b"Content-Encoding: aes128gcm\0", 16), push._derive(secret, salt, b"Content-Encoding: nonce\0", 12)
        plain = AESGCM(key).decrypt(nonce, content, None)
        assert size == 4096 and plain.endswith(b"\x02")
        return json.loads(plain[:-1])


@pytest.fixture
def posts(monkeypatch):
    """What the server sends to the companies of the browsers, and what they answer."""
    monkeypatch.setattr(settings, "vapid_private_key", push.new_private_key())
    monkeypatch.setattr(worker, "wake", worker.deliver_pending)
    sent = []
    sent_status = {"code": 201}
    def post(url, **options):
        sent.append((url, options))
        response = requests.Response()
        response.status_code = sent_status["code"]
        return response
    monkeypatch.setattr(requests, "post", post)
    post.sent, post.status = sent, sent_status
    return post

@pytest.fixture
def portal(db):
    db.add(Company(name="Bar"))
    db.commit()
    return client_of(add_account(db, "ana@example.com", 1, language="de"))

def queue(db, kind="cover_asked", **data):
    from app.models import Account
    push.queue_push(db, db.query(Account).first(), kind, **{"cover_id": 7, "area": "Küche", "start": "2027-01-04T17:00:00", "end": "2027-01-04T23:00:00", **data})
    db.commit()


def test_the_example_of_the_standard():
    """RFC 8291, appendix A."""
    own = push.load_private_key("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw")
    body = push.encrypt(
        b"When I grow up, I want to be a watermelon", "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4",
        "BTBZMqHH6r4Tts7J_aSIgg", own_key=own, salt=push.decode("DGv6ra1nlYgDCS1FRnbzlw"),
    )
    assert push.encode(body) == (
        "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPT"
        "pK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN"
    )

def test_a_browser_can_read_it_and_knows_who_sends_it(portal, db, posts):
    browser = Browser()
    assert portal.post("/auth/push", json=browser.data).status_code == 204
    queue(db)
    [(url, options)] = posts.sent
    assert browser.read(options["data"]) == {
        "title": "Kannst du am 4.1. einspringen?", "url": "/#/mis-turnos", "lang": "de", "tag": "cover_asked-7",
        "body": "Bei Bar ist eine Schicht zu besetzen: Küche, am 4.1. von 17:00 bis 23:00. Öffne die App und sag, ob du kannst. Ein Ja ist noch keine Bestätigung: Du bekommst Bescheid.",
    }
    token, key = options["headers"]["Authorization"].removeprefix("vapid t=").split(", k=")
    assert key == push.public_key() == portal.get("/auth/config").json()["push_key"]
    claims = jwt.decode(token, push.read_key(key), algorithms=["ES256"], audience="https://fcm.googleapis.com")
    assert claims["exp"] - utcnow().timestamp() < 24 * 60 * 60 * 2 and claims["sub"]
    assert url == ENDPOINT and options["allow_redirects"] is False
    assert db.query(Push).count() == 0

@pytest.mark.parametrize("endpoint", [
    "http://fcm.googleapis.com/x", "https://localhost/x", "https://169.254.169.254/latest", "https://fcm.googleapis.com.evil.com/x", "https://evil.com/fcm.googleapis.com",
    "https://user@fcm.googleapis.com/x", "https://fcm.googleapis.com:8443/x", "https://push.apple.com.evil.com/", "file:///etc/passwd", "https://[::1", "",
    "https://127.0.0.1\\.push.apple.com/x", "https://evil.com\\@web.push.apple.com/x", "https://evil.com%2f.push.apple.com/x", "https://evil.com#.push.apple.com/x",
    "https://evil.com?.push.apple.com/x", "https://evil.com\t.push.apple.com/x", "https://web.push.apple.com /x", "https://web.push.apple.com/x\r\nHost: evil.com", "https://.push.apple.com/x",
    "HTTPS://web.push.apple.com\n/x", "https://web.push.apple.com", "https://web.push.apple.com/a\\b", "https://évil.push.apple.com/x",
])
def test_it_only_writes_to_the_companies_of_the_browsers(portal, posts, endpoint):
    assert portal.post("/auth/push", json={**Browser().data, "endpoint": endpoint}).status_code == 422
    with pytest.raises(push.Gone):
        push.send(endpoint, "", "", {})
    assert posts.sent == []

@pytest.mark.parametrize("endpoint", [
    ENDPOINT, "https://fcm.googleapis.com:443/wp/a:b-c_d%3D", "https://updates.push.services.mozilla.com/wpush/v2/gAAA=", "https://web.push.apple.com/QE~x", "https://wns2-par02p.notify.windows.com/w/?token=BQ%2f%3d&x=1",
])
def test_the_addresses_that_browsers_give(endpoint):
    assert push.is_known_service(endpoint)

def test_what_is_not_a_key(portal, posts):
    for wrong in ({"public_key": "abc"}, {"public_key": "B" * 87}, {"secret": "abc"}):
        assert portal.post("/auth/push", json={**Browser().data, **wrong}).status_code == 422

def test_without_a_key_it_is_not_offered(portal, db):
    assert portal.get("/auth/config").json()["push_key"] is None
    assert portal.post("/auth/push", json=Browser().data).status_code == 409
    queue(db)
    assert db.query(Push).count() == 0

def test_a_browser_that_no_longer_wants_them(portal, db, posts):
    portal.post("/auth/push", json=Browser().data)
    posts.status["code"] = 410
    queue(db)
    db.rollback()
    assert (db.query(PushSubscription).count(), db.query(Push).count()) == (0, 0)

def test_a_failure_is_tried_again_a_few_times(portal, db, posts, caplog):
    portal.post("/auth/push", json=Browser().data)
    posts.status["code"] = 503
    queue(db)
    for _ in range(6):
        db.query(Push).update({"next_attempt_at": utcnow()})
        db.commit()
        worker.deliver_pending()
    assert (len(posts.sent), db.query(Push).count(), db.query(PushSubscription).count()) == (3, 0, 1)
    assert "abc" not in caplog.text and "503" in caplog.text

def test_what_is_old_is_not_sent(portal, db, posts, monkeypatch):
    portal.post("/auth/push", json=Browser().data)
    monkeypatch.setattr(worker, "wake", lambda: None)
    queue(db)
    db.query(Push).update({"created_at": utcnow() - timedelta(hours=7)})
    db.commit()
    worker.deliver_pending()
    assert (posts.sent, db.query(Push).count()) == ([], 0)

def test_a_browser_is_of_whoever_logged_in_last(portal, db, posts):
    other = client_of(add_account(db, "luis@example.com", 1))
    portal.post("/auth/push", json=Browser().data)
    other.post("/auth/push", json=Browser().data)
    assert [row.account_id for row in db.query(PushSubscription)] == [2]
    other.post("/auth/push/remove", json={"endpoint": ENDPOINT})
    db.rollback()
    assert db.query(PushSubscription).count() == 0

def test_no_more_than_ten_and_none_after_logging_out(portal, db, posts):
    for number in range(12):
        portal.post("/auth/push", json={**Browser().data, "endpoint": f"{ENDPOINT}{number}"})
    assert [row.endpoint.removeprefix(ENDPOINT) for row in db.query(PushSubscription).order_by(PushSubscription.id)] == [str(number) for number in range(2, 12)]
    assert "googleapis" not in portal.get("/company/1/export").text
    portal.post("/auth/logout", headers={"X-Requested-With": "GastroScheduler"})
    db.rollback()
    assert db.query(PushSubscription).count() == 0

def test_the_key_of_the_configuration():
    good = {"SECRET_KEY": "x" * 32, "DATABASE_URL": "sqlite:///x"}
    assert load_settings({**good, "VAPID_PRIVATE_KEY": push.new_private_key()}).vapid_private_key
    with pytest.raises(ConfigError, match="VAPID_PRIVATE_KEY"):
        load_settings({**good, "VAPID_PRIVATE_KEY": "abc"})

def test_no_text_is_missing_in_any_language():
    languages = {"es", "en", "de", "tr", "it"}
    assert HELLO.keys() == languages
    for kind, texts in TEXTS.items():
        assert texts.keys() == languages, kind
        fields = [{word for part in text if part for word in re.findall(r"{(\w+)}", part)} for text in texts.values()]
        assert all(found == fields[0] for found in fields), kind
        assert len({text[2] is None for text in texts.values()}) == 1, kind
