"""
The text of every email. They are made when they are sent, from the account and a few data, so that no
link that gives access to an account is ever saved. What an employee gets is in their language.
"""
from datetime import date, timedelta
from html import escape

from app.auth.jwt_auth import INVITATION_DAYS, RESET_MINUTES, create_change_email_token, create_email_verification_token, create_invitation_token, create_reset_token
from app.config import settings
from app.models import Account

# These go out even if the account has not verified its address or does not want notifications.
ABOUT_THE_ACCOUNT = ("verify_email", "reset_password", "invitation", "change_email", "email_changed", "access_removed", "password_changed")

HELLO = {"es": "Hola:", "en": "Hello,", "de": "Hallo,"}

# kind -> language -> (subject, text, button). Spanish is the one that is never missing.
TEXTS = {
    "verify_email": {"es": (
        "Verificá tu cuenta de GastroScheduler",
        "Para verificar tu cuenta de GastroScheduler, abrí este enlace y escribí la contraseña que elegiste.\n\nSi no creaste esta cuenta, ignorá este mensaje.",
        "Verificar mi cuenta",
    ), "en": (
        "Verify your GastroScheduler account",
        "To verify your GastroScheduler account, open this link and enter the password you chose.\n\nIf you did not create this account, ignore this message.",
        "Verify my account",
    ), "de": (
        "Bestätige dein GastroScheduler-Konto",
        "Um dein GastroScheduler-Konto zu bestätigen, öffne diesen Link und gib dein gewähltes Passwort ein.\n\nWenn du dieses Konto nicht erstellt hast, ignoriere diese Nachricht.",
        "Konto bestätigen",
    )},
    "reset_password": {"es": (
        "Elegí una contraseña nueva",
        "Alguien pidió cambiar la contraseña de tu cuenta de GastroScheduler. El enlace sirve una sola vez, durante {minutes} minutos.\n\nSi no fuiste vos, ignorá este mensaje: tu contraseña no cambia.",
        "Elegir una contraseña",
    ), "en": (
        "Choose a new password",
        "Someone asked to change the password of your GastroScheduler account. The link works only once, for {minutes} minutes.\n\nIf it was not you, ignore this message: your password does not change.",
        "Choose a password",
    ), "de": (
        "Wähle ein neues Passwort",
        "Jemand hat angefordert, das Passwort deines GastroScheduler-Kontos zu ändern. Der Link funktioniert nur einmal, {minutes} Minuten lang.\n\nWenn du das nicht warst, ignoriere diese Nachricht: Dein Passwort bleibt gleich.",
        "Passwort wählen",
    )},
    "invitation": {"es": (
        "Tu acceso para ver tus turnos",
        "{company} usa GastroScheduler para organizar los turnos. Abrí este enlace para elegir tu contraseña y ver los tuyos desde el celular. El enlace sirve durante {days} días.\n\nSi no trabajás ahí, ignorá este mensaje.",
        "Ver mis turnos",
    ), "en": (
        "Your access to see your shifts",
        "{company} uses GastroScheduler to plan shifts. Open this link to choose your password and see yours on your phone. The link works for {days} days.\n\nIf you do not work there, ignore this message.",
        "See my shifts",
    ), "de": (
        "Dein Zugang zu deinen Schichten",
        "{company} plant die Schichten mit GastroScheduler. Öffne diesen Link, um dein Passwort zu wählen und deine Schichten auf dem Handy zu sehen. Der Link gilt {days} Tage.\n\nWenn du dort nicht arbeitest, ignoriere diese Nachricht.",
        "Meine Schichten ansehen",
    )},
    "change_email": {"es": (
        "Confirmá tu nueva dirección de email",
        "Para usar esta dirección en tu cuenta de GastroScheduler, abrí este enlace. Sirve durante {minutes} minutos.\n\nSi no lo pediste, ignorá este mensaje.",
        "Confirmar la dirección",
    ), "en": (
        "Confirm your new email address",
        "To use this address for your GastroScheduler account, open this link. It works for {minutes} minutes.\n\nIf you did not ask for it, ignore this message.",
        "Confirm the address",
    ), "de": (
        "Bestätige deine neue E-Mail-Adresse",
        "Um diese Adresse für dein GastroScheduler-Konto zu verwenden, öffne diesen Link. Er gilt {minutes} Minuten.\n\nWenn du das nicht angefordert hast, ignoriere diese Nachricht.",
        "Adresse bestätigen",
    )},
    "email_changed": {"es": (
        "Cambió el email de tu cuenta",
        "La cuenta de GastroScheduler que usaba esta dirección ahora usa otra. Si no fuiste vos, avisale enseguida a quien administra tu empresa.",
        None,
    ), "en": (
        "The email of your account has changed",
        "The GastroScheduler account that used this address now uses another one. If it was not you, tell whoever manages your company at once.",
        None,
    ), "de": (
        "Die E-Mail-Adresse deines Kontos wurde geändert",
        "Das GastroScheduler-Konto mit dieser Adresse verwendet jetzt eine andere. Wenn du das nicht warst, melde dich sofort bei der Verwaltung deines Betriebs.",
        None,
    )},
    "access_removed": {"es": (
        "Ya no tenés acceso a tus turnos",
        "{company} quitó el acceso de esta dirección a GastroScheduler. Si seguís trabajando ahí y no te avisaron, preguntale a tu encargado.",
        None,
    ), "en": (
        "You no longer have access to your shifts",
        "{company} removed the access of this address to GastroScheduler. If you still work there and nobody told you, ask your manager.",
        None,
    ), "de": (
        "Du hast keinen Zugriff mehr auf deine Schichten",
        "{company} hat den Zugriff dieser Adresse auf GastroScheduler entfernt. Wenn du dort noch arbeitest und nichts davon weißt, frag deine Vorgesetzten.",
        None,
    )},
    "password_changed": {"es": (
        "Cambió la contraseña de tu cuenta",
        "La contraseña de tu cuenta de GastroScheduler se cambió y se cerraron todas las sesiones. Si no fuiste vos, pedí una contraseña nueva desde la pantalla de entrada.",
        "Abrir GastroScheduler",
    ), "en": (
        "The password of your account has changed",
        "The password of your GastroScheduler account was changed and every session was closed. If it was not you, ask for a new password on the login page.",
        "Open GastroScheduler",
    ), "de": (
        "Das Passwort deines Kontos wurde geändert",
        "Das Passwort deines GastroScheduler-Kontos wurde geändert und alle Sitzungen wurden beendet. Wenn du das nicht warst, fordere auf der Anmeldeseite ein neues Passwort an.",
        "GastroScheduler öffnen",
    )},
    "schedule_published": {"es": (
        "Tus turnos del {first} al {last}",
        "Ya están tus turnos de la semana del {first} al {last} en {company}.",
        "Ver mis turnos",
    ), "en": (
        "Your shifts from {first} to {last}",
        "Your shifts for the week of {first} to {last} at {company} are ready.",
        "See my shifts",
    ), "de": (
        "Deine Schichten vom {first} bis {last}",
        "Deine Schichten für die Woche vom {first} bis {last} bei {company} sind da.",
        "Meine Schichten ansehen",
    )},
    "schedule_changed": {"es": (
        "Cambiaron tus turnos del {first} al {last}",
        "Hubo cambios en tus turnos de la semana del {first} al {last} en {company}. Días que cambian: {days_changed}.",
        "Ver los cambios",
    ), "en": (
        "Your shifts from {first} to {last} have changed",
        "There are changes in your shifts for the week of {first} to {last} at {company}. Days that change: {days_changed}.",
        "See the changes",
    ), "de": (
        "Deine Schichten vom {first} bis {last} haben sich geändert",
        "Deine Schichten für die Woche vom {first} bis {last} bei {company} haben sich geändert. Betroffene Tage: {days_changed}.",
        "Änderungen ansehen",
    )},
    "request_approved": {"es": (
        "Aprobaron tu pedido de días",
        "{company} aprobó tu pedido del {first} al {last}.", "Ver mis pedidos",
    ), "en": (
        "Your request was approved",
        "{company} approved your request for {first} to {last}.", "See my requests",
    ), "de": (
        "Dein Antrag wurde genehmigt",
        "{company} hat deinen Antrag vom {first} bis {last} genehmigt.", "Meine Anträge ansehen",
    )},
    "request_rejected": {"es": (
        "No aprobaron tu pedido de días",
        "{company} no aprobó tu pedido del {first} al {last}. Entrá para ver la respuesta.", "Ver mis pedidos",
    ), "en": (
        "Your request was not approved",
        "{company} did not approve your request for {first} to {last}. Open it to see the answer.", "See my requests",
    ), "de": (
        "Dein Antrag wurde nicht genehmigt",
        "{company} hat deinen Antrag vom {first} bis {last} nicht genehmigt. Die Antwort siehst du in der App.", "Meine Anträge ansehen",
    )},
    "announcement": {"es": (
        "Hay un aviso para el equipo", "{company} publicó un aviso para el equipo: {title}", "Leer el aviso",
    ), "en": (
        "There is a notice for the team", "{company} has a notice for the team: {title}", "Read the notice",
    ), "de": (
        "Es gibt eine Mitteilung für das Team", "{company} hat eine Mitteilung für das Team: {title}", "Mitteilung lesen",
    )},
}


