"""Search by meaning with word vectors, or by exact words with BM25.

The score of a document, from 0 to 1, joins two questions:
  - Coverage: is every word of the question in the document? A word counts 1 if it is there,
    or less if there is only a similar word. This also explains the result to the reader:
    "matrimonio" was found because of "sposo".
  - Topic: is the document as a whole about the same thing? Names are left out here.

Documents can be added and removed one at a time, so the others are never read again.
"""
import re
from collections import Counter, defaultdict
from functools import lru_cache

import numpy as np
import snowballstemmer
from rapidfuzz import fuzz, process

from .extract import nlp

K1, B = 1.5, 0.75       # usual BM25 settings
TOPIC_WEIGHT = 0.3      # chosen on the dev set, see README
NOT_SIMILAR = 0.3       # two unrelated words already have about this similarity
CLEARLY_SIMILAR = 0.5   # shown to the reader as the reason for a result
TYPO_SIMILARITY = 80    # out of 100, for words that are in no document
WORTH_SHOWING = 0.5     # hide results with less than this share of the best score
MODES = ("meaning", "words")

_stemmer = snowballstemmer.stemmer("italian")


@lru_cache(maxsize=50_000)
def stem(word):
    """The part of a word that does not change: "sposo", "sposi" and "sposarsi" become "spos"."""
    return _stemmer.stemWord(word.lower())


def analyse(text):
    """Return the words that carry meaning, as [word, is a name]. This is the slow step."""
    tokens = [t for t in nlp()(text) if not (t.is_punct or t.is_space)]
    content = [t for t in tokens if not t.is_stop] or tokens
    return [[t.text.lower(), t.pos_ == "PROPN"] for t in content]


class Vocabulary:
    """One number and one vector (length 1, or zeros if unknown) for each different word."""

    def __init__(self):
        self.number, self.words = {}, []
        self.vectors = np.zeros((1024, nlp().vocab.vectors_length), dtype=np.float32)

    def add(self, word):
        if word not in self.number:
            if len(self.words) == len(self.vectors):
                self.vectors = np.vstack([self.vectors, np.zeros_like(self.vectors)])
            self.vectors[len(self.words)] = self.vector(word)
            self.number[word] = len(self.words)
            self.words.append(word)
        return self.number[word]

    @staticmethod
    def vector(word):
        vector = nlp().vocab.get_vector(word)
        return vector / (np.linalg.norm(vector) or 1)


