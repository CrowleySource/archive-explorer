import pytest

from archive_explorer.dates import DAYS, YEARS, find_dates, spell


@pytest.mark.parametrize(("text", "value"), [
    ("Trapani, 12 marzo 1912", "1912-03-12"),
    ("Dal 1° marzo 1927", "1927-03-01"),
    ("il primo maggio 1901", "1901-05-01"),
    ("nel maggio 1920", "1920-05"),
    ("nel 1934", "1934"),
    ("15 ott. 1888", "1888-10-15"),
    ("9.3.1911", "1911-03-09"),
    ("9.3,1911", "1911-03-09"),                 # a comma read instead of a full stop
    ("MILANO 7/9/1924 ORE 16", "1924-09-07"),
    ("22-XII-1909", "1909-12-22"),
    ("li 8 8bre 1874", "1874-10-08"),           # an old way to write October
    ("3 7bre 1880", "1880-09-03"),
    ("addì quattordici giugno milleottocentottantatré", "1883-06-14"),
    ("nove giugno millenovecento venticinque", "1925-06-09"),
])
def test_a_date_becomes_standard(text, value):
    assert [d["value"] for d in find_dates(text)] == [value]


@pytest.mark.parametrize("text", [
    "lire 1900", "franchi 1500", "n. 1912", "Domani, il 12 marzo", "12 corrente mese", "nel 1200", "tel. 19123456", ""])
def test_not_a_complete_date(text):
    assert find_dates(text) == []


@pytest.mark.parametrize(("text", "value"), [
    ("31 febbraio 1900", "1900-02"), ("12.15.1900", "1900"), ("45 marzo 1900", "1900-03")])
def test_a_day_that_does_not_exist_is_left_out(text, value):
    assert find_dates(text)[0]["value"] == value


def test_a_range_gives_two_years():
    assert [d["value"] for d in find_dates("Registro 1912-1915")] == ["1912", "1915"]


def test_positions_are_exact():
    text = "Seduta del 14 marzo 1886, dopo quella del 2.5.1881."
    assert [text[d["start"]:d["end"]] for d in find_dates(text)] == ["14 marzo 1886", "2.5.1881"]


def test_numbers_in_words():
    assert spell(1882) == "milleottocentottantadue".replace("centott", "centoott")
    assert spell(28) == "ventotto" and spell(31) == "trentuno" and spell(2003) == "duemilatre"
    assert DAYS["ventitre"] == 23
    assert YEARS["milleottocentottanta"] == YEARS["milleottocentoottanta"] == 1880
    assert set(YEARS.values()) == set(range(1500, 2030))
