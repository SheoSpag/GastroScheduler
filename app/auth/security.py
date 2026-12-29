import secrets

import bcrypt

MAX_PASSWORD_BYTES = 72  # bcrypt cannot take more


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()

def verify_password(plain_password: str, hashed_password: str | None) -> bool:
    """Without a hash it takes the same time, so that nobody can tell which emails have an account."""
    password = plain_password.encode()
    if len(password) > MAX_PASSWORD_BYTES:
        return False
    return bcrypt.checkpw(password, (hashed_password or _DUMMY_HASH).encode()) and hashed_password is not None

def temporary_password() -> str:
    return secrets.token_urlsafe(12)

_DUMMY_HASH = hash_password(secrets.token_urlsafe(12))
