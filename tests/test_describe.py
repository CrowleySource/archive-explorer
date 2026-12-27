import pytest

from archive_explorer.describe import check_value, find_type

from .conftest import find


@pytest.mark.parametrize(("text", "kind"), [
    ("Trapani, 4 aprile 1912\n\nCaro Pietro,\nciao.", "lettera"),
    ("TELEGRAMMA\nMILANO 8/5/1898", "telegramma"),
    ("ARRIVO GIOVEDÌ STOP PREPARATE LA CAMERA STOP", "telegramma"),
    ("Verbale della seduta del 18 gennaio 1914", "verbale"),
    ("COMUNE DI TRAPANI\nAVVISO\n\nSi avverte la popolazione", "avviso"),
    ("Registro degli operai, anno 1881", "registro"),
    ("RICEVUTA\nRicevo dal signor Bellini", "ricevuta"),
    ("Si certifica che il soldato Pietro Riva", "certificato"),
    ("Una pagina qualunque.", "documento"),
])
def test_type(text, kind):
    assert find_type(text)["value"] == kind


def suggested(archive, doc_id, field):
    return archive.document(doc_id)["description"][field]["value"]


def test_suggestions_for_a_letter(loaded):
    assert suggested(loaded, 1, "title") == "Lettera di Pietro Marchetti ad Antonio Ferrara, 1912"
    assert suggested(loaded, 1, "date") == "1912-03-12"
    assert suggested(loaded, 1, "creator") == "Pietro Marchetti"
    assert suggested(loaded, 1, "addressee") == "Antonio Ferrara"
    assert suggested(loaded, 1, "series") == "Corrispondenza"
    assert suggested(loaded, 1, "access") is None
    assert suggested(loaded, 1, "extent") is None  # a text file has no pages


def test_the_letterhead_is_more_important_than_the_names_below(loaded):
    assert suggested(loaded, 3, "creator") == "Società Operaia di Biserta"
    assert suggested(loaded, 3, "date") == "1921-05-22"
    assert suggested(loaded, 3, "title") == "Verbale, Società Operaia di Biserta, 1921"


@pytest.mark.parametrize(("text", "date"), [
    ("Si certifica che Pietro Riva, nato il 3 marzo 1894, fu ricoverato.\n\nMilano, 20 febbraio 1917", "1917-02-20"),
    ("Verbale della seduta del 14 marzo 1886\n\nSi rilegge il verbale del 1 marzo 1886.", "1886-03-14"),
    ("Registro degli operai, anno 1881\n\nColombo\t12.4.1880", "1881"),
    ("Senza data.", None),
])
def test_the_date_of_the_document_not_the_dates_in_it(archive, text, date):
    archive.add("a.txt", text.encode())
    assert suggested(archive, 1, "date") == date


def test_evidence_points_to_the_text(loaded):
    doc = loaded.document(1)
    s = doc["description"]["creator"]["suggestion"]
    assert doc["text"][s["start"]:s["end"]] == "Pietro Marchetti"


def test_suggestions_follow_corrections(loaded):
    loaded.update_mention(1, find(loaded, 1, "Pietro Marchetti")["id"], entity="Pietro Marchetti senior")
    assert suggested(loaded, 1, "creator") == "Pietro Marchetti senior"


def test_a_confirmed_value_is_kept_and_an_empty_one_goes_back_to_the_suggestion(loaded):
    loaded.set_description(1, {"creator": "  Famiglia Marchetti "})
    field = loaded.document(1)["description"]["creator"]
    assert (field["value"], field["source"]) == ("Famiglia Marchetti", "archivist")
    assert field["suggestion"]["value"] == "Pietro Marchetti"
    loaded.set_description(1, {"creator": ""})
    assert loaded.document(1)["description"]["creator"]["source"] == "machine"


@pytest.mark.parametrize(("field", "value", "problem"), [
    ("date", "1912", None), ("date", "1912-03", None), ("date", "1912-03-12", None), ("date", "1912/1915-02", None),
    ("date", "12 marzo 1912", "date_format"), ("date", "1912-13", "date_format"), ("date", "1912-02-32", "date_format"),
    ("date", "1912/", "date_format"), ("date", "1915/1912", "date_order"), ("date", "1912/1913/1914", "date_format"),
    ("level", "item", None), ("level", "box", "level"), ("language", "ita", None), ("language", "Italian", "language"),
    ("title", "anything = <b>", None)])
def test_values_are_checked(field, value, problem):
    assert check_value(field, value) == problem


def test_a_corrected_type_is_used_by_the_filters(loaded):
    loaded.set_description(1, {"type": "certificato"})
    assert [r["id"] for r in loaded.search(kind="certificato")["results"]] == [1]


def test_two_documents_cannot_have_the_same_code(loaded):
    loaded.set_description(1, {"reference_code": "IT-1/1"})
    loaded.set_description(1, {"reference_code": "IT-1/1"})  # saving again is fine
    with pytest.raises(ValueError, match="already has this reference code"):
        loaded.set_description(2, {"reference_code": "IT-1/1"})


def test_the_fonds(loaded):
    fonds = loaded.fonds()
    assert fonds["date"]["value"] == "1912/1924"
    assert fonds["extent"]["value"] == "3 documenti"
    assert fonds["title"]["value"] is None and fonds["title"]["essential"]
    loaded.set_description(0, {"reference_code": "IT-ABC", "title": "Archivio Marchetti"})
    assert loaded.fonds()["title"]["source"] == "archivist"
    assert suggested(loaded, 2, "reference_code") == "IT-ABC/2"
