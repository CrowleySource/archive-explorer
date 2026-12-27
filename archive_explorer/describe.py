"""Suggest an archival description (ISAD(G)) for a document.

Every suggestion is only a proposal and says where it comes from, so the archivist can check it
against the page. The program never writes a summary of its own: it reports what it found.
"""
import re

LEVELS = ("fonds", "series", "file", "item")

# Field: (number of the ISAD(G) rule, is it one of the six essential elements)
FIELDS = {
    "reference_code": ("3.1.1", True),
    "title": ("3.1.2", True),
    "date": ("3.1.3", True),
    "level": ("3.1.4", True),
    "extent": ("3.1.5", True),
    "creator": ("3.2.1", True),
    "scope": ("3.3.1", False),
    "access": ("3.4.1", False),
    "language": ("3.4.3", False),
    "notes": ("3.6.1", False),
}
FONDS_FIELDS = FIELDS | {"repository": ("", False), "history": ("3.2.2", False)}

# The first pattern that is found decides, so the most specific types come first.
TYPES = {name: re.compile(pattern, re.IGNORECASE | re.MULTILINE) for name, pattern in {
    "telegramma": r"^telegramma\b|\bstop\b.*\bstop\b",
    "verbale": r"\bverbale\b|\b(?:adunanza|seduta|assemblea) (?:del|ordinaria|straordinaria|dei soci)\b",
    "registro": r"^.{0,30}\b(?:registro|elenco|ruolo) (?:de[lig]|general)",
    "ricevuta": r"^(?:ricevuta|quietanza|fattura)\b|\bricevo da|\btotale (?:lire|franchi)|\bresta da pagare\b",
    "certificato": r"\b(?:si certifica|si attesta|si dichiara|attesta che|certifica che|estratto dell'atto|"
                   r"fu battezzat[oa]|ufficiale dello stato civile|certificato di)\b",
    "avviso": r"^(?:avviso|manifesto|notificazione|orario)\b|\bsi (?:avverte|avvisa|rende noto)\b|\bè vietato\b",
    "lettera": r"^(?:car[oaie]|gentil|egregi|stimat|pregiat|illustr|reverend|spett|carissim|dilett|amat)",
}.items()}
SERIES = {"lettera": "Corrispondenza", "telegramma": "Corrispondenza", "verbale": "Verbali",
          "registro": "Registri", "ricevuta": "Contabilità", "certificato": "Certificati",
          "avviso": "Avvisi", "documento": "Altri documenti"}

DATE = re.compile(r"\d{4}(?:-(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|[12]\d|3[01]))?)?")


def suggestion(value, reason, start=None, end=None):
    """A proposed value, why it is proposed, and the part of the text that supports it."""
    return {"value": value, "reason": reason, "start": start, "end": end}


def find_type(text):
    for name, pattern in TYPES.items():
        match = pattern.search(text)
        if match:
            return suggestion(name, "words", *match.span())
    return suggestion("documento", "none")


def find_date(text, mentions):
    """The date on which the document was written, not every date that it talks about."""
    dates = [m for m in mentions if m["label"] == "DATE"]
    if not dates:
        return None

    def rank(m):
        line_start = text.rfind("\n", 0, m["start"]) + 1
        line_end = (text + "\n").index("\n", m["end"])
        before, after = text[line_start:m["start"]], text[m["end"]:line_end]
        alone = len(before.split()) <= 5 and len(after.split()) <= 2
        if alone and re.search(r"^$|, *(?:li |lì |addì )?$|^[A-Z ]+$", before):
            return 0, "dateline"        # "Trapani, 4 aprile 1912"
        if re.search(r"(?:\bdel(?: giorno)?|\baddì|\bdì|\bgiorno) $", before, re.IGNORECASE) and m["start"] < 400:
            return 1, "formula"         # "Verbale della seduta del ..."
        if re.search(r"\banno $", before, re.IGNORECASE):
            return 2, "heading"         # "Registro degli operai, anno 1881"
        return 3, "first date"

    best = min(dates, key=lambda m: (rank(m)[0], m["start"]))
    return suggestion(best["value"], rank(best)[1], best["start"], best["end"])


