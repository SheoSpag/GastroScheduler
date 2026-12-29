"""All the configuration, read once from the environment and checked before anything starts."""
import os
from dataclasses import dataclass
from ipaddress import ip_network
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

ROOT = Path(__file__).resolve().parent.parent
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

    @property
    def mail_enabled(self) -> bool:
        """Without a mail provider nobody could verify their address, so it is not required."""
        return bool(self.maileroo_api_key and self.sender_email)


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

    def minutes(name, default):
        text = value(name, str(default))
        if not text.isdecimal() or not 1 <= int(text) <= 60 * 24 * 365:
            problems.append(f"{name} must be a number of minutes greater than zero")
            return default
        return int(text)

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

    signup = value("ALLOW_SIGNUP", "false" if production else "true").lower()
    if signup not in ("true", "false"):
        problems.append("ALLOW_SIGNUP must be true or false")

    secret_key = value("SECRET_KEY")
    if not secret_key:
        problems.append("SECRET_KEY is missing")
    elif production and len(secret_key) < 32:
        problems.append("SECRET_KEY must have at least 32 characters in production")
    elif production and (len(set(secret_key)) < 8 or any(word in secret_key.lower() for word in PLACEHOLDERS)):
        problems.append("SECRET_KEY must be a random value in production")

    api_key, sender = value("MAILEROO_API_KEY"), value("SENDER_EMAIL")
    if production and bool(api_key) != bool(sender):
        problems.append("MAILEROO_API_KEY and SENDER_EMAIL must be set together")

    proxies = []
    for text in filter(None, (item.strip() for item in value("TRUSTED_PROXIES").split(","))):
        try:
            proxies.append(ip_network(text, strict=False))
        except ValueError:
            problems.append("TRUSTED_PROXIES must be a comma-separated list of IP addresses or networks")

    settings = Settings(
        production=production,
        public_base_url=origin_of(base_url),
        allow_signup=signup == "true",
        secret_key=secret_key,
        database_url=_database_url(env, value, problems),
        session_minutes=minutes("SESSION_MINUTES", 12 * 60),
        email_verification_minutes=minutes("EMAIL_VERIFICATION_TOKEN_EXPIRE_MINUTES", 24 * 60),
        maileroo_api_key=api_key,
        sender_email=sender,
        trusted_proxies=tuple(proxies),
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
