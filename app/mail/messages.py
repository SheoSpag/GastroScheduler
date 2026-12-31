"""
Every email and every notice for a telephone. They are made when they are sent, from the account and a few data, so
that no link that gives access to an account is ever saved. Each one is in the language of whoever gets it.
"""
from datetime import date, datetime, timedelta
from html import escape

from app.auth.jwt_auth import INVITATION_DAYS, RESET_MINUTES, create_change_email_token, create_email_verification_token, create_invitation_token, create_reset_token
from app.config import settings
from app.mail.texts import HELLO, TEXTS
from app.models import Account

# These go out even if the account has not verified its address or does not want notifications.
ABOUT_THE_ACCOUNT = ("verify_email", "reset_password", "invitation", "change_email", "email_changed", "access_removed", "password_changed")

def link_for(kind: str, account: Account, data: dict) -> str:
    # After the #, so the token is never sent to a server or written in its logs.
    pages = {
        "verify_email": lambda: f"verificar?token={create_email_verification_token(account)}",
        "reset_password": lambda: f"nueva-clave?token={create_reset_token(account)}",
        "invitation": lambda: f"invitacion?token={create_invitation_token(account)}",
        "change_email": lambda: f"confirmar-email?token={create_change_email_token(account, data['new_email'])}",
        "request_approved": lambda: "mis-pedidos", "request_rejected": lambda: "mis-pedidos",
        "announcement": lambda: "mis-avisos", "cover_asked": lambda: "mis-turnos", "cover_confirmed": lambda: "mis-turnos", "cover_answered": lambda: "semana", "time_changed": lambda: "mis-horas",
    }
    return f"{settings.public_base_url}/#/{pages.get(kind, lambda: '')()}"


def _write(kind: str, account: Account, data: dict):
    """(language, subject, text, button)."""
    wanted = data.get("language", account.language)
    language = wanted if wanted in TEXTS[kind] else "es"

    def day(value):
        parsed = date.fromisoformat(value[:10])
        return f"{parsed.day}.{parsed.month}." if language == "de" else f"{parsed.day}.{parsed.month:02}" if language == "tr" else f"{parsed.day}/{parsed.month}"

    values = {name: _harmless(data.get(name, "")) for name in ("title", "area", "name")}
    values |= {"company": _harmless(account.company.name), "minutes": RESET_MINUTES, "days": INVITATION_DAYS}
    if "week_start" in data:
        first = date.fromisoformat(data["week_start"])
        data = {**data, "first": first.isoformat(), "last": (first + timedelta(days=6)).isoformat()}
    values |= {name: day(data[name]) for name in ("first", "last") if name in data}
    values["days_changed"] = ", ".join(day(value) for value in data.get("dates", []))
    if "start" in data:
        values |= {"day": day(data["start"]), "from_time": f"{datetime.fromisoformat(data['start']):%H:%M}", "to_time": f"{datetime.fromisoformat(data['end']):%H:%M}"}
    elif "date" in data:
        values["day"] = day(data["date"])
    subject, text, button = TEXTS[kind][language]
    return language, subject.format(**values), text.format(**values), button


def render(kind: str, account: Account, data: dict):
    """(subject, plain text, HTML)."""
    language, subject, text, button = _write(kind, account, data)
    hello, link = HELLO[language], link_for(kind, account, data)
    first, _, rest = text.partition("\n\n")
    plain = "\n\n".join(filter(None, (hello, first, button and link, rest))) + "\n"
    html = "".join((
        f"<p>{escape(hello)}</p><p>{escape(first)}</p>",
        f'<p><a href="{escape(link)}">{escape(button)}</a></p>' if button else "",
        f"<p>{escape(rest)}</p>" if rest else "",
    ))
    return subject, plain, html


def render_notice(kind: str, account: Account, data: dict) -> dict:
    """What a telephone shows. It may be on its locked screen, for anybody to read."""
    language, subject, text, _ = _write(kind, account, data)
    link = link_for(kind, account, data).removeprefix(settings.public_base_url)
    return {"title": subject, "body": text.partition("\n\n")[0], "url": link, "lang": language, "tag": f"{kind}-{data.get('cover_id', '')}"}


def _harmless(name: str) -> str:
    """Names are chosen by customers: mail programs would turn an address inside one into a link."""
    return " ".join(name.replace("://", " ").replace("www.", "www ").split())[:120]