class SearchIndex:
    def __init__(self):
        self.vocabulary = Vocabulary()
        self.documents = {}               # id -> {"stems": Counter, "words": array, "topic": Counter}
        self.postings = defaultdict(set)  # stem -> ids of the documents that contain it
        self.arrays = None                # built when needed, thrown away after a change

    def add(self, doc_id, words):
        self.remove(doc_id)
        stems = Counter(stem(word) for word, _ in words)
        self.documents[doc_id] = {
            "stems": stems,
            "words": np.array(sorted({self.vocabulary.add(word) for word, _ in words}), dtype=int),
            "topic": Counter(self.vocabulary.add(word) for word, is_name in words if not is_name)}
        for s in stems:
            self.postings[s].add(doc_id)
        self.arrays = None

    def remove(self, doc_id):
        document = self.documents.pop(doc_id, None)
        if document:
            for s in document["stems"]:
                self.postings[s].discard(doc_id)
                if not self.postings[s]:
                    del self.postings[s]
            self.arrays = None

    def rarity(self, word_stem):
        """Rare words say more about a document than common ones (inverse document frequency)."""
        return np.log((len(self.documents) + 1) / (len(self.postings.get(word_stem, ())) + 0.5))

    def _build_arrays(self):
        ids = [doc_id for doc_id, document in self.documents.items() if document["stems"]]
        vectors, rarity = self.vocabulary.vectors, {}
        topics = np.zeros((len(ids), vectors.shape[1]), dtype=np.float32)
        for row, doc_id in enumerate(ids):
            topic = self.documents[doc_id]["topic"]
            for number in topic:
                if number not in rarity:
                    rarity[number] = self.rarity(stem(self.vocabulary.words[number]))
            if topic:
                weights = np.array([count * rarity[n] for n, count in topic.items()], dtype=np.float32)
                topics[row] = weights @ vectors[list(topic)]
        lengths = np.linalg.norm(topics, axis=1, keepdims=True)
        self.arrays = {
            "ids": ids, "row": {doc_id: i for i, doc_id in enumerate(ids)},
            "topics": topics / np.where(lengths == 0, 1, lengths),
            # The words of all documents one after another, and where each document starts.
            "words": np.concatenate([self.documents[i]["words"] for i in ids]),
            "starts": np.cumsum([0] + [len(self.documents[i]["words"]) for i in ids[:-1]]),
            "length": np.array([sum(self.documents[i]["stems"].values()) for i in ids])}

    def correct_typos(self, words):
        """Replace a word that is in no document with the most similar one: "Belini", "Bellini".

        This also finds words that the OCR has read badly.
        """
        fixed = []
        for word in words:
            if stem(word) not in self.postings and len(word) > 4:
                best = process.extractOne(word, self.vocabulary.words, scorer=fuzz.ratio,
                                          score_cutoff=TYPO_SIMILARITY)
                word = best[0] if best and stem(best[0]) in self.postings else word
            fixed.append(word)
        return fixed

    def score_words(self, words):
        """BM25."""
        ids, row, length = self.arrays["ids"], self.arrays["row"], self.arrays["length"]
        scores, total = np.zeros(len(ids)), len(ids)
        for s in {stem(word) for word in words}:
            found = self.postings.get(s, ())
            idf = np.log(1 + (total - len(found) + 0.5) / (len(found) + 0.5))
            for doc_id in found:
                count, i = self.documents[doc_id]["stems"][s], row[doc_id]
                scores[i] += idf * count * (K1 + 1) / (count + K1 * (1 - B + B * length[i] / length.mean()))
        return scores

    def score_meaning(self, words):
        """Coverage and topic, see the top of this file."""
        vectors = np.array([self.vocabulary.vector(word) for word in words])
        weights = np.array([self.rarity(stem(word)) for word in words])
        weights = weights / weights.sum()
        # Similarity of each question word to every known word, then the best one in each document.
        similar = vectors @ self.vocabulary.vectors[:len(self.vocabulary.words)].T
        best = np.maximum.reduceat(similar[:, self.arrays["words"]], self.arrays["starts"], axis=1)
        best = np.clip(best - NOT_SIMILAR, 0, None) / (1 - NOT_SIMILAR)
        for i, word in enumerate(words):
            for doc_id in self.postings.get(stem(word), ()):
                best[i, self.arrays["row"][doc_id]] = 1
        coverage = weights @ best
        question = weights @ vectors
        topic = self.arrays["topics"] @ (question / (np.linalg.norm(question) or 1))
        return (1 - TOPIC_WEIGHT) * coverage + TOPIC_WEIGHT * np.clip(topic, 0, None)

    def search(self, query, limit=20, mode="meaning", allowed=None):
        """Return [{"id", "score", "matches"}], best first. allowed: search only in these documents."""
        if not self.postings:  # no documents, or none with words
            return []
        if self.arrays is None:
            self._build_arrays()
        words = list(dict.fromkeys(self.correct_typos([word for word, _ in analyse(query)])))
        if not words:
            return []
        scores = self.score_words(words) if mode == "words" else self.score_meaning(words)
        ids = self.arrays["ids"]
        if allowed is not None:
            scores = np.where([doc_id in allowed for doc_id in ids], scores, 0)
        order = np.argsort(-scores, kind="stable")[:limit]
        enough = scores.max() * (WORTH_SHOWING if mode == "meaning" else 0)
        return [{"id": ids[i], "score": round(float(scores[i]), 3), "matches": self.explain(ids[i], words, mode)}
                for i in order if scores[i] > enough]

    def explain(self, doc_id, words, mode):
        """Which words of the document answer the question: [{"query", "found", "exact"}]."""
        numbers, matches = self.documents[doc_id]["words"], []
        known = [self.vocabulary.words[n] for n in numbers]
        for word in words:
            exact = [k for k in known if stem(k) == stem(word)]
            if exact:
                matches += [{"query": word, "found": k, "exact": True} for k in exact]
            elif mode != "words":
                similarity = self.vocabulary.vectors[numbers] @ self.vocabulary.vector(word)
                best = int(similarity.argmax())
                if similarity[best] >= CLEARLY_SIMILAR:
                    matches.append({"query": word, "found": known[best], "exact": False})
        return matches


def passage(text, matches, length=180):
    """Cut the part of the text with the most matching words.

    Returns [[piece of text, is it a match]], so the web page never has to handle HTML.
    """
    weight = {m["found"]: 2 if m["exact"] else 1 for m in matches}
    words = [(m.start(), m.end(), weight.get(m.group().lower(), 0)) for m in re.finditer(r"\w+", text)]
    hits = [w for w in words if w[2]]
    first = 0
    if hits:
        def value(start):
            inside = {text[a:b].lower(): w for a, b, w in hits if start <= a and b <= start + length}
            return sum(inside.values())
        first = max((hit[0] for hit in hits), key=lambda start: (value(start), -start))
        # Begin at the start of the sentence if it is near, otherwise a few words earlier.
        sentence = max([m.end() for m in re.finditer(r"[.?!]\s|\n", text[:first])], default=0)
        first = sentence if first - sentence < 60 else text.rfind(" ", 0, max(first - 40, 1)) + 1
    last = min(first + length, len(text))
    if last < len(text):
        last = max(text.rfind(" ", first, last), first + 1)
    pieces, at = [], first
    for a, b, _ in hits:
        if a >= first and b <= last:
            pieces += [[text[at:a], False], [text[a:b], True]]
            at = b
    pieces.append([text[at:last], False])
    pieces = [[re.sub(r"\s+", " ", piece), hit] for piece, hit in pieces if piece]
    if first > 0:
        pieces.insert(0, ["… ", False])
    if last < len(text):
        pieces.append([" …", False])
    return pieces
