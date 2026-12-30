"""
The interface has no build step that could find these mistakes: a file that is not there, or a text without translation.
"""
import re
from pathlib import Path

import pytest

WEB = Path(__file__).parent.parent / "web"
JS = WEB / "assets" / "js"
SCRIPTS = {path: path.read_text(encoding="utf-8") for path in JS.rglob("*.js")}
STRING = r'"((?:[^"\\\n]|\\.)*)"'
TEXTS = {spanish: (english, german) for spanish, english, german in re.findall(rf"^  {STRING}: \[{STRING}, {STRING}\],?", SCRIPTS[JS / "i18n.js"], re.M)}
FOR_EMPLOYEES = [path for path, source in SCRIPTS.items() if re.search(r"import \{[^}]*\bt\b[^}]*\} from", source)]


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


def test_no_text_is_translated_twice():
    keys = re.findall(rf"^  {STRING}: \[", SCRIPTS[JS / "i18n.js"], re.M)
    assert [key for key in TEXTS if keys.count(key) > 1] == []


def test_the_translations_fill_in_the_same_data():
    assert len(TEXTS) > 100
    for spanish, translations in TEXTS.items():
        for text in translations:
            assert text and set(re.findall(r"\{(\w+)\}", text)) == set(re.findall(r"\{(\w+)\}", spanish)), spanish


@pytest.mark.parametrize("path", FOR_EMPLOYEES, ids=lambda path: path.name)
def test_every_text_for_employees_is_translated(path):
    source = SCRIPTS[path]
    asked = set(re.findall(rf"\bt\({STRING}", source))
    asked |= {text for pair in re.findall(rf"\bt\([^()\"]+ \? {STRING} : {STRING}", source) for text in pair}
    if path.name.startswith("portal"):
        # Tables that are translated when they are shown. What starts with a capital is a text, and not a name of the code.
        for table in re.findall(r"^const [A-Z_]+ = ([{\[].+?[}\]]);$", source, re.M | re.S):
            asked |= {text for text in re.findall(STRING, table) if text[:1].isupper()}
    assert asked
    assert not asked - TEXTS.keys()
