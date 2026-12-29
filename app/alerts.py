"""Tells the operator (OPS_EMAIL) when something unexpected fails. Without data about anyone, and at most one of each kind every 15 minutes."""
import logging
from threading import Lock, Thread
from time import monotonic

from app.config import settings
from app.mail.providers import MailError, send

logger = logging.getLogger(__name__)

EVERY = 15 * 60
_last = {}
_lock = Lock()


def alert(kind: str, text: str):
    if not (settings.ops_email and settings.mail_enabled):
        return
    with _lock:
        if monotonic() - _last.get(kind, -EVERY) < EVERY:
            return
        _last[kind] = monotonic()
    Thread(target=_send, args=(f"GastroScheduler: {kind}", text), daemon=True).start()

def _send(subject, text):
    try:
        send(settings.ops_email, subject, text, f"<pre>{text}</pre>")
    except MailError as e:
        logger.error("The alert was not sent: %s", e)
