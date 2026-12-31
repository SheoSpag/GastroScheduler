"""
The interface has no build step that could find these mistakes: a file that is not there, or a text without translation.
"""
import json
import re
from functools import cache
from pathlib import Path
from typing import get_args

import pytest

from app.schemas.common import Language
from app.utils.setup_texts import SCREENS

LANGUAGES = get_args(Language)
WEB = Path(__file__).parent.parent / "web"
JS = WEB / "assets" / "js"
LANG = JS / "lang"
SCRIPTS = {path: path.read_text(encoding="utf-8") for path in JS.rglob("*.js") if path.parent != LANG}
STRING = r'"(?:[^"\\\n]|\\.)*"'
COMMENT = r"/\*.*?\*/|(?<=\s)//[^\n]*"
OTHERS = [code for code in LANGUAGES if code != "es"]
CALL = re.compile(rf"{COMMENT}|(?<![\w.$])(tn?)\(", re.S)
OPEN, CLOSE = "([{", ")]}"


def arguments(source: str, start: int) -> list[str]:
    """What a call receives, from just after its parenthesis."""
    found, depth, since, at = [], 0, start, start
    while True:
        if text := re.compile(rf"{STRING}|`(?:[^`\\]|\\.)*`", re.S).match(source, at):
            at = text.end()
            continue
        letter = source[at]
        if letter == "," and depth == 0 or letter in CLOSE and depth == 0:
            found.append(source[since:at].strip())
            since = at + 1
        if letter in CLOSE:
            if depth == 0:
                return found
            depth -= 1
        elif letter in OPEN:
            depth += 1
        at += 1


@cache
def asked() -> dict[str, str]:
    """Every text that a screen asks for, with the file where it is. A text is always written there, never put together."""
    found = {}
    for path, source in SCRIPTS.items():
        if path.name == "i18n.js":
            continue
        for call in CALL.finditer(source):
            if not call[1]:
                continue
            given = arguments(source, call.end())
            for text in given[:1] if call[1] == "t" else given[1:3]:
                assert re.fullmatch(STRING, text), f"{path.name}: {text[:80]} is not a text"
                found[json.loads(text)] = path.name
    return found


@cache
def translated(code: str) -> dict[str, str]:
    source = (LANG / f"{code}.js").read_text(encoding="utf-8")
    pairs = json.loads(source[source.index("{"):source.rindex("}") + 1].replace(",\n}", "\n}"), object_pairs_hook=lambda pairs: pairs)
    assert len(pairs) == len(dict(pairs)), "a text is there twice"
    return dict(pairs)


def data(text: str) -> list[str]:
    return sorted(set(re.findall(r"\{(\w+)\}", text)))


def test_every_import_exists():
    for path, source in SCRIPTS.items():
        for name in re.findall(r'(?:from|import)\s*\(?"(\.[^"]+)"', source):
            assert (path.parent / name).resolve().is_file(), f"{path.name} imports {name}"


def test_every_asset_of_the_page_exists():
    page = (WEB / "index.html").read_text(encoding="utf-8")
    addresses = re.findall(r'(?:href|src)="(/[^"]+)"', page)
    for path in (WEB / "assets" / "css").glob("*.css"):
        addresses += [name if name.startswith("/") else f"/assets/css/{name}" for name in re.findall(r"""url\(["']?([^)"']+)""", path.read_text(encoding="utf-8")) if not name.startswith("data:")]
    assert len(addresses) > 3
    for address in addresses:
        assert (WEB / address.lstrip("/")).resolve().is_file(), address


def test_the_server_and_the_page_offer_the_same_languages():
    offered = re.search(r"LANGUAGES = \[(.+)\];", SCRIPTS[JS / "i18n.js"])[1]
    assert set(re.findall(r'\["(\w\w)"', offered)) == set(LANGUAGES)
    assert {path.stem for path in LANG.glob("*.js")} == set(OTHERS)


@pytest.mark.parametrize("code", OTHERS)
def test_every_text_is_translated(code):
    assert len(asked()) > 2000
    texts = translated(code)
    assert sorted(asked().keys() - texts.keys()) == []
    assert sorted(texts.keys() - asked().keys()) == [], "nobody asks for these any more"


@pytest.mark.parametrize("code", OTHERS)
def test_the_translations_fill_in_the_same_data(code):
    for spanish, text in translated(code).items():
        assert text.strip(), spanish
        assert not re.search(r"[\r\n\t]|  ", text), spanish
        assert data(text) == data(spanish), spanish
        assert (text[0] == " ", text[-1] == " ") == (spanish[0] == " ", spanish[-1] == " "), spanish


def test_no_text_is_left_out_of_the_translation():
    """What has an accent is Spanish, so it has to go through t(). Of the dates, only Spanish has its own names there."""
    for path, source in SCRIPTS.items():
        if path.name in ("i18n.js", "dates.js"):
            continue
        source = re.sub(COMMENT, "", source, flags=re.S)
        loose = {json.loads(text) for text in re.findall(STRING, source) if re.search("[áéíóúñ¿¡]", text)} - asked().keys()
        assert not loose, path.name


@pytest.mark.parametrize("code", LANGUAGES)
def test_the_assistant_names_the_screens_as_they_are(code):
    for name, text in SCREENS[code].items():
        spanish = SCREENS["es"][name]
        assert spanish in asked()
        assert text == (spanish if code == "es" else translated(code)[spanish])
