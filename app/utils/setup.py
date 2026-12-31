"""Usual values for a restaurant, for whoever does not know what to answer. They are always shown as suggested."""
import re
import unicodedata

# The areas of every language, in this order, with the minimum and maximum of people at once
_STAFF = {"kitchen": (1, 3), "floor": (1, 4), "bar": (1, 2), "till": (1, 1), "reception": (1, 1), "coffee": (1, 2), "dishes": (1, 1), "delivery": (1, 2)}
_NAMES = {
    "es": [("Cocina", ["Cocinero", "Ayudante de cocina"]), ("Salón", ["Mozo"]), ("Barra", ["Bartender"]), ("Caja", ["Cajero"]), ("Recepción", ["Recepcionista"]), ("Cafetería", ["Barista"]), ("Lavado", ["Lavaplatos"]), ("Envíos", ["Repartidor"])],
    "de": [("Küche", ["Koch", "Küchenhilfe"]), ("Service", ["Servicekraft"]), ("Bar", ["Barkeeper"]), ("Kasse", ["Kassenkraft"]), ("Empfang", ["Empfangskraft"]), ("Café", ["Barista"]), ("Spülküche", ["Spülkraft"]), ("Lieferung", ["Fahrer"])],
    "en": [("Kitchen", ["Cook", "Kitchen assistant"]), ("Floor", ["Server"]), ("Bar", ["Bartender"]), ("Till", ["Cashier"]), ("Reception", ["Host"]), ("Coffee bar", ["Barista"]), ("Dishwashing", ["Dishwasher"]), ("Delivery", ["Driver"])],
    "tr": [("Mutfak", ["Aşçı", "Mutfak yardımcısı"]), ("Salon", ["Garson"]), ("Bar", ["Barmen"]), ("Kasa", ["Kasiyer"]), ("Resepsiyon", ["Resepsiyonist"]), ("Kafe", ["Barista"]), ("Bulaşıkhane", ["Bulaşıkçı"]), ("Teslimat", ["Kurye"])],
    "it": [("Cucina", ["Cuoco", "Aiuto cuoco"]), ("Sala", ["Cameriere"]), ("Bar", ["Barman"]), ("Cassa", ["Cassiere"]), ("Accoglienza", ["Addetto all'accoglienza"]), ("Caffetteria", ["Barista"]), ("Lavaggio", ["Lavapiatti"]), ("Consegne", ["Fattorino"])],
}
_MANAGEMENT = {"es": ("Management", "Encargado de turno"), "de": ("Management", "Schichtleitung"), "en": ("Management", "Shift lead"), "tr": ("Yönetim", "Vardiya sorumlusu"), "it": ("Management", "Responsabile di turno")}
USUAL_STAFF = 1, 3
USUAL_HOURS = 11 * 60, 23 * 60

# In the languages of the emojis of web/assets/js/area-style.js
_KINDS = [
    ("dishes", r"lava|spul|dish|bacha|abwasch|bulas[iı]k"), ("coffee", r"coffee|kaffeebar"), ("kitchen", r"cocin|kuche|kitchen|cucin|parrill|grill|pizz|horno|plancha|pasteler|mutfak"),
    ("floor", r"salon|servic|moz[oa]|camarer|kellner|waiter|\bsala\b|terraz|patio|comedor|gastraum|\bfloor\b|garson"), ("bar", r"barra|\bbar\b|coctel|cocktail|tresen|theke"),
    ("till", r"\bcaja|kasse|cashier|\btill\b|\bcassa|\bkasa\b"), ("reception", r"recep|host|empfang|entrada|accoglien|resepsiyon"), ("coffee", r"caf[ef]|kaffee|barist|\bkafe\b|kahve"),
    ("delivery", r"envio|deliver|repart|liefer|consegn|teslimat|kurye"),
]


def fold(text: str) -> str:
    """Without accents or capitals, to compare names."""
    return "".join(char for char in unicodedata.normalize("NFD", text.strip()) if not unicodedata.combining(char)).casefold()


def templates(language: str = "es"):
    """[(name, roles, minimum, maximum)], in the language of whoever is asked."""
    return [(name, roles, *staff) for (name, roles), staff in zip(_NAMES[language], _STAFF.values(), strict=True)]

def management(language: str = "es"):
    name, role = _MANAGEMENT[language]
    return name, [role], 1, 1

def template_for(name: str, language: str = "es"):
    """The usual roles and people of an area with that name: (roles, minimum, maximum)."""
    kind = next((kind for kind, words in _KINDS if re.search(words, fold(name))), None)
    if kind:
        return templates(language)[list(_STAFF).index(kind)][1:]
    return [name.strip()], *USUAL_STAFF
