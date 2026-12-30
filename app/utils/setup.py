"""Usual values for a restaurant, for whoever does not know what to answer. They are always shown as suggested."""
import re
import unicodedata

# name, roles, minimum and maximum of people at once
TEMPLATES = [
    ("Cocina", ["Cocinero", "Ayudante de cocina"], 1, 3),
    ("Salón", ["Mozo"], 1, 4),
    ("Barra", ["Bartender"], 1, 2),
    ("Caja", ["Cajero"], 1, 1),
    ("Recepción", ["Recepcionista"], 1, 1),
    ("Cafetería", ["Barista"], 1, 2),
    ("Lavado", ["Lavaplatos"], 1, 1),
    ("Envíos", ["Repartidor"], 1, 2),
]
MANAGEMENT = ("Management", ["Encargado de turno"], 1, 1)
USUAL_STAFF = 1, 3
USUAL_HOURS = 11 * 60, 23 * 60

# In the languages of the emojis of web/assets/js/area-style.js
_KINDS = [
    ("Lavado", r"lava|spul|dish|bacha|abwasch"), ("Cocina", r"cocin|kuche|kitchen|cucin|parrill|grill|pizz|horno|plancha|pasteler"),
    ("Salón", r"salon|servic|moz[oa]|camarer|kellner|waiter|\bsala\b|terraz|patio|comedor"), ("Barra", r"barra|\bbar\b|coctel|cocktail|tresen|theke"),
    ("Caja", r"\bcaja|kasse|cashier"), ("Recepción", r"recepc|host|empfang|entrada"), ("Cafetería", r"cafe|kaffee|coffee|barist"), ("Envíos", r"envio|deliver|repart|liefer"),
]


def fold(text: str) -> str:
    """Without accents or capitals, to compare names."""
    return "".join(char for char in unicodedata.normalize("NFD", text.strip()) if not unicodedata.combining(char)).casefold()


def template_for(name: str):
    """The usual roles and people of an area with that name: (roles, minimum, maximum)."""
    kind = next((kind for kind, words in _KINDS if re.search(words, fold(name))), None)
    for known, roles, minimum, maximum in TEMPLATES:
        if known == kind:
            return roles, minimum, maximum
    return [name.strip() or "Puesto"], *USUAL_STAFF
