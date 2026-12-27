"""Measure every step against the correct answers.

python -m scripts.evaluate                 dev set: scores, ablations and list of errors
python -m scripts.evaluate --split test    test set (kept aside until the end)
python -m scripts.evaluate --stress        same letters, more and more damaged, and "handwritten"
"""
import argparse
import random
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
from PIL import Image
from rapidfuzz.distance import Levenshtein

from archive_explorer import extract, linking, ocr, search
from archive_explorer.archive import DOUBTFUL_CONFIDENCE, Archive
from archive_explorer.names import clean_name

from .corpus import read
from .load_samples import load
from .make_samples import scan

LABELS = ("PER", "LOC", "ORG", "DATE")


# ---------------------------------------------------------------- helpers

def interval(values, statistic, rounds=1000):
    """95% interval: how much the score moves if we draw the documents again at random."""
    rng = random.Random(0)
    scores = sorted(statistic(rng.choices(values, k=len(values))) for _ in range(rounds))
    return f"{scores[int(rounds * 0.025)]:.2f}–{scores[int(rounds * 0.975)]:.2f}"


def row(name, *cells):
    print(f"  {name:<42}" + "".join(f"{c:>11.3f}" if isinstance(c, float) else f"{c:>11}" for c in cells))


def heading(title, *columns):
    print(f"\n{title}")
    row("", *columns)


# ---------------------------------------------------------------- OCR

def edits(found, expected):
    """(wrong characters, characters) ignoring line breaks and spaces."""
    expected = " ".join(expected.split())
    return Levenshtein.distance(" ".join(found.split()), expected), len(expected)


def error_rate(pairs):
    return sum(e for e, _ in pairs) / sum(n for _, n in pairs)


def without_cleaning(page):
    return page.convert("L")


def cleaning_of_version_1(page):
    """The first version of this project: a strong denoiser, then pure black and white."""
    gray = cv2.cvtColor(np.asarray(page.convert("RGB")), cv2.COLOR_RGB2GRAY)
    gray = cv2.resize(gray, None, fx=1.5, fy=1.5, interpolation=cv2.INTER_CUBIC)
    even = ocr.even_background(cv2.fastNlMeansDenoising(gray, None, h=30))
    return Image.fromarray(cv2.threshold(even, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1])


def read_scan(image):
    clean = ocr.clean_image(image)
    return ocr.assemble([(ocr.read_words(clean), clean.width, clean.height)])[0]


def evaluate_ocr(samples, texts, ablations):
    def show(name, results):
        levels = [error_rate([r for r, s in zip(results, samples) if s.level == n]) for n in (1, 2, 3)]
        row(name, error_rate(results), *levels)

    heading("OCR: share of wrong characters", "all", "light", "medium", "heavy")
    results = [edits(texts[s.id], s.text) for s in samples]
    show("full image cleaning", results)
    row("  95% interval", interval(results, error_rate))
    if not ablations:
        return
    variants = {
        "without removing long lines": patch.object(ocr, "remove_lines", lambda gray, scale: gray),
        "without removing grain": patch.object(ocr, "remove_grain", lambda gray, scale: gray),
        "without evening the background": patch.object(ocr, "even_background", lambda gray: gray),
        "cleaning of version 1": patch.object(ocr, "clean_image", cleaning_of_version_1),
        "no cleaning at all": patch.object(ocr, "clean_image", without_cleaning),
    }
    for name, change in variants.items():
        with change:
            show(name, [edits(read_scan(Image.open(s.image)), s.text) for s in samples])


def evaluate_confidence(samples, archive, by_name):
    """Does a low OCR confidence point to the words that are really wrong?"""
    groups = {"low": Counter(), "high": Counter()}
    for sample in samples:
        doc = by_name[sample.id]
        correct = Counter(sample.text.split())
        for w in doc["ocr_words"]:
            word = doc["machine_text"][w["start"]:w["end"]]
            right = correct[word] > 0
            correct[word] -= right
            groups["low" if w["confidence"] < DOUBTFUL_CONFIDENCE else "high"][right] += 1
    heading("Can the OCR confidence find wrong words?", "words", "wrong", "share")
    for name, count in groups.items():
        total = sum(count.values())
        row(f"{name} confidence", total, count[False], count[False] / max(total, 1))


# ---------------------------------------------------------------- names

def scores(counts):
    tp, fp, fn = (sum(c[i] for c in counts) for i in range(3))
    precision, recall = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
    return precision, recall, 2 * precision * recall / max(precision + recall, 1e-9)


def compare(sample, label, found):
    """(right, extra, missed) names of one document. Debatable names do not count."""
    found, correct = found - sample.debatable, sample.entities[label]
    return len(found & correct), len(found - correct), len(correct - found)


def find_names(texts, link=True, **options):
    """Run extraction and linking on some texts: {document: {label: names}}."""
    mentions = [{**m, "document_id": doc_id} for doc_id, text in texts.items()
                for m in extract.extract(text, **options)]
    if link:
        linking.link(mentions)
    found = {doc_id: defaultdict(set) for doc_id in texts}
    for m in mentions:
        found[m["document_id"]][m["label"]].add(m["entity"] if link else clean_name(m["value"]))
    return found


