"""Find dates in Italian text and turn them into the ISO standard (1912-03-12).

Archives need more than "12 marzo 1912": these rules also read 12.3.1912, 12-III-1912,
8 8bre 1874 (an old way to write October) and dates written in words, as in civil records.
"""
import re
import unicodedata
from datetime import date

MONTHS = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio",
          "agosto", "settembre", "ottobre", "novembre", "dicembre"]
SHORT_MONTHS = {"genn": 1, "gen": 1, "febb": 2, "feb": 2, "mar": 3, "apr": 4, "mag": 5, "giu": 6,
                "lug": 7, "ago": 8, "sett": 9, "set": 9, "ott": 10, "nov": 11, "dic": 12}
# September was the seventh month of the Roman year, so 7bre is September, not July.
OLD_MONTHS = {"7bre": 9, "8bre": 10, "9bre": 11, "xbre": 12, "10bre": 12}
ROMAN = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii"]
FIRST_YEAR, LAST_YEAR = 1500, 2029

ONES = ["", "uno", "due", "tre", "quattro", "cinque", "sei", "sette", "otto", "nove", "dieci",
        "undici", "dodici", "tredici", "quattordici", "quindici", "sedici", "diciassette",
        "diciotto", "diciannove"]
TENS = ["", "", "venti", "trenta", "quaranta", "cinquanta", "sessanta", "settanta", "ottanta", "novanta"]


def spell(number):
    """Write a number in Italian: spell(1882) is "milleottocentottantadue"."""
    if number >= 1000:
        thousands = "mille" if number < 2000 else ONES[number // 1000] + "mila"
        return thousands + spell(number % 1000)
    if number >= 100:
        hundreds = ONES[number // 100] if number >= 200 else ""
        return hundreds + "cento" + spell(number % 100)
    if number < 20:
        return ONES[number]
    tens, one = TENS[number // 10], number % 10
    return (tens[:-1] if one in (1, 8) else tens) + ONES[one]


def plain(text):
    """Lower case without accents: "Ventitré" becomes "ventitre"."""
    text = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


# Both "milleottocentottanta" and "milleottocentoottanta" are in use.
YEARS = {word: year for year in range(FIRST_YEAR, LAST_YEAR + 1)
         for word in (spell(year), spell(year).replace("centoott", "centott"))}
DAYS = {spell(day): day for day in range(1, 32)} | {"primo": 1}

_month = "|".join(MONTHS + sorted(SHORT_MONTHS, key=len, reverse=True) + list(OLD_MONTHS))
_day = r"(?P<day>\d{1,2})\s?[°ºo.]?"
_digits = r"(?:1[5-9]\d\d|20[0-2]\d)"
_year = rf"(?P<year>{_digits})"
PATTERNS = [re.compile(pattern, re.IGNORECASE) for pattern in (
    rf"\b(?P<day>[a-zìé]+)\s+(?P<month>{'|'.join(MONTHS)})\s+"                       # in words
    r"(?P<year>\d{4}|(?:mille|duemila)\w*(?:\s\w*cento\w*)?(?:\s\w+)?)",
    rf"\b(?:{_day}\s+)?(?P<month>{_month})\.?,?\s+{_year}\b",                        # 12 marzo 1912
    rf"\b(?P<day>\d{{1,2}})\s?[./,-]\s?(?P<month>\d{{1,2}}|[ivx]{{1,4}})\s?[./,-]\s?{_year}\b",  # 12.3.1912
)]
# A number after "lire" is money, not a year.
YEAR_ALONE = re.compile(rf"(?<![\d.,/-])(?<!lire )(?<!franchi )(?<!n\. )\b{_year}\b(?![\d/-]|[.,]\d)", re.IGNORECASE)

YEAR_RANGE = re.compile(rf"\b({_digits})\s?[-–]\s?({_digits})\b")  # 1912-1915


def read_month(text):
    text = text.lower()
    if text in MONTHS:
        return MONTHS.index(text) + 1
    if text in ROMAN:
        return ROMAN.index(text) + 1
    if text.isdigit():
        return int(text)
    return SHORT_MONTHS.get(text) or OLD_MONTHS.get(text)


def read_year(text):
    """Return (year, number of characters used), or (None, 0)."""
    if text.isdigit():
        return int(text), len(text)
    # The pattern may have taken a word too many: "millenovecento venti lire".
    parts = text.split(" ")
    while parts:
        written = plain("".join(parts))
        if written in YEARS:
            return YEARS[written], len(" ".join(parts))
        parts.pop()
    return None, 0


def iso(year, month=None, day=None):
    """Join the parts into an ISO date. Parts that cannot exist are left out."""
    if not month or not 1 <= month <= 12:
        return str(year)
    try:
        return date(year, month, day).isoformat() if day else f"{year}-{month:02d}"
    except ValueError:  # for example 31 February
        return f"{year}-{month:02d}"


def find_dates(text):
    """Return every date with its position, its text and its ISO value."""
    found = []

    def add(start, end, value):
        if all(end <= d["start"] or start >= d["end"] for d in found):
            found.append({"text": text[start:end], "label": "DATE", "start": start, "end": end,
                          "value": value, "method": "date rule"})

    for pattern in PATTERNS:
        for match in pattern.finditer(text):
            year, used = read_year(match["year"])
            if not year:
                continue
            written, start = match["day"], match.start()
            day = None
            if written:
                day = int(written) if written.isdigit() else DAYS.get(plain(written))
                if day is None:  # "nel marzo 1912": the first word is not a day
                    start = match.start("month")
            add(start, match.start("year") + used, iso(year, read_month(match["month"]), day))
    for match in YEAR_RANGE.finditer(text):
        for group in (1, 2):
            add(match.start(group), match.end(group), match[group])
    for match in YEAR_ALONE.finditer(text):
        add(match.start(), match.end(), match["year"])
    return sorted(found, key=lambda d: d["start"])
