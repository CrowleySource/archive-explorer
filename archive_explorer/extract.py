"""Find people, places, organisations and dates in Italian text.

A language model (spaCy) reads normal sentences well, but not the formulas of archival documents:
"Il Sindaco cav. Conte", "COMUNE DI TRAPANI", or a register with "Colombo Battista".
So rules go first, and the model fills in the rest. Every result says which method found it.
"""
import re
from functools import lru_cache

import spacy

from .dates import find_dates
from .names import (
    GREETING_WORDS,
    GREETINGS,
    HEADINGS,
    ONLY_GREETINGS,
    PLACES,
    TITLE_WORDS,
    is_capitals,
    is_first_name,
    soften_capitals,
    surname_last,
)

MODEL = "it_core_news_md"
LABELS = ("PER", "LOC", "ORG", "DATE")

CAP = r"[A-ZÀ-Ý][\w’']*"                                   # a word with a capital letter
PERSON = rf"(?:[A-Z]\.\s?){{0,2}}{CAP}(?:[ ](?:(?:de|di|la|lo|del|della)[ ])?{CAP}){{0,3}}"
LINK = r"(?:di|del|dello|della|dei|degli|delle|per|e|fra|tra|d[’'](?=[A-ZÀ-Ý])|(?:dell|nell|all)[’'](?=[A-ZÀ-Ý]))"
INSTITUTIONS = (
    "Accademia|Agenzia|Archivio|Arcivescovado|Associazione|Azienda|Banca|Banco|Biblioteca|Brigata|Camera|Cantiere|"
    "Cassa|Circolo|Collegio|Commissariato|Compagnia|Comune|Confraternita|Congregazione|Consiglio|Consolato|"
    "Consorzio|Convento|Cooperativa|Corte|Croce Rossa|Curia|Diocesi|Ditta|Fabbrica|Falegnameria|Federazione|"
    "Filanda|Fondazione|Fonderia|Genio Civile|Ginnasio|Giornale|Impresa|Intendenza|Ispettorato|Istituto|Lega|"
    "Legione|Libreria|Liceo|Manifattura|Ministero|Monastero|Monte di Pietà|Municipio|Museo|Officina|Opera Pia|"
    "Ospedale|Ospizio|Parrocchia|Partito|Prefettura|Pretura|Provincia|Questura|Reggimento|Regno|Scuola|"
    "Segreteria|Seminario|Sindacato|Società|Sottoprefettura|Stamperia|Teatro|Tesoreria|Tipografia|Tribunale|"
    "Ufficio|Unione|Università")

RULES = [  # (method, label, pattern with a group called "name")
    ("institution rule", "ORG",
     rf"\b(?P<name>(?:(?:Regi[oa]|Reale|Nobile|Venerabile|Pi[oa]) )?(?:{INSTITUTIONS})\b"
     rf"(?:[ ]?(?:{LINK}[ ]?)?(?:{CAP}))+)"),
    ("street rule", "LOC", rf"\b(?P<name>(?i:via|piazza|corso|viale|vicolo|contrada) {CAP}(?: {CAP})*)"),
    ("title rule", "PER", rf"\b(?i:{TITLE_WORDS}) (?P<name>{PERSON})"),
    ("greeting rule", "PER", rf"^(?i:{GREETING_WORDS}),? (?P<name>{PERSON})(?=[,.]?$)"),
]
RULES = [(method, label, re.compile(pattern, re.MULTILINE)) for method, label, pattern in RULES]
# "Trapani, 4 aprile 1912": the words at the start of a line, just before a date.
DATELINE = re.compile(rf"(?:^|(?<=\n))(?P<name>{CAP}(?: (?:di |del |d[’'])?{CAP}){{0,3}}),? (?:li |lì |addì )?$")
KNOWN_PLACE = re.compile(rf"\b(?P<name>{'|'.join(map(re.escape, sorted(PLACES, key=len, reverse=True)))})\b")
FIRST_NAME_AND_SURNAME = re.compile(rf"\b(?P<name>{CAP}(?: {CAP})?)")
AFTER_APOSTROPHE = re.compile(rf"(?<=\w)['’]{CAP}")


@lru_cache(maxsize=1)
def nlp():
    return spacy.load(MODEL)


class Mentions:
    """Collects names and refuses those that overlap a name already found."""

    def __init__(self, text, readable):
        self.text, self.readable, self.found = text, readable, []

    def free(self, start, end):
        return all(end <= m["start"] or start >= m["end"] for m in self.found)

    def add(self, label, start, end, method, value=None):
        name = self.readable[start:end]
        while end > start and name[-1] in " ,;:.'’\"":
            name, end = name[:-1], end - 1
        good_start = name[:1].isupper() or method == "street rule"  # "via Cavour"
        if len(name) < 3 or not good_start or re.search(r"\d|\n|\t", name) or not self.free(start, end):
            return
        self.found.append({"text": self.text[start:end], "label": label, "start": start, "end": end,
                           "value": value or " ".join(name.split()), "method": method})


def find_with_rules(mentions):
    """The formulas of letters and official documents."""
    text, readable = mentions.text, mentions.readable
    for method, label, pattern in RULES:
        for match in pattern.finditer(readable):
            mentions.add(label, *match.span("name"), method)
    for day in find_dates(text):
        before = DATELINE.search(readable[:day["start"]])
        if before and ("," in before.group() or is_capitals(text[before.start():before.end()])):
            mentions.add("LOC", *before.span("name"), "dateline rule")