def evaluate_names(samples, texts, ablations, show_errors):
    found = find_names(texts)
    heading("Names in each document, after linking", "precision", "recall", "F1", "95% int.")
    for label in LABELS:
        counts = [compare(s, label, found[s.id][label]) for s in samples]
        row(label, *scores(counts), interval(counts, lambda c: scores(c)[2]))
    if show_errors:
        for s in samples:
            for label in LABELS:
                extra = found[s.id][label] - s.debatable - s.entities[label]
                missed = s.entities[label] - found[s.id][label]
                if extra or missed:
                    print(f"    {s.id} {label}: found {sorted(extra) or '-'}, should be {sorted(missed) or '-'}")
    if not ablations:
        return
    heading("Names: F1 without one part", *LABELS)
    variants = {
        "everything": found,
        "language model only, no rules": find_names(texts, use_rules=False),
        "rules only, no language model": find_names(texts, use_model=False),
        "no linking of spellings and short names": find_names(texts, link=False),
        "perfect text instead of the OCR": find_names({s.id: s.text for s in samples}),
    }
    for name, result in variants.items():
        row(name, *(scores([compare(s, label, result[s.id][label]) for s in samples])[2] for label in LABELS))


def evaluate_doubts(samples, archive, by_name):
    """Are the names marked as doubtful really wrong more often than the others?"""
    groups = {True: Counter(), False: Counter()}
    for sample in samples:
        for m in archive.mentions[by_name[sample.id]["id"]]:
            if m["value"] not in sample.debatable:
                groups[m["doubtful"]][m["entity"] in sample.entities[m["label"]]] += 1
    heading("Do the marks 'to check' point to the mistakes?", "names", "wrong", "share")
    for doubtful, count in groups.items():
        total = sum(count.values())
        row("marked as doubtful" if doubtful else "not marked", total, count[False], count[False] / max(total, 1))


# ---------------------------------------------------------------- description and search

def evaluate_description(samples, archive, by_name, show_errors):
    heading("Suggested description: share of correct values", "correct", "95% int.")
    for field in ("type", "date", "creator"):
        results = []
        for s in samples:
            value = archive.description(by_name[s.id]["id"])[field]["value"]
            results.append(value == getattr(s, field))
            if show_errors and not results[-1]:
                print(f"    {s.id} {field}: found {value}, should be {getattr(s, field)}")
        row(field, float(np.mean(results)), interval(results, np.mean))


def reciprocal_ranks(samples, archive, by_name, mode):
    """{kind of query: [1 / position of the right document, or 0]}"""
    results = defaultdict(list)
    for s in samples:
        for kind, query in s.queries:
            ids = [hit["id"] for hit in archive.index.search(query, limit=100, mode=mode)]
            right = by_name[s.id]["id"]
            results[kind].append(1 / (ids.index(right) + 1) if right in ids else 0)
            results["all"].append(results[kind][-1])
    return results


def evaluate_search(samples, archive, by_name, ablations, show_errors):
    def show(name, mode="meaning"):
        ranks = reciprocal_ranks(samples, archive, by_name, mode)
        row(name, *(float(np.mean(ranks[k])) for k in ("all", "words", "meaning", "name")),
            float(np.mean([r == 1 for r in ranks["all"]])))
        return ranks

    heading("Search: mean reciprocal rank (1 = right document first)", "all", "words", "meaning", "name", "first")
    ranks = show("coverage + topic (used)")
    row("  95% interval", interval(ranks["all"], np.mean), interval(ranks["words"], np.mean),
        interval(ranks["meaning"], np.mean))
    show("exact words only (BM25)", "words")
    row("  number of queries", *(len(ranks[k]) for k in ("all", "words", "meaning", "name")))
    if ablations:
        for name, change in {
            "coverage only": patch.object(search, "TOPIC_WEIGHT", 0),
            "topic only": patch.object(search, "TOPIC_WEIGHT", 1),
            "without typo correction": patch.object(search.SearchIndex, "correct_typos", lambda self, words: words),
        }.items():
            with change:
                show(name)
    if show_errors:
        for s in samples:
            for kind, query in s.queries:
                hits = archive.index.search(query)
                names = [archive.documents[h["id"]]["name"].split(".")[0] for h in hits]
                if names[:1] != [s.id]:
                    place = names.index(s.id) + 1 if s.id in names else "not found"
                    print(f"    {kind}: '{query}' -> {names[0] if names else '-'}, right one {s.id}: {place}")


# ---------------------------------------------------------------- stress test

def stress():
    """The same ten letters with more damage, and in fonts that look like handwriting."""
    samples = [s for s in read("dev") if s.type == "lettera"][:10]
    heading("Same ten letters, drawn again: share of wrong characters", "wrong")
    for font in ("PTSerif", "CourierPrime", "PetitFormalScript", "HomemadeApple"):
        for level in (1, 2, 3):
            results = [edits(read_scan(scan(s.text, font, level, seed)), s.text) for seed, s in enumerate(samples)]
            row(f"{font}, damage {level}", error_rate(results))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--split", choices=("dev", "test"), default="dev")
    parser.add_argument("--stress", action="store_true")
    parser.add_argument("--brief", action="store_true", help="no ablations and no list of errors")
    options = parser.parse_args()
    if options.stress:
        return stress()

    samples = read(options.split)
    print(f"{options.split}: {len(samples)} invented documents, {sum(len(s.queries) for s in samples)} queries")
    with tempfile.TemporaryDirectory() as folder:
        archive: Archive = load(Path(folder) / "evaluation.db", options.split)
        archive.overview()  # works out the links between names
        by_name = {Path(d["name"]).stem: d for d in archive.documents.values()}
        texts = {name: doc["machine_text"] for name, doc in by_name.items()}
        more = not options.brief
        evaluate_ocr(samples, texts, ablations=more)
        evaluate_confidence(samples, archive, by_name)
        evaluate_names(samples, texts, ablations=more, show_errors=more)
        evaluate_doubts(samples, archive, by_name)
        evaluate_description(samples, archive, by_name, show_errors=more)
        evaluate_search(samples, archive, by_name, ablations=more, show_errors=more)
        archive.close()


if __name__ == "__main__":
    main()
