"""What the archivist decides must be kept, whatever the program does afterwards."""
import sqlite3
import threading

import pytest

from archive_explorer.archive import Archive, Duplicate, Invalid, NotFound
from archive_explorer.database import WrongDatabase
from archive_explorer.review import TextChange
from scripts.corpus import read

from .conftest import LETTER, find


@pytest.mark.parametrize(("old", "new", "piece", "expected"), [
    ("Caro Pietro, ciao", "Caro Pietro, ciao", "Pietro", "Pietro"),
    ("Caro Pietro, ciao", "Mio caro Pietro, ciao", "Pietro", "Pietro"),
    ("da Carlo Belllni, ieri", "da Carlo Bellini, ieri", "Carlo Belllni", "Carlo Bellini"),
    ("da Carlo Bellini, ieri", "da Carlo Bellini; ieri sera", "Carlo Bellini", "Carlo Bellini"),
    ("Pietro e Pietro", "Rosa, Pietro e Pietro", "Pietro", "Pietro"),
    ("Caro Pietro, ciao", "Caro, ciao", "Pietro", None),
])
def test_a_name_is_found_again_in_the_corrected_text(old, new, piece, expected):
    start = old.index(piece)
    place = TextChange(old, new).move(start, start + len(piece))
    assert (new[slice(*place)] if place else None) == expected


def status(archive, doc_id):
    return {m["text"]: m["status"] for m in archive.document(doc_id)["mentions"]}


def test_accepted_and_rejected_names_survive_a_correction(loaded):
    loaded.update_mention(1, find(loaded, 1, "Carlo Bellini")["id"], "accepted")
    loaded.update_mention(1, find(loaded, 1, "Tunisi")["id"], "rejected")
    loaded.correct_text(1, LETTER.replace("sono arrivato", "io sono arrivato ieri"))
    after = status(loaded, 1)
    assert after["Carlo Bellini"] == "accepted" and after["Tunisi"] == "rejected"
    assert after["Pietro Marchetti"] == "suggested"


def test_correcting_a_misread_name_keeps_the_decision(archive):
    archive.add("a.txt", LETTER.replace("Carlo Bellini", "Carlo Belllni").encode())
    archive.update_mention(1, find(archive, 1, "Carlo Belllni")["id"], "accepted")
    archive.correct_text(1, LETTER)
    m = find(archive, 1, "Carlo Bellini")
    assert m["status"] == "accepted" and m["value"] == "Carlo Bellini"


def test_everything_survives_reading_again_and_a_restart(loaded):
    loaded.update_mention(1, find(loaded, 1, "Carlo Bellini")["id"], "accepted", entity="Carlo Bellini (falegname)")
    loaded.update_mention(1, find(loaded, 1, "Tunisi")["id"], "rejected")
    start = LETTER.index("porto")
    loaded.add_mention(1, start, start + 5, "LOC")
    loaded.merge("PER", "Matteo Leone", "Matteo Leoni")
    loaded.set_description(1, {"title": "La prima lettera"})
    loaded.set_reviewed(2, True)
    loaded.reindex()
    path = loaded.db.execute("PRAGMA database_list").fetchone()["file"]
    again = Archive(path)
    for archive in (loaded, again):
        doc = archive.document(1)
        assert find(archive, 1, "Carlo Bellini")["entity"] == "Carlo Bellini (falegname)"
        assert find(archive, 1, "Tunisi")["status"] == "rejected"
        assert (find(archive, 1, "porto")["method"], find(archive, 1, "porto")["status"]) == ("archivist", "accepted")
        assert find(archive, 2, "Matteo Leone")["entity"] == "Matteo Leoni"
        assert doc["description"]["title"]["value"] == "La prima lettera"
        assert archive.document(2)["reviewed_at"]
    again.close()


def test_the_text_of_the_ocr_is_never_lost(loaded):
    loaded.correct_text(1, "Tutto cambiato.")
    assert loaded.document(1)["text_source"] == "human"
    assert loaded.document(1)["machine_text"] == LETTER
    assert loaded.search("porto", mode="words")["total"] == 0
    loaded.restore_text(1)
    assert loaded.document(1)["text"] == LETTER
    assert loaded.document(1)["text_source"] == "machine"
    assert loaded.search("porto", mode="words")["total"] == 1


