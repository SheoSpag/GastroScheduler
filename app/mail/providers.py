"""How an email leaves: SMTP (any provider), Maileroo's API or, for development, only the log."""
import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

import requests

from app.config import settings

logger = logging.getLogger(__name__)

MAIL_API_URL = "https://smtp.maileroo.com/send"
TIMEOUT = 15


class MailError(Exception):
    """Without the address or the text, because it is written in the log."""


def send(to_email: str, subject: str, plain: str, html: str):
    {"smtp": _smtp, "log": _log}.get(settings.mail_provider, _maileroo)(to_email, subject, plain, html)


def _maileroo(to_email, subject, plain, html):
    try:
        response = requests.post(
            MAIL_API_URL,
            headers={"X-API-Key": settings.maileroo_api_key},
            data={"from": settings.sender_email, "to": to_email, "subject": subject, "plain": plain, "html": html},
            timeout=TIMEOUT,
            allow_redirects=False,
        )
    except requests.RequestException as e:
        raise MailError(type(e).__name__) from None
    if response.status_code >= 300:
        raise MailError(f"the mail provider answered {response.status_code}")


def _smtp(to_email, subject, plain, html):
    try:
        message = EmailMessage()
        message["From"], message["To"], message["Subject"] = settings.sender_email, to_email, subject
        message["Date"], message["Message-ID"] = formatdate(), make_msgid(domain=settings.sender_email.rpartition("@")[2].strip(" >"))
        message.set_content(plain)
        message.add_alternative(html, subtype="html")
        if settings.smtp_security == "tls":
            server = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=TIMEOUT, context=ssl.create_default_context())
        else:
            server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=TIMEOUT)
        with server:
            if settings.smtp_security == "starttls":
                server.starttls(context=ssl.create_default_context())
            if settings.smtp_user:
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(message)
    except (smtplib.SMTPException, OSError, ValueError) as e:
        raise MailError(f"{type(e).__name__} {getattr(e, 'smtp_code', '')}".strip()) from None


def _log(to_email, subject, plain, html):
    logger.warning("Email that was not sent (MAIL_PROVIDER=log)\nTo: %s\nSubject: %s\n\n%s", to_email, subject, plain)
