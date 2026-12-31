"""All the configuration, read once from the environment and checked before anything starts."""
import os
import re
from dataclasses import dataclass
from ipaddress import ip_network
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

ROOT = Path(__file__).resolve().parent.parent
ASSISTANT_MODELS = ("claude-sonnet-5-6", "claude-haiku-5-5")  # the first one by default. Their prices are in services/assistant.py
PUSH_KEY = re.compile(r"[A-Za-z0-9_-]{43}")  # 32 bytes
PLACEHOLDERS = ("changeme", "change-me", "change_me", "replace", "placeholder", "example", "secret", "password", "your-", "your_")


class ConfigError(Exception):
    pass


@dataclass
class Settings:
    production: bool
    public_base_url: str
    allow_signup: bool
    secret_key: str
    database_url: URL
    session_minutes: int
    email_verification_minutes: int
    maileroo_api_key: str
    sender_email: str
    trusted_proxies: tuple
    mail_provider: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_security: str = "starttls"
    ops_email: str = ""
    support_email: str = ""
    legal_links: tuple = ()  # (name, address): privacy, imprint and terms
    employee_session_days: int = 30
    trial_days: int = 0
    run_worker: bool = True
    json_logs: bool = False
    anthropic_api_key: str = ""  # without it, the guide is only the questions
    assistant_model: str = "claude-sonnet-5-6"
    assistant_company_limit: int = 500_000  # millionths of a dollar in 30 days
    assistant_total_limit: int = 20_000_000
    vapid_private_key: str = ""  # without it there are no notices on the telephone

    @property
    def mail_enabled(self) -> bool:
        """Without a mail provider nobody could verify their address, so it is not required."""
        ready = {"maileroo": self.maileroo_api_key, "smtp": self.smtp_host, "log": True}
        return bool(self.sender_email and ready.get(self.mail_provider or "maileroo"))


