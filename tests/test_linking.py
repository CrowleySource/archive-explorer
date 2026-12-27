import random

import pytest

from archive_explorer.linking import Spellings, link


def people(*names, **options):
    """Link names; each name is in its own document, unless given as (name, document)."""
    mentions = [{"value": n if isinstance(n, str) else n[0], "label": "PER",
                 "document_id": i if isinstance(n, str) else n[1]} for i, n in enumerate(names)]
    return link(mentions, **options)


@pytest.mark.parametrize(("other", "reason"), [
    ("Carlo Belllni", "spelling"), ("Bellini Carlo", "word order"), ("signor Bellini", "only candidate"),
    ("Carlo", "only candidate"), ("C. Bellini", "only candidate"), ("sig. Carlo Bellini", "exact")])
def test_forms_of_the_same_name(other, reason):
    linked = people("Carlo Bellini", "Carlo Bellini", other)
    assert linked[2]["entity"] == "Carlo Bellini"
    assert linked[2]["link"] == reason


def test_an_ambiguous_surname_stays_separate_and_lists_the_candidates():
    linked = people("Carlo Bellini", "Teresa Bellini", "Bellini")
    assert linked[2]["entity"] == "Bellini"
    assert linked[2]["link"] == "ambiguous"
    assert linked[2]["candidates"] == ["Carlo Bellini", "Teresa Bellini"]


def test_a_person_in_the_same_document_is_preferred():
    linked = people(("Carlo Bellini", 1), ("Teresa Bellini", 2), ("Bellini", 2))
    assert (linked[2]["entity"], linked[2]["link"]) == ("Teresa Bellini", "same document")


def test_a_much_more_frequent_person_is_preferred():
    linked = people("Carlo Bellini", "Carlo Bellini", "Carlo Bellini", "Teresa Bellini", "Bellini")
    assert (linked[4]["entity"], linked[4]["link"]) == ("Carlo Bellini", "most frequent")


def test_similar_first_names_are_different_people():
    assert {m["entity"] for m in people("Carlo Bellini", "Carla Bellini")} == {"Carlo Bellini", "Carla Bellini"}


def test_the_initial_must_match():
    assert people("Carlo Bellini", "T. Bellini")[1]["entity"] == "T. Bellini"


def test_an_archivist_can_merge_and_the_choice_wins_over_ambiguity():
    linked = people("Carlo Bellini", "Teresa Bellini", "Bellini", decisions={("PER", "Bellini"): "Carlo Bellini"})
    assert (linked[2]["entity"], linked[2]["link"]) == ("Carlo Bellini", "archivist")


def test_an_archivist_can_separate_similar_spellings():
    names = ["Carlo Bellini", "Carlo Bellini", "Carlo Bellini"]
    assert people(*names)[2]["entity"] == "Carlo Bellini"
    assert people(*names, decisions={("PER", "Carlo Bellini"): "Carlo Bellini"})[2]["entity"] == "Carlo Bellini"


def test_two_people_with_the_same_name():
    mentions = [{"value": "Carlo Bellini", "label": "PER", "document_id": i} for i in (1, 2)]
    mentions[1]["entity_choice"] = "Carlo Bellini (nipote)"
    assert [m["entity"] for m in link(mentions)] == ["Carlo Bellini", "Carlo Bellini (nipote)"]


def test_a_wrong_label_is_corrected_by_the_majority():
    mentions = [{"value": "Vito Amoroso", "label": label, "document_id": i}
                for i, label in enumerate(["PER", "PER", "LOC"])]
    assert {m["label"] for m in link(mentions)} == {"PER"}


def test_a_surname_and_a_town_with_the_same_name_stay_apart():
    linked = link([{"value": "Antonio Ferrara", "label": "PER", "document_id": 1},
                   {"value": "Ferrara", "label": "PER", "document_id": 1},
                   {"value": "Ferrara", "label": "LOC", "document_id": 1}])
    assert [m["entity"] for m in linked] == ["Antonio Ferrara", "Antonio Ferrara", "Ferrara"]


def test_dates_are_not_linked():
    assert link([{"value": "1912-03-12", "label": "DATE", "document_id": 1}])[0]["entity"] == "1912-03-12"


def test_remembered_comparisons_give_the_same_result():
    """Adding names little by little must give the same links as comparing them all at once."""
    rng = random.Random(3)
    names = [f"{first} {surname}" for first in ("Carlo", "Rosa", "Pietro")
             for surname in ("Bellini", "Belllni", "Belini", "Marchetti", "Marchett1", "Conti", "Contl")]
    rng.shuffle(names)
    spellings = Spellings()
    for size in range(1, len(names) + 1):
        step = [m["entity"] for m in people(*names[:size], spellings=spellings)]
    assert step == [m["entity"] for m in people(*names)]