def find_in_tables(mentions):
    """Read the cells of a register: "Colombo Battista" is a person, "Palermo" a place.

    Paragraphs with tabs are tables. The OCR can miss a column, so a name may also be followed by
    other words in the same cell.
    """
    for paragraph in re.finditer(r"(?:.+\n?)+", mentions.readable):
        if "\t" not in paragraph.group():
            continue
        for cell in re.finditer(rf"(?:^|(?<=[\n\t]))(?:\d+\.? )?(?P<name>{CAP}(?: {CAP}){{0,3}})", paragraph.group()):
            name, start = cell["name"], paragraph.start() + cell.start("name")
            words = name.split()
            if GREETINGS.match(name):
                continue
            if len(words) > 1 and (is_first_name(words[0]) or is_first_name(words[-1])):
                mentions.add("PER", start, start + len(name), "table rule", surname_last(name))
            elif name in PLACES:
                mentions.add("LOC", start, start + len(name), "table rule")


def lines_in_capitals(text):
    """Return (start, line) for each line written in CAPITALS."""
    return [(match.start(), match.group()) for match in re.finditer(r"[^\n]+", text) if is_capitals(match.group())]


def find_in_capitals(mentions):
    """In lines written in CAPITALS the model finds nothing useful: use lists of names."""
    for start, line in lines_in_capitals(mentions.text):
        readable = mentions.readable[start:start + len(line)]
        for match in KNOWN_PLACE.finditer(readable):
            if not is_first_name(match["name"]):
                mentions.add("LOC", start + match.start(), start + match.end(), "list of places")
        for match in FIRST_NAME_AND_SURNAME.finditer(readable):
            words = match["name"].split()
            alone = readable.strip(" .") == match["name"]
            if is_first_name(words[0]) and (len(words) > 1 or alone):
                mentions.add("PER", start + match.start(), start + match.end(), "list of first names")


def starts_line(token):
    return token.i == 0 or "\n" in token.nbor(-1).text


def trim_entity(tokens):
    """Remove words that spaCy often adds to a name, or return [] if it is not a name at all."""
    while len(tokens) > 1 and (tokens[0].pos_ in ("VERB", "AUX", "ADP") or not tokens[0].text[0].isupper()):
        tokens = tokens[1:]  # "Tornerò a Genova"
    if len(tokens) > 2 and not is_first_name(tokens[0].text) and is_first_name(tokens[1].text):
        tokens = tokens[1:]  # "Presiede Carlo Bellini"
    if len(tokens) == 1 and (tokens[0].pos_ != "PROPN" or tokens[0].lower_ in HEADINGS):
        return []            # a common word at the start of a sentence, such as "Domani"
    if tokens and starts_line(tokens[0]) and ONLY_GREETINGS.fullmatch(" ".join(t.text for t in tokens)):
        return []            # "Illustre collega Ricci": but in "la riforma di Gentile" it is a surname
    if tokens and tokens[-1].text[0].islower():
        return []            # "Registro delle iscrizioni"
    return tokens


def whole_word(text, end):
    """The model may stop at an apostrophe: move the end of "Riccardo Dell'" to the end of "Dell'Acqua"."""
    rest = AFTER_APOSTROPHE.match(text, end - 1 if text[end - 1] in "'’" else end)
    return rest.end() if rest else end


def find_with_model(mentions):
    """Names found by spaCy, after removing its typical mistakes on this kind of text."""
    readable = mentions.readable
    capitals = [(start, start + len(line)) for start, line in lines_in_capitals(mentions.text)]
    for entity in nlp()(readable).ents:
        if entity.label_ not in LABELS or any(a <= entity.start_char < b for a, b in capitals):
            continue
        # Names never continue on the next line of a letterhead or in the next column.
        for part in re.finditer(r"[^\n\t]+", entity.text):
            start, end = entity.start_char + part.start(), entity.start_char + part.end()
            tokens = trim_entity([t for t in entity if start <= t.idx < end and not t.is_space])
            if not tokens:
                continue
            start, end = max(start, tokens[0].idx), whole_word(readable, end)
            greeting = GREETINGS.match(readable[start:end])
            start += greeting.end() if greeting else 0
            words = readable[start:end].split()
            label = entity.label_
            if words[0] in ("San", "Santa", "Santo", "Sant"):
                label = "LOC"  # in these documents almost always a church or a town
            elif len(words) > 1 and is_first_name(words[0]) and label != "ORG":
                label = "PER"
            mentions.add(label, start, end, "language model")


def extract(text, use_rules=True, use_model=True):
    """Return a list of mentions: text, label, position, normalised value and method.

    The two options are only used by the evaluation, to measure what each part adds.
    """
    readable = soften_capitals(text)
    mentions = Mentions(text, readable)
    mentions.found = find_dates(text)
    if use_rules:
        find_with_rules(mentions)
        find_in_tables(mentions)
        find_in_capitals(mentions)
    if use_model:
        find_with_model(mentions)
    return sorted(mentions.found, key=lambda m: m["start"])
