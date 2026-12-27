import pytest

from archive_explorer.search import SearchIndex, analyse, passage, stem

TEXTS = {
    1: "Mi sposo a settembre con Matteo. La cerimonia sarà nella chiesa di Trapani.",
    2: "Il piroscafo salperà da Palermo sabato mattina con due casse di medicine.",
    3: "Molti alunni hanno la febbre. Consiglio di chiudere la scuola per dieci giorni.",
    4: "La scuola serale ha comprato sei lampade e quaranta banchi.",
}


@pytest.fixture(scope="module")
def index():
    index = SearchIndex()
    for doc_id, text in TEXTS.items():
        index.add(doc_id, analyse(text))
    return index


def ids(hits):
    return [hit["id"] for hit in hits]


@pytest.mark.parametrize(("query", "answer"), [
    ("matrimonio", 1), ("una nave in partenza", 2), ("malattia degli scolari", 3), ("lampade", 4)])
def test_the_right_document_is_first(index, query, answer):
    assert ids(index.search(query))[0] == answer


def test_exact_words_find_other_forms_but_not_other_words(index):
    assert set(ids(index.search("scuole", mode="words"))) == {3, 4}
    assert index.search("matrimonio", mode="words") == []


def test_a_document_with_more_of_the_words_is_first(index):
    assert ids(index.search("banchi della scuola", mode="words"))[0] == 4


def test_a_typing_mistake_is_corrected(index):
    assert ids(index.search("piroscafoo", mode="words")) == [2]


def test_the_result_is_explained(index):
    match = index.search("matrimonio")[0]["matches"]
    assert {"query": "matrimonio", "found": "sposo", "exact": False} in match


def test_filters_limit_the_answers(index):
    assert ids(index.search("scuola", allowed={4})) == [4]
    assert index.search("scuola", allowed=set()) == []


@pytest.mark.parametrize("query", ["", "   ", "?!", "xyzzy qwrtpsdfg", "il la di"])
def test_questions_without_an_answer(index, query):
    for mode in ("meaning", "words"):
        assert isinstance(index.search(query, mode=mode), list)
    assert index.search("xyzzy qwrtpsdfg") == []


def test_adding_and_removing_is_the_same_as_building_again(index):
    changed = SearchIndex()
    changed.add(9, analyse("Un testo che sarà tolto: chiesa, scuola, nave."))
    for doc_id, text in TEXTS.items():
        changed.add(doc_id, analyse("una prima versione della chiesa"))
        changed.add(doc_id, analyse(text))
    changed.search("nave")
    changed.remove(9)
    changed.remove(12345)  # not there: nothing happens
    for query in ("matrimonio in chiesa", "scuola", "nave"):
        for mode in ("meaning", "words"):
            assert index.search(query, mode=mode) == changed.search(query, mode=mode)


def test_an_empty_index_and_an_empty_document():
    index = SearchIndex()
    assert index.search("nave") == []
    index.add(1, analyse("..."))
    assert index.search("nave") == []
    index.add(2, analyse("Una nave."))
    assert ids(index.search("nave")) == [2]


def test_stem():
    assert stem("Alunni") == stem("alunno")


def test_passage_shows_the_matching_words():
    text = "Prima frase lunga e senza interesse. " * 8 + "Qui la nave parte dal porto. " + "Altro testo. " * 20
    pieces = passage(text, [{"found": "nave", "exact": True}])
    assert ["nave", True] in pieces
    assert pieces[0] == ["… ", False] and pieces[-1] == [" …", False]
    assert sum(len(piece) for piece, _ in pieces) < 200
    assert "".join(piece for piece, _ in pieces).startswith("… Qui la nave")


def test_passage_without_matches_is_the_beginning():
    assert passage("Caro Pietro,\nciao.", []) == [["Caro Pietro, ciao.", False]]
    assert passage("", []) == []