def test_boxes_on_the_scan_follow_the_corrected_text(archive):
    sample = read("dev")[8]
    archive.add(sample.image.name, sample.image.read_bytes())
    before = archive.document(1)
    archive.correct_text(1, "Nota: " + before["text"])
    after = archive.document(1)
    assert len(after["words"]) == len(before["words"])
    old, new = before["words"][3], after["words"][3]
    assert old["box"] == new["box"]
    assert before["text"][old["start"]:old["end"]] == after["text"][new["start"]:new["end"]]


def test_a_rejected_name_disappears_from_the_archive(loaded):
    loaded.update_mention(2, find(loaded, 2, "Matteo Leone")["id"], "rejected")
    assert "Matteo Leone" not in {e["name"] for e in loaded.entities()}
    assert "Matteo Leone" not in {n["name"] for n in loaded.graph()["nodes"]}
    assert loaded.search(names=[("PER", "Matteo Leone")])["total"] == 0
    loaded.update_mention(2, find(loaded, 2, "Matteo Leone")["id"], "suggested")
    assert "Matteo Leone" in {e["name"] for e in loaded.entities()}


def test_accepting_fixes_who_the_person_is(loaded):
    """"Bellini" is linked to the only Bellini. A second one arrives later: the decision stays."""
    m = find(loaded, 3, "Bellini")
    assert m["entity"] == "Carlo Bellini"
    loaded.update_mention(3, m["id"], "accepted")
    loaded.add("new.txt", b"Cara Teresa Bellini,\nciao.")
    assert find(loaded, 3, "Bellini")["entity"] == "Carlo Bellini"


def test_an_unconfirmed_link_is_reconsidered(loaded):
    loaded.add("new.txt", b"Cara Teresa Bellini,\nciao.")
    m = find(loaded, 3, "Bellini")
    assert m["entity"] == "Bellini" and m["doubtful"]
    assert m["candidates"] == ["Carlo Bellini", "Teresa Bellini"]


def test_a_word_that_the_ocr_could_not_read_is_doubtful(archive):
    archive.add("a.txt", LETTER.encode())
    archive.mentions[1][0]["confidence"] = 0  # as if it came from a scan
    archive.linked = False
    assert archive.document(1)["mentions"][0]["doubtful"]
    assert not archive.document(1)["mentions"][1]["doubtful"]


def test_changing_a_type_or_a_name_accepts_it(loaded):
    loaded.update_mention(1, find(loaded, 1, "Tunisi")["id"], label="ORG", entity="Consolato di Tunisi")
    m = find(loaded, 1, "Tunisi")
    assert (m["label"], m["entity"], m["status"]) == ("ORG", "Consolato di Tunisi", "accepted")


def test_a_date_can_be_corrected_only_with_a_date(loaded):
    m = find(loaded, 1, "12 marzo 1912")
    with pytest.raises(Invalid):
        loaded.update_mention(1, m["id"], entity="marzo")
    loaded.update_mention(1, m["id"], entity="1913-03-12")
    assert loaded.document(1)["description"]["date"]["value"] == "1913-03-12"
    assert loaded.search(year_from=1913, year_to=1913)["total"] == 1


def test_adding_and_removing_a_missed_name(loaded):
    start = LETTER.index("porto")
    loaded.add_mention(1, start, start + 5, "LOC", "Porto di Tunisi")
    assert find(loaded, 1, "porto")["entity"] == "Porto di Tunisi"
    loaded.update_mention(1, find(loaded, 1, "porto")["id"], "rejected")
    assert "porto" not in status(loaded, 1)


@pytest.mark.parametrize(("start", "end", "label"), [(5, 5, "PER"), (9, 2, "PER"), (0, 99999, "PER"), (0, 6, "XYZ"),
                                                    (0, 6, "PER"), (6, 7, "DATE")])
def test_impossible_names_are_refused(loaded, start, end, label):
    with pytest.raises(Invalid):
        loaded.add_mention(1, start, end, label)


def test_accept_all_does_not_accept_rejected_names(loaded):
    loaded.update_mention(1, find(loaded, 1, "Tunisi")["id"], "rejected")
    loaded.accept_all(1)
    after = status(loaded, 1)
    assert after.pop("Tunisi") == "rejected" and set(after.values()) == {"accepted"}


