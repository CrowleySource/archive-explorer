"""What we know about Italian names: first names, titles, places, capital letters."""
import re
from pathlib import Path

DATA = Path(__file__).parent / "data"


def read_list(file):
    lines = (DATA / file).read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.startswith("#")]


FIRST_NAMES = {name.lower() for line in read_list("first_names.txt") for name in line.split()}
PLACES = read_list("places.txt")

# Words that come before a person's name. The first group is not part of the name.
TITLE_WORDS = (
    r"sig\.?(?:ra|na|ri)?|signor[aei]?|signorina|signorino|dott\.?(?:ssa)?|dr\.?|dottor[ei]?|dottoressa|"
    r"prof\.?(?:ssa)?|professor[ei]?|professoressa|avv\.?|avvocato|ing\.?|ingegner[ei]?|geom\.?|rag\.?|"
    r"cav\.?|cavalier[ei]?|comm\.?|commendatore?|on\.?|onorevole|march\.?|marchesa|barone|baronessa|contessa|"
    r"mons\.?|monsignor[ei]?|don|donna|padre|madre|suor|frate?|reverendo|rev\.?|"
    r"maestr[oa]|zi[oa]|capitano|cap\.|colonnello|col\.|maggiore|magg\.|general[ei]|gen\.|tenente|ten\.|"
    r"sergente|serg\.|caporale|soldato|notaio|sindaco|podestà|console|direttore|direttrice|"
    r"president[ei]|segretari[oa]|parroco|soci[oa]|colleg[oa]|vedova|impiegat[oa]|agente")
TITLES = re.compile(rf"^(?:(?:{TITLE_WORDS})\s+)+", re.IGNORECASE)

# Greetings, and other words the language model takes for a name at the start of a sentence.
GREETING_WORDS = (r"car[oaie]|carissim[oaie]|gentil[ei]|gent\.m[oa]|gentilissim[oa]|egregi[oa]?|stimat[oa]|"
                  r"stimatissim[oa]|pregiatissim[oa]|preg\.m[oa]|illustr[ei]|illustrissim[oa]|spett\.?(?:le)?|"
                  r"spettabile|dilett[oa]|amatissim[oa]|tu[oa]|su[oa]|vostr[oa]|salut[aio]|devotissim[oa]|"
                  r"affezionatissim[oa]|affezionat[oa]|firmat[oa]")
GREETINGS = re.compile(rf"^(?:(?:{GREETING_WORDS})[,\s]+)+", re.IGNORECASE)
ONLY_GREETINGS = re.compile(rf"(?:{GREETING_WORDS})(?:\s+(?:{GREETING_WORDS}))*", re.IGNORECASE)

# Headings of documents that the language model may take for a name.
HEADINGS = {"verbale", "registro", "avviso", "ricevuta", "fattura", "quietanza", "telegramma", "certificato",
            "estratto", "adunanza", "seduta", "assemblea", "manifesto", "oggetto", "totale", "nota", "copia",
            "data", "firma"}

SMALL_WORDS = {"di", "del", "della", "dello", "dei", "degli", "delle", "da", "dal", "dalla", "e", "ed", "in", "a",
               "al", "alla", "per", "con", "su", "il", "lo", "la", "le", "i", "gli", "un", "una", "o", "ore"}


def is_capitals(line):
    letters = [c for c in line if c.isalpha()]
    return len(letters) >= 4 and all(c.isupper() for c in letters)


def soften_capitals(text):
    """Write lines in CAPITALS as normal names, because the language model cannot read them.

    "COMUNE DI TRAPANI" becomes "Comune di Trapani". The length never changes, so positions
    in the result are also positions in the original text.
    """
    lines = []
    for line in text.splitlines(keepends=True):
        if is_capitals(line):
            words = re.split(r"([\w'’]+)", line)  # words are at the odd positions
            for i in range(1, len(words), 2):
                lower, before = words[i].lower(), words[i - 2] if i > 1 else ""
                new = lower
                if lower not in SMALL_WORDS:
                    new = re.sub(r"(^|['’])(\w)", lambda m: m[1] + m[2].upper(), lower)
                    # "Consolato d'Italia", but "Michele D'Angelo"
                    if re.match(r"D['’]", new) and not is_first_name(before):
                        new = "d" + new[1:]
                words[i] = new if len(new) == len(words[i]) else words[i]
            line = "".join(words)
        lines.append(line)
    return "".join(lines)


def clean_name(name):
    """Remove titles, punctuation at the ends and double spaces."""
    name = " ".join(name.split()).strip(" ,;:'\"’")
    return " ".join(TITLES.sub("", name).split()).strip(" ,;:'\"") or name


def is_first_name(word):
    return word.lower().strip(".,") in FIRST_NAMES


def surname_last(name):
    """Registers write "Colombo Battista": return "Battista Colombo"."""
    words = name.split()
    count = len(words) - 1
    while count > 1 and is_first_name(words[count - 1]) and not is_first_name(words[0]):
        count -= 1  # "Colombo Anna Maria"
    if len(words) > 1 and is_first_name(words[-1]):
        return " ".join(words[count:] + words[:count])
    return name