def origin_of(url: str) -> str:
    """scheme://host[:port] as browsers write it, without the default port. Empty if it is not a web address."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return ""
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return ""
    host = f"[{parts.hostname}]" if ":" in parts.hostname else parts.hostname
    default = {"http": 80, "https": 443}[parts.scheme]
    return f"{parts.scheme}://{host}" + (f":{port}" if port and port != default else "")


def load_settings(env) -> Settings:
    """Reports every problem at once. Never includes the values, which may be secret."""
    problems = []

    def value(name, default=""):
        return (env.get(name) or "").strip() or default

    def number(name, default, lowest, highest, what):
        text = value(name, str(default))
        if not text.isdecimal() or not lowest <= int(text) <= highest:
            problems.append(f"{name} must be {what}")
            return default
        return int(text)

    def minutes(name, default):
        return number(name, default, 1, 60 * 24 * 365, "a number of minutes greater than zero")

    def flag(name, default):
        text = value(name, default).lower()
        if text not in ("true", "false"):
            problems.append(f"{name} must be true or false")
        return text == "true"

    app_env = value("APP_ENV", "development")
    if app_env not in ("development", "production"):
        problems.append("APP_ENV must be development or production")
    production = app_env == "production"

    base_url = value("PUBLIC_BASE_URL", "" if production else "http://localhost:8000").rstrip("/")
    bare = base_url.lower()
    if origin_of(base_url) not in (bare, bare.removesuffix(":443"), bare.removesuffix(":80")):
        problems.append("PUBLIC_BASE_URL must be the address of the site, such as https://turnos.example.com, without a path")
    elif production and not bare.startswith("https://"):
        problems.append("PUBLIC_BASE_URL must start with https:// in production")

    signup = flag("ALLOW_SIGNUP", "false" if production else "true")

    secret_key = value("SECRET_KEY")
    if not secret_key:
        problems.append("SECRET_KEY is missing")
    elif production and len(secret_key) < 32:
        problems.append("SECRET_KEY must have at least 32 characters in production")
    elif production and (len(set(secret_key)) < 8 or any(word in secret_key.lower() for word in PLACEHOLDERS)):
        problems.append("SECRET_KEY must be a random value in production")

    api_key, sender = value("MAILEROO_API_KEY"), value("SENDER_EMAIL")
    provider = value("MAIL_PROVIDER").lower()
    host, security = value("SMTP_HOST"), value("SMTP_SECURITY", "starttls").lower()
    if provider not in ("", "maileroo", "smtp", "log"):
        problems.append("MAIL_PROVIDER must be smtp, maileroo or log")
    if security not in ("starttls", "tls", "none"):
        problems.append("SMTP_SECURITY must be starttls, tls or none")
    if production:
        if provider == "log":
            problems.append("MAIL_PROVIDER=log writes the links to the accounts in the log, so it is only for development")
        if provider == "smtp" and not (host and sender):
            problems.append("MAIL_PROVIDER=smtp needs SMTP_HOST and SENDER_EMAIL")
        if provider in ("", "maileroo") and (bool(api_key) != bool(sender) or (provider and not api_key)):
            problems.append("MAILEROO_API_KEY and SENDER_EMAIL must be set together")
        if signup and not sender:
            # Otherwise anyone could take the address of another person.
            problems.append("ALLOW_SIGNUP=true needs a mail provider in production, to check whose each address is")

    proxies = []
    for text in filter(None, (item.strip() for item in value("TRUSTED_PROXIES").split(","))):
        try:
            proxies.append(ip_network(text, strict=False))
        except ValueError:
            problems.append("TRUSTED_PROXIES must be a comma-separated list of IP addresses or networks")

    def dollars(name, default):
        text = value(name, default)
        try:
            amount = float(text)
        except ValueError:
            amount = -1
        if not 0 <= amount <= 10_000:  # false for "nan" too
            problems.append(f"{name} must be a number of dollars, such as {default}")
            return 0
        return round(amount * 1_000_000)

    model = value("ASSISTANT_MODEL", ASSISTANT_MODELS[0])
    if model not in ASSISTANT_MODELS:
        problems.append(f"ASSISTANT_MODEL must be one of {', '.join(ASSISTANT_MODELS)}")

    support = value("SUPPORT_EMAIL")
    if support and ("@" not in support or any(char.isspace() for char in support)):
        problems.append("SUPPORT_EMAIL must be an email address")
    links = []
    for name in ("privacy", "imprint", "terms"):
        address = value(f"{name.upper()}_URL")
        if address and not address.lower().startswith("https://"):
            problems.append(f"{name.upper()}_URL must start with https://")
        elif address:
            links.append((name, address))

    push_key = value("VAPID_PRIVATE_KEY")
    if push_key and not PUSH_KEY.fullmatch(push_key):
        problems.append("VAPID_PRIVATE_KEY must be the one that `python -m app.cli push-key` writes")

    settings = Settings(
        production=production,
        public_base_url=origin_of(base_url),
        allow_signup=signup,
        secret_key=secret_key,
        database_url=_database_url(env, value, problems),
        session_minutes=minutes("SESSION_MINUTES", 12 * 60),
        email_verification_minutes=minutes("EMAIL_VERIFICATION_TOKEN_EXPIRE_MINUTES", 24 * 60),
        maileroo_api_key=api_key,
        sender_email=sender,
        trusted_proxies=tuple(proxies),
        mail_provider=provider,
        smtp_host=host,
        smtp_port=number("SMTP_PORT", 465 if security == "tls" else 587, 1, 65535, "a port"),
        smtp_user=value("SMTP_USER"),
        smtp_password=env.get("SMTP_PASSWORD") or "",
        smtp_security=security,
        ops_email=value("OPS_EMAIL"),
        support_email=support,
        legal_links=tuple(links),
        employee_session_days=number("EMPLOYEE_SESSION_DAYS", 30, 1, 365, "a number of days"),
        trial_days=number("TRIAL_DAYS", 0, 0, 365, "a number of days, or 0 without a trial"),
        run_worker=flag("RUN_WORKER", "true"),
        json_logs=flag("JSON_LOGS", "true" if production else "false"),
        anthropic_api_key=value("ANTHROPIC_API_KEY"),
        assistant_model=model,
        assistant_company_limit=dollars("ASSISTANT_COMPANY_LIMIT_USD", "0.50"),
        assistant_total_limit=dollars("ASSISTANT_TOTAL_LIMIT_USD", "20"),
        vapid_private_key=push_key,
    )
    if problems:
        raise ConfigError("Invalid configuration: " + "; ".join(problems))
    return settings


def _database_url(env, value, problems):
    text = value("DATABASE_URL")
    if text:
        try:
            # Some hosting services still give the old name of the scheme.
            return make_url("postgresql://" + text.removeprefix("postgres://") if text.startswith("postgres://") else text)
        except (ArgumentError, ValueError):
            problems.append("DATABASE_URL is not valid")
            return None

    missing = [name for name in ("DB_USER", "DB_PASSWORD", "DB_NAME") if not value(name)]
    if missing:
        problems.append(f"DATABASE_URL or {', '.join(missing)} is missing")
    port = value("DB_PORT", "5432")
    if not port.isdecimal():
        problems.append("DB_PORT must be a number")
        return None
    # The password is taken as it is: spaces around it are part of it.
    return URL.create(
        "postgresql", username=value("DB_USER"), password=env.get("DB_PASSWORD"),
        host=value("DB_HOST", "127.0.0.1"), port=int(port), database=value("DB_NAME"),
    )


load_dotenv(ROOT / ".env")  # variables that are already set win
settings = load_settings(os.environ)
