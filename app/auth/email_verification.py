import logging
from html import escape

import requests

from app.auth.jwt_auth import create_email_verification_token
from app.config import settings
from app.models.account import Account

logger = logging.getLogger(__name__)

MAIL_API_URL = "https://smtp.maileroo.com/send"


def verification_link(account: Account) -> str:
    # After the #, so the token is never sent to a server or written in its logs.
    return f"{settings.public_base_url}/#/verificar?token={create_email_verification_token(account)}"


def send_verification_email(to_email: str, link: str):
    """It runs after answering. A failure is only logged, without the address or the link: there is a way to ask for another."""
    text = "Hola:\n\nPara verificar tu cuenta de GastroScheduler, abrí este enlace:"
    end = "Si no creaste esta cuenta, ignorá este mensaje."
    try:
        response = requests.post(
            MAIL_API_URL,
            headers={"X-API-Key": settings.maileroo_api_key},
            data={
                "from": settings.sender_email,
                "to": to_email,
                "subject": "Verificá tu cuenta de GastroScheduler",
                "plain": f"{text}\n{link}\n\n{end}",
                "html": f'<p>{escape(text).replace(chr(10), "<br>")}</p><p><a href="{escape(link)}">Verificar mi cuenta</a></p><p>{escape(end)}</p>',
            },
            timeout=10,
            allow_redirects=False,
        )
        if response.status_code >= 300:
            logger.error("The verification email was not sent: the mail provider answered %s", response.status_code)
    except requests.RequestException as e:
        logger.error("The verification email was not sent: %s", type(e).__name__)