def test_merge_undo_and_separate(loaded):
    loaded.merge("PER", "Pietro Marchetti", "Pietro Marchetti senior")
    # "Caro Pietro" is not written in the decision, but it follows the new name.
    assert find(loaded, 2, "Pietro")["entity"] == "Pietro Marchetti senior"
    assert loaded.decisions() == [{"label": "PER", "name": "Pietro Marchetti", "target": "Pietro Marchetti senior"}]
    loaded.forget_decision("PER", "Pietro Marchetti")
    assert find(loaded, 2, "Pietro")["entity"] == "Pietro Marchetti"
    loaded.separate("PER", "Pietro")
    assert find(loaded, 2, "Pietro")["entity"] == "Pietro"
    with pytest.raises(NotFound):
        loaded.forget_decision("PER", "nobody")
    with pytest.raises(NotFound):
        loaded.merge("PER", "nobody", "somebody")


def test_merging_twice_follows_the_last_name(loaded):
    loaded.update_mention(1, find(loaded, 1, "Carlo Bellini")["id"], "accepted")
    loaded.merge("PER", "Carlo Bellini", "C. A. Bellini")
    loaded.merge("PER", "C. A. Bellini", "Carlo Alberto Bellini")
    assert find(loaded, 1, "Carlo Bellini")["entity"] == "Carlo Alberto Bellini"
    loaded.add("new.txt", b"Caro Carlo Bellini,\nciao.")
    assert find(loaded, 4, "Carlo Bellini")["entity"] == "Carlo Alberto Bellini"


def test_history_says_who_did_what(loaded):
    loaded.correct_text(1, LETTER + " Ciao.")
    events = [(e["agent"], e["action"]) for e in loaded.history(1)]
    assert events == [("archivist", "added"), ("it_core_news_md", "names found"),
                      ("it_core_news_md", "names found"), ("archivist", "text corrected")]


def test_the_same_file_is_not_added_twice(loaded):
    with pytest.raises(Duplicate) as problem:
        loaded.add("another name.txt", LETTER.encode())
    assert problem.value.doc_id == 1
    assert loaded.overview()["documents"] == 3


def test_deleting_leaves_nothing_behind(loaded):
    loaded.set_description(2, {"title": "x"})
    loaded.delete(2)
    for table in ("documents", "mentions", "pages", "description"):
        column = "id" if table == "documents" else "document_id"
        assert not loaded.db.execute(f"SELECT 1 FROM {table} WHERE {column} = 2").fetchone()
    assert 2 not in {result["id"] for result in loaded.search("matrimonio")["results"]}
    assert "Matteo Leone" not in {e["name"] for e in loaded.entities()}
    with pytest.raises(NotFound):
        loaded.document(2)
    assert loaded.add("new.txt", b"Un altro testo.") == 4  # the number 2 is not used again


def test_a_failed_change_leaves_the_archive_as_it_was(loaded, monkeypatch):
    before = loaded.document(1)
    monkeypatch.setattr(loaded, "_log", lambda *a, **k: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        loaded.correct_text(1, "Un altro testo.")
    assert loaded.db.execute("SELECT text FROM documents WHERE id = 1").fetchone()["text"] == before["text"]
    assert loaded.document(1) == before


def test_a_database_of_another_version_is_refused(tmp_path):
    db = sqlite3.connect(tmp_path / "old.db")
    db.execute("CREATE TABLE documents (id INTEGER, name TEXT)")
    db.commit()
    db.close()
    with pytest.raises(WrongDatabase):
        Archive(tmp_path / "old.db")


def test_many_people_at_the_same_time(archive):
    problems = []

    def work(number):
        try:
            for i in range(4):
                text = f"Tunisi, {number + 1} marzo 191{i}\n\nCaro Pietro,\nciao."
                doc_id = archive.add(f"{number}-{i}.txt", text.encode())
                archive.search("ciao")
                archive.accept_all(doc_id)
                archive.graph()
        except Exception as problem:
            problems.append(problem)

    threads = [threading.Thread(target=work, args=(n,)) for n in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert problems == []
    assert archive.overview() == {"documents": 24, "reviewed": 0, "to_check": 0, "doubtful": 0}