def is_greeted(text, mention):
    """True for "Caro Pietro,": the line before the name starts with a greeting."""
    line = text[text.rfind("\n", 0, mention["start"]) + 1:mention["start"]]
    return bool(TYPES["lettera"].match(line))


def find_creator(text, mentions):
    """The institution in the letterhead, or else the person who signed."""
    names = [m for m in mentions if m["label"] in ("PER", "ORG")]
    heading_end = len("\n".join(text.split("\n")[:2]))
    for m in names:
        if m["label"] == "ORG" and m["end"] <= heading_end:
            return suggestion(m["entity"], "letterhead", m["start"], m["end"])
    last_lines = len(text) - len("\n".join(text.rstrip().split("\n")[-2:]))
    signed = [m for m in names if m["label"] == "PER" and m["start"] >= last_lines and not is_greeted(text, m)]
    if signed:
        return suggestion(signed[-1]["entity"], "signature", signed[-1]["start"], signed[-1]["end"])
    return None


def find_addressee(text, mentions, creator):
    """The person greeted at the start of a letter: "Caro Pietro," or "Egregio dottor Ricci,"."""
    for m in mentions:
        if m["label"] == "PER" and is_greeted(text, m) and (not creator or m["entity"] != creator["value"]):
            return suggestion(m["entity"], "greeting", m["start"], m["end"])
    return None


def find_title(kind, creator, addressee, date):
    if kind == "documento" and not creator:
        return None
    title = kind.capitalize()
    if creator:
        title += f" di {creator['value']}" if creator["reason"] == "signature" else f", {creator['value']}"
    if kind in ("lettera", "telegramma") and addressee:
        title += (" ad " if addressee["value"][0] == "A" else " a ") + addressee["value"]
    if date:
        title += f", {date['value'][:4]}"
    return suggestion(title, "composed")


def find_scope(mentions):
    """Name the people, places and organisations found: facts that can be checked, not a summary."""
    parts = []
    for label, heading in (("PER", "Persone"), ("ORG", "Enti"), ("LOC", "Luoghi")):
        names = list(dict.fromkeys(m["entity"] for m in mentions if m["label"] == label))
        if names:
            parts.append(f"{heading}: {', '.join(names)}")
    return suggestion(". ".join(parts) + ".", "names found") if parts else None


def describe(document, mentions, fonds_code):
    """Return a suggestion (or None) for each field, and for the type, series and addressee."""
    text = document["text"]
    kind, date = find_type(text), find_date(text, mentions)
    creator = find_creator(text, mentions)
    addressee = find_addressee(text, mentions, creator)
    pages, number = document["pages"], str(document["id"])
    return {
        "type": kind,
        "series": suggestion(SERIES[kind["value"]], "document type"),
        "addressee": addressee,
        "reference_code": suggestion(f"{fonds_code}/{number}" if fonds_code else number, "numbering"),
        "title": find_title(kind["value"], creator, addressee, date),
        "date": date,
        "level": suggestion("item", "one file is one document"),
        "extent": suggestion(f"{pages} pagin{'a' if pages == 1 else 'e'}", "pages in the file") if pages else None,
        "creator": creator,
        "scope": find_scope(mentions),
        "access": None,
        "language": suggestion("ita", "language of the OCR") if pages else None,
        "notes": None,
    }


def check_value(field, value):
    """Return an error code if a value written by the archivist cannot be right, otherwise None."""
    if field == "date":
        parts = value.split("/")
        if len(parts) > 2 or not all(DATE.fullmatch(part) for part in parts):
            return "date_format"
        if len(parts) == 2 and parts[0] > parts[1]:
            return "date_order"
    if field == "level" and value not in LEVELS:
        return "level"
    if field == "language" and not re.fullmatch(r"[a-z]{3}", value):
        return "language"
    return None
