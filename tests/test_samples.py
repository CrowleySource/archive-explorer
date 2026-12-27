"""The evaluation is only honest if the correct answers are right and the test set does not change."""
import hashlib

import pytest

from scripts.corpus import SAMPLES, parse, read


def test_the_test_set_has_not_changed_since_it_was_frozen():
    for line in (SAMPLES / "test.sha256").read_text().splitlines():
        digest, name = line.split()
        assert hashlib.sha256((SAMPLES / name).read_bytes()).hexdigest() == digest, name


@pytest.mark.parametrize(("split", "count"), [("dev", 40), ("test", 30)])
def test_every_sample_is_complete(split, count):
    samples = read(split)
    assert len(samples) == len({s.id for s in samples}) == count
    for s in samples:
        assert s.image.exists()
        assert s.type in ("lettera", "verbale", "avviso", "registro", "certificato", "ricevuta", "telegramma")
        assert "[" not in s.text and "|" not in s.text  # a mark written in the wrong way
        assert s.date and s.creator and s.level in (1, 2, 3)
        assert {kind for kind, _ in s.queries} >= {"words", "meaning"}


def test_dev_and_test_share_no_person():
    people = {split: set().union(*(s.entities["PER"] for s in read(split))) for split in ("dev", "test")}
    assert not people["dev"] & people["test"]


def test_the_format_of_the_corpus():
    sample = parse("x | lettera | PTSerif | 1\n@date 1912\n"
                   "Caro [Pietro|PER:Pietro Conti] di [San Lorenzo|?]\n? words | ciao")
    assert sample.text == "Caro Pietro di San Lorenzo"
    assert sample.entities["PER"] == {"Pietro Conti"} and sample.debatable == {"San Lorenzo"}
    assert sample.queries == [("words", "ciao")] and sample.date == "1912"