def link_for(kind: str, account: Account, data: dict) -> str:
    # After the #, so the token is never sent to a server or written in its logs.
    pages = {
        "verify_email": lambda: f"verificar?token={create_email_verification_token(account)}",
        "reset_password": lambda: f"nueva-clave?token={create_reset_token(account)}",
        "invitation": lambda: f"invitacion?token={create_invitation_token(account)}",
        "change_email": lambda: f"confirmar-email?token={create_change_email_token(account, data['new_email'])}",
        "request_approved": lambda: "mis-pedidos", "request_rejected": lambda: "mis-pedidos",
        "announcement": lambda: "mis-avisos",
    }
    return f"{settings.public_base_url}/#/{pages.get(kind, lambda: '')()}"


def render(kind: str, account: Account, data: dict):
    """(subject, plain text, HTML)."""
    wanted = data.get("language", account.language)
    language = wanted if wanted in TEXTS[kind] else "es"
    subject, text, button = TEXTS[kind][language]

    def day(value):
        parsed = date.fromisoformat(value)
        return f"{parsed.day}.{parsed.month}." if language == "de" else f"{parsed.day}/{parsed.month}"

    values = {"company": _harmless(account.company.name), "minutes": RESET_MINUTES, "days": INVITATION_DAYS, "title": _harmless(data.get("title", ""))}
    if "week_start" in data:
        first = date.fromisoformat(data["week_start"])
        data = {**data, "first": first.isoformat(), "last": (first + timedelta(days=6)).isoformat()}
    values |= {name: day(data[name]) for name in ("first", "last") if name in data}
    values["days_changed"] = ", ".join(day(value) for value in data.get("dates", []))

    subject, text = subject.format(**values), text.format(**values)
    hello, link = HELLO[language], link_for(kind, account, data)
    first, _, rest = text.partition("\n\n")
    plain = "\n\n".join(filter(None, (hello, first, button and link, rest))) + "\n"
    html = "".join((
        f"<p>{escape(hello)}</p><p>{escape(first)}</p>",
        f'<p><a href="{escape(link)}">{escape(button)}</a></p>' if button else "",
        f"<p>{escape(rest)}</p>" if rest else "",
    ))
    return subject, plain, html


def _harmless(name: str) -> str:
    """Names are chosen by customers: mail programs would turn an address inside one into a link."""
    return " ".join(name.replace("://", " ").replace("www.", "www ").split())[:120]
