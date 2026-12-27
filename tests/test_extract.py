import pytest

from archive_explorer.extract import extract
from archive_explorer.names import clean_name, soften_capitals, surname_last


def found(text, label):
    return [m["value"] for m in extract(text) if m["label"] == label]


@pytest.mark.parametrize(("text", "person"), [
    ("Caro Antonio Ferrara,\nti scrivo da Palermo.", "Antonio Ferrara"),
    ("Saluta il signor Bellini da parte nostra.", "Bellini"),
    ("Il Sindaco cav. Arturo Conte", "Arturo Conte"),
    ("Il parroco don Gaspare Ingrassia", "Gaspare Ingrassia"),
    ("Presiede Carlo Bellini.", "Carlo Bellini"),
    ("Il direttore prof. E. Galli", "E. Galli"),
    ("ROSA MARCHETTI TRAPANI\nNAVE PARTITA STOP", "Rosa Marchetti"),
    ("1\tMarchetti Pietro\tTrapani\t9.3.1911", "Pietro Marchetti"),
    ("Ufficiale Michele D'Angelo", "Michele D'Angelo"),
])
def test_people(text, person):
    assert person in found(text, "PER")


@pytest.mark.parametrize(("text", "institution"), [
    ("COMUNE DI TRAPANI\nUfficio dello stato civile", "Comune di Trapani"),
    ("REGIO CONSOLATO D'ITALIA\nAVVISO", "Regio Consolato d'Italia"),
    ("Ho ricevuto dalla Banca di Sicilia la somma", "Banca di Sicilia"),
    ("Spett. Compagnia di Navigazione Tirrenia,", "Compagnia di Navigazione Tirrenia"),
    ("Società Operaia di Mutuo Soccorso\nVerbale", "Società Operaia di Mutuo Soccorso"),
])
def test_institutions(text, institution):
    assert found(text, "ORG") == [institution]


@pytest.mark.parametrize(("text", "place"), [
    ("La Goletta, li 3 9bre 1879", "La Goletta"), ("TUNISI 29/10/1934", "Tunisi"),
    ("Tornerò a Genova con il treno.", "Genova"), ("La casa di via Cavour", "via Cavour")])
def test_places(text, place):
    assert place in found(text, "LOC")


def test_common_nouns_are_not_institutions():
    assert found("La società e la banca sono chiuse, la scuola è aperta.", "ORG") == []


def test_words_at_the_start_of_a_line_are_not_places():
    assert found("Dal 1° marzo 1927 il piroscafo parte.", "LOC") == []
    assert found("Addì quattordici giugno 1883 fu battezzato", "LOC") == []


@pytest.mark.parametrize(("greeting", "name", "label"), [
    ("Illustre collega Ricci,", "Ricci", "PER"),
    ("Illustre signor Bellini,", "Bellini", "PER"),
    ("Spett. Ditta Ferrara,", "Ditta Ferrara", "ORG"),
    ("Spett. Banca di Sicilia,", "Banca di Sicilia", "ORG")])
def test_greetings_are_not_names(greeting, name, label):
    # The date matters: without a line before the greeting the model often makes no mistake.
    mentions = extract(f"Trapani, 4 aprile 1912\n\n{greeting}\nle scrivo per il congresso.")
    assert [(m["value"], m["label"]) for m in mentions if m["label"] != "DATE"] == [("Trapani", "LOC"), (name, label)]


def test_a_surname_that_is_also_a_greeting_is_kept():
    assert found("La riforma di Gentile fu discussa.", "PER") == ["Gentile"]


@pytest.mark.parametrize("name", ["Riccardo Dell'Acqua", "Giulia Dell'Orto", "Anna Dall'Olio"])
def test_names_are_not_cut_at_the_apostrophe(name):
    text = f"Pavia, 10 aprile 1932\n\nIllustre collega Ricci,\nho letto la sua relazione.\n\n{name}"
    assert found(text, "PER") == ["Ricci", name]


def test_an_article_with_an_apostrophe_does_not_join_two_names():
    assert found("Ho visto Roma, l'Italia e l'Africa.", "LOC") == ["Roma", "Italia", "Africa"]


def test_names_do_not_continue_on_the_next_line():
    assert "Parrocchia di San Nicola" in found("Parrocchia di San Nicola\nTrapani", "ORG")


def test_mentions_have_exact_positions_and_never_overlap():
    text = "COMUNE DI TRAPANI\nTrapani, 4 aprile 1912\n\nCaro Pietro,\nsaluta il signor Bellini di via Roma.\n\nRosa"
    mentions = extract(text)
    assert mentions
    assert all(text[m["start"]:m["end"]] == m["text"] for m in mentions)
    assert all(a["end"] <= b["start"] for a, b in zip(mentions, mentions[1:], strict=False))


def test_every_mention_says_which_method_found_it():
    assert {m["method"] for m in extract("Trapani, 4 aprile 1912\n\nCaro Pietro,\nciao.")} == {
        "dateline rule", "date rule", "greeting rule"}


@pytest.mark.parametrize("text", ["COMUNE DI TRAPANI", "Straße À LA GARE", "D'ANGELO E L'ITALIA", "TELEGRAMMA\nciao"])
def test_softening_capitals_never_moves_letters(text):
    soft = soften_capitals(text)
    assert len(soft) == len(text) and soft.lower() == text.lower()


@pytest.mark.parametrize(("name", "expected"), [
    ("Colombo Battista", "Battista Colombo"), ("Riva Anna Maria", "Anna Maria Riva"),
    ("Battista Colombo", "Battista Colombo"), ("Vitale Francesco", "Francesco Vitale"), ("Bellini", "Bellini")])
def test_surname_first(name, expected):
    assert surname_last(name) == expected


@pytest.mark.parametrize(("name", "expected"), [
    ("signor Bellini", "Bellini"), ("Sig.ra  Rosa Marchetti,", "Rosa Marchetti"), ("don Luigi", "Luigi"),
    ("Donatella Rossi", "Donatella Rossi"), ("Padre", "Padre")])
def test_titles_are_removed(name, expected):
    assert clean_name(name) == expected


@pytest.mark.parametrize("text", ["", " ", "\n\n\n", "...", "12", "\t\t", "🙂 👍", "a" * 5000, "ÀÈÌ" * 100, "[(*+?"])
def test_strange_texts_do_not_break_the_extraction(text):
    extract(text)
