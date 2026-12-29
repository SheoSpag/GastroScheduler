import pytest

from app.config import ConfigError, load_settings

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
    assert load_settings({**PRODUCTION, "ALLOW_SIGNUP": "True"}).allow_signup is True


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
    ({"DB_PASSWORD": ""}, "DB_PASSWORD"),
    ({"DB_PORT": "x"}, "DB_PORT"),
    ({"DATABASE_URL": "nonsense"}, "DATABASE_URL"),
    ({"SESSION_MINUTES": "0"}, "SESSION_MINUTES"),
    ({"TRUSTED_PROXIES": "proxy"}, "TRUSTED_PROXIES"),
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
