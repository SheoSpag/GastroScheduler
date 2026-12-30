import pytest

from app.config import ASSISTANT_MODELS, ConfigError, load_settings
from services.assistant import PRICES

KEY = "9f2c4b7e1a6d8053c4e7f1b2a9d60357"
DB = {"DB_USER": "u", "DB_PASSWORD": "p", "DB_NAME": "n"}
PRODUCTION = {"APP_ENV": "production", "PUBLIC_BASE_URL": "https://turnos.example.com", "SECRET_KEY": KEY, **DB}


def problem(**env):
    with pytest.raises(ConfigError) as error:
        load_settings(env)
    assert not env.get("SECRET_KEY") or env["SECRET_KEY"] not in str(error.value)
    return str(error.value)


def test_development_defaults():
    settings = load_settings({"SECRET_KEY": "x", **DB})
    assert (settings.production, settings.allow_signup, settings.mail_enabled) == (False, True, False)
    assert settings.session_minutes == 12 * 60
    assert settings.public_base_url == "http://localhost:8000"


def test_production_defaults():
    settings = load_settings({**PRODUCTION, "PUBLIC_BASE_URL": "https://Turnos.Example.com:443/"})
    assert (settings.production, settings.allow_signup) == (True, False)
    assert settings.public_base_url == "https://turnos.example.com"
    mail = {"MAIL_PROVIDER": "smtp", "SMTP_HOST": "mail.example.com", "SENDER_EMAIL": "no-reply@example.com"}
    settings = load_settings({**PRODUCTION, **mail, "ALLOW_SIGNUP": "True"})
    assert (settings.allow_signup, settings.mail_enabled, settings.smtp_port) == (True, True, 587)
    assert load_settings({**PRODUCTION, **mail, "SMTP_SECURITY": "tls"}).smtp_port == 465


@pytest.mark.parametrize("env, name", [
    ({"SECRET_KEY": ""}, "SECRET_KEY"),
    ({"SECRET_KEY": KEY[:31]}, "SECRET_KEY"),
    ({"SECRET_KEY": "a" * 40}, "SECRET_KEY"),
    ({"SECRET_KEY": "change-me-please-9f2c4b7e1a6d8053c4e7"}, "SECRET_KEY"),
    ({"PUBLIC_BASE_URL": ""}, "PUBLIC_BASE_URL"),
    ({"PUBLIC_BASE_URL": "http://turnos.example.com"}, "PUBLIC_BASE_URL"),
    ({"PUBLIC_BASE_URL": "https://turnos.example.com/app"}, "PUBLIC_BASE_URL"),
    ({"PUBLIC_BASE_URL": "https://a@turnos.example.com"}, "PUBLIC_BASE_URL"),
    ({"PUBLIC_BASE_URL": "turnos.example.com"}, "PUBLIC_BASE_URL"),
    ({"APP_ENV": "prod"}, "APP_ENV"),
    ({"ALLOW_SIGNUP": "yes"}, "ALLOW_SIGNUP"),
    ({"MAILEROO_API_KEY": "key"}, "SENDER_EMAIL"),
    ({"ALLOW_SIGNUP": "true"}, "mail provider"),
    ({"MAIL_PROVIDER": "log", "SENDER_EMAIL": "a@b.com"}, "MAIL_PROVIDER"),
    ({"MAIL_PROVIDER": "smtp", "SENDER_EMAIL": "a@b.com"}, "SMTP_HOST"),
    ({"MAIL_PROVIDER": "maileroo"}, "MAILEROO_API_KEY"),
    ({"MAIL_PROVIDER": "pigeon"}, "MAIL_PROVIDER"),
    ({"SMTP_SECURITY": "maybe"}, "SMTP_SECURITY"),
    ({"SMTP_PORT": "0"}, "SMTP_PORT"),
    ({"TRIAL_DAYS": "many"}, "TRIAL_DAYS"),
    ({"DB_PASSWORD": ""}, "DB_PASSWORD"),
    ({"DB_PORT": "x"}, "DB_PORT"),
    ({"DATABASE_URL": "nonsense"}, "DATABASE_URL"),
    ({"SESSION_MINUTES": "0"}, "SESSION_MINUTES"),
    ({"TRUSTED_PROXIES": "proxy"}, "TRUSTED_PROXIES"),
    ({"ASSISTANT_MODEL": "another-one"}, "ASSISTANT_MODEL"),
    ({"ASSISTANT_COMPANY_LIMIT_USD": "nan"}, "ASSISTANT_COMPANY_LIMIT_USD"),
    ({"ASSISTANT_TOTAL_LIMIT_USD": "-1"}, "ASSISTANT_TOTAL_LIMIT_USD"),
])
def test_production_does_not_start(env, name):
    assert name in problem(**{**PRODUCTION, **env})


def test_every_problem_is_reported_at_once():
    message = problem(APP_ENV="production")
    assert all(name in message for name in ("SECRET_KEY", "PUBLIC_BASE_URL", "DB_USER"))


def test_database_address():
    url = load_settings({"SECRET_KEY": "x", **DB, "DB_PASSWORD": "p@ss/w:rd %40#"}).database_url
    assert url.password == "p@ss/w:rd %40#"
    assert "p%40ss%2Fw%3Ard" in url.render_as_string(hide_password=False)
    url = load_settings({"SECRET_KEY": "x", **DB, "DATABASE_URL": "postgres://a:b%40@host/other?sslmode=require"}).database_url
    assert (url.drivername, url.password, url.database, dict(url.query)) == ("postgresql", "b@", "other", {"sslmode": "require"})


def test_support_and_legal_links():
    assert load_settings({"SECRET_KEY": "x", **DB}).legal_links == ()
    settings = load_settings({**PRODUCTION, "SUPPORT_EMAIL": "ayuda@example.com", "PRIVACY_URL": "https://example.com/privacidad", "IMPRINT_URL": "https://example.com/aviso"})
    assert settings.support_email == "ayuda@example.com"
    assert dict(settings.legal_links) == {"privacy": "https://example.com/privacidad", "imprint": "https://example.com/aviso"}
    # They end up in links of the page
    assert "PRIVACY_URL" in problem(**{**PRODUCTION, "PRIVACY_URL": "javascript:alert(1)"})
    assert "SUPPORT_EMAIL" in problem(**{**PRODUCTION, "SUPPORT_EMAIL": "ayuda"})


def test_the_assistant():
    settings = load_settings(PRODUCTION)
    assert (settings.anthropic_api_key, settings.assistant_model) == ("", "claude-sonnet-5-6")
    assert (settings.assistant_company_limit, settings.assistant_total_limit) == (500_000, 20_000_000)
    assert load_settings({**PRODUCTION, "ASSISTANT_COMPANY_LIMIT_USD": "0"}).assistant_company_limit == 0
    # What each answer costs has to be known, or the limits would be worth nothing
    assert set(ASSISTANT_MODELS) == set(PRICES)


def test_empty_values_are_the_defaults():
    """This is how docker compose passes what is not set."""
    names = ("MAIL_PROVIDER", "SMTP_HOST", "SMTP_PORT", "SMTP_SECURITY", "OPS_EMAIL", "SUPPORT_EMAIL", "PRIVACY_URL", "TERMS_URL", "ANTHROPIC_API_KEY", "ASSISTANT_MODEL", "ASSISTANT_COMPANY_LIMIT_USD")
    assert load_settings({**PRODUCTION, **dict.fromkeys(names, "")}) == load_settings(PRODUCTION)
