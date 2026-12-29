"""Types shared by the schemas and the path and query parameters."""
from datetime import time
from typing import Annotated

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
    if any(char in text for char in "\n\r\t"):
        raise PydanticCustomError("control_characters", "Control characters are not allowed")
    return _printable(text)


def _whole_local_minutes(value: time) -> time:
    if value.tzinfo or value.second or value.microsecond:
        raise PydanticCustomError("local_minutes", "Times must be local, in hours and whole minutes")
    return value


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
ClockTime = Annotated[time, AfterValidator(_whole_local_minutes)]
Intensity = Annotated[int, Field(ge=0, le=1000)]

Email = Annotated[EmailStr, AfterValidator(str.lower)]
Text = Annotated[str, AfterValidator(_encodable)]
NewPassword = Annotated[str, Field(min_length=12), AfterValidator(_encodable), AfterValidator(_fits_in_bcrypt)]
