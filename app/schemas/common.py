"""Types shared by the schemas and the path and query parameters."""
import re
from datetime import time
from typing import Annotated, Literal
from zoneinfo import available_timezones

from fastapi import Path, Query
from pydantic import AfterValidator, EmailStr, Field, StringConstraints
from pydantic_core import PydanticCustomError

MAX_INT = 2**31 - 1  # what an INTEGER column can hold


def _printable(text: str) -> str:
    _encodable(text)
    if any(ord(char) < 32 and char not in "\n\r\t" for char in text):
        raise PydanticCustomError("control_characters", "Control characters are not allowed")
    return text


def _encodable(text: str) -> str:
    """JSON allows half of a surrogate pair ("\\ud800"), which is not text and cannot be saved or hashed."""
    try:
        text.encode()
    except UnicodeEncodeError:
        raise PydanticCustomError("control_characters", "Control characters are not allowed") from None
    return text


def _single_line(text: str) -> str:
    # splitlines also knows the ones of Unicode, which would break the subject of an email
    if "\t" in text or len(text.splitlines()) > 1 or text != text.rstrip("\n\r\x85\u2028\u2029"):
        raise PydanticCustomError("control_characters", "Control characters are not allowed")
    return _printable(text)


# One picture: a symbol with its variations, several joined into one, or a flag.
_PICTURE = "[\u203c-\u2bff\u3030\u303d\u3297\u3299\U0001f000-\U0001faff]\ufe0f?[\U0001f3fb-\U0001f3ff]?\ufe0f?"
_EMOJI = re.compile(f"(?:[\U0001f1e6-\U0001f1ff]{{2}}|{_PICTURE}(?:\u200d{_PICTURE})*)")


def _emoji(text: str) -> str:
    if not _EMOJI.fullmatch(text):
        raise PydanticCustomError("emoji", "It must be a single emoji")
    return text


def _whole_local_minutes(value: time) -> time:
    if value.tzinfo or value.second or value.microsecond:
        raise PydanticCustomError("local_minutes", "Times must be local, in hours and whole minutes")
    return value


def _time_zone(name: str) -> str:
    if name not in available_timezones():
        raise PydanticCustomError("time_zone", "It must be a time zone such as Europe/Berlin")
    return name


def _not_obvious(password: str) -> str:
    """Length is what matters, but not if it is the same few characters over and over."""
    if len(set(password.lower())) < 5 or password.lower() in OBVIOUS:
        raise PydanticCustomError("password_obvious", "The password is too easy to guess")
    return password

OBVIOUS = {
    "123456789012", "1234567890123", "123456789123", "1234567890abc", "password1234", "password12345", "passwordpassword", "contraseña123",
    "contraseña1234", "contrasena123", "contrasena1234", "qwertyuiop12", "qwertyuiop123", "qwertyuiopasdf", "abcdefghijkl", "abcdef123456",
    "iloveyou1234", "administrador", "administrator", "gastroscheduler", "restaurante123", "passwort1234", "passwort12345", "hallo1234567",
}


def _fits_in_bcrypt(password: str) -> str:
    if len(password.encode()) > 72:
        raise PydanticCustomError("password_too_long", "The password cannot be longer than 72 bytes")
    return password


Id = Annotated[int, Field(ge=0, le=MAX_INT)]
PathId = Annotated[int, Path(ge=0, le=MAX_INT)]
Skip = Annotated[int, Query(ge=0, le=MAX_INT)]
Limit = Annotated[int, Query(ge=1, le=500)]

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120), AfterValidator(_single_line)]
Address = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=255), AfterValidator(_single_line)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500), AfterValidator(_printable)]
Emoji = Annotated[str, StringConstraints(strip_whitespace=True, max_length=20), AfterValidator(_emoji)]
ClockTime = Annotated[time, AfterValidator(_whole_local_minutes)]
Intensity = Annotated[int, Field(ge=0, le=1000)]

Email = Annotated[EmailStr, AfterValidator(str.lower)]
Text = Annotated[str, AfterValidator(_encodable)]
# What someone logs in with: an email, or the user name of an employee who has none.
LoginName = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=320), AfterValidator(_encodable)]
Language = Literal["es", "en", "de", "tr", "it"]
TimeZone = Annotated[str, AfterValidator(_time_zone)]
Currency = Literal["EUR", "ARS", "CHF", "CLP", "COP", "GBP", "MXN", "PEN", "USD", "UYU"]
NewPassword = Annotated[str, Field(min_length=12), AfterValidator(_encodable), AfterValidator(_fits_in_bcrypt), AfterValidator(_not_obvious)]
