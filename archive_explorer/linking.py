"""Decide which mentions are the same person, place or organisation.

"Sig. Carlo Bellini", "Bellini Carlo", "C. Bellini" and "Carlo Belllni" should be one entity.
Every link records its reason, so an archivist can judge it. When two people are equally likely
the name is left alone and the candidates are listed: a wrong link is harder to notice than a
missing one. Decisions made by an archivist always win.
"""
from collections import Counter, defaultdict

from rapidfuzz import fuzz, process

from .names import clean_name, is_first_name

SIMILARITY = 88  # out of 100: allows about one wrong letter in ten
DOMINANCE = 3    # a candidate must appear in this many times more documents than the next one


def sorted_words(name):
    return tuple(sorted(name.lower().split()))


def different_first_names(a, b):
    """Carlo and Carla Bellini differ by one letter, but they are two people."""
    first_a, first_b = a.split()[0].lower(), b.split()[0].lower()
    return first_a != first_b and is_first_name(first_a) and is_first_name(first_b)


class Spellings:
    """Remembers which names are written almost the same.

    Comparing every name with every other one is the slow part of linking (thousands of names mean
    millions of comparisons). The archive keeps this object, so only new names are compared.
    """

    def __init__(self):
        self.by_length = defaultdict(list)  # number of words -> names, in lower case
        self.similar = {}                   # name -> [(score, similar name)], most similar first

    def look_up(self, name):
        name = name.lower()
        if name not in self.similar:
            others = self.by_length[len(name.split())]
            found = process.extract(name, others, scorer=fuzz.ratio, score_cutoff=SIMILARITY, limit=None)
            self.similar[name] = sorted(((score, other) for other, score, _ in found), reverse=True)
            for other, score, _ in found:
                self.similar[other] = sorted([*self.similar[other], (score, name)], reverse=True)
            others.append(name)
        return [other for _, other in self.similar[name]]


class MainNames:
    """The main names chosen so far for one kind of entity."""

    def __init__(self, spellings):
        self.spellings = spellings
        self.by_name = {}   # in lower case -> name
        self.by_words = {}  # words in alphabetical order -> name

    def add(self, name):
        self.by_name[name.lower()] = name
        self.by_words.setdefault(sorted_words(name), name)

    def find(self, name):
        """Return (main name, reason) for a name that is already known in another form."""
        same_words = self.by_words.get(sorted_words(name))
        if same_words:
            return same_words, "exact" if same_words.lower() == name.lower() else "word order"
        for other in self.spellings.look_up(name):
            if other in self.by_name and not different_first_names(name, other):
                return self.by_name[other], "spelling"
        return None, "exact"


def matches_short_form(short, full):
    """True if "Bellini", "Carlo" or "C. Bellini" can stand for "Carlo Bellini"."""
    short_words, full_words = short.lower().split(), full.lower().split()
    if len(short_words) >= len(full_words) and not short_words[0].endswith("."):
        return False
    return all(any(w.startswith(s[:-1]) if s.endswith(".") else w == s for w in full_words) for s in short_words)


def is_short(name):
    return len(name.split()) == 1 or "." in name


def choose(candidates, here, documents):
    """Choose who a short name refers to. Returns (name or None, reason)."""
    if len(candidates) == 1:
        return candidates[0], "only candidate"
    nearby = [c for c in candidates if c in here]
    if len(nearby) == 1:
        return nearby[0], "same document"
    first, second = sorted(candidates, key=lambda c: -len(documents[c]))[:2]
    if len(documents[first]) >= DOMINANCE * len(documents[second]):
        return first, "most frequent"
    return None, "ambiguous"


def choose_labels(names):
    """One type for each full name: the model may call Vito Amoroso a place once in a while."""
    votes = defaultdict(Counter)
    for m in names:
        votes[m["entity"]][m["label"]] += 1000 if m.get("status") == "accepted" else 1
    for m in names:
        if len(m["entity"].split()) > 1 and m.get("status") != "accepted":
            m["label"] = votes[m["entity"]].most_common(1)[0][0]


def join_spellings(names, decisions, spellings):
    """Give every spelling its main name: one chosen by a person, or else the most frequent form."""
    known = defaultdict(lambda: MainNames(spellings))
    chosen = {(label, target) for (label, _), target in decisions.items()}
    chosen |= {(m["label"], m["entity_choice"]) for m in names if m.get("entity_choice")}
    for label, name in sorted(chosen):
        known[label].add(name)

    count = Counter((m["label"], m["entity"]) for m in names if not m.get("entity_choice"))
    main = {}  # (label, spelling) -> (main name, reason)
    for label, name in sorted(count, key=lambda key: (-count[key], key)):
        if (label, name) in decisions:
            main[label, name] = decisions[label, name], "archivist"
            continue
        # "C. Bellini" is too short to compare letters: it waits for the next step.
        found, reason = (None, "exact") if "." in name else known[label].find(name)
        main[label, name] = found or name, reason
        known[label].add(found or name)

    for m in names:
        if m.get("entity_choice"):  # only for this mention: two people can have the same name
            m["entity"], m["link"] = m["entity_choice"], "archivist"
        else:
            m["entity"], m["link"] = main[m["label"], m["entity"]]


def resolve_short_names(names):
    """Find out who is meant by a surname, a first name or an initial."""
    people = [m for m in names if m["label"] == "PER"]
    documents = defaultdict(set)    # full name -> documents
    by_word = defaultdict(set)      # one word of a name -> full names
    in_document = defaultdict(set)  # document -> full names
    for m in people:
        if not is_short(m["entity"]):
            documents[m["entity"]].add(m["document_id"])
            in_document[m["document_id"]].add(m["entity"])
            for word in m["entity"].lower().split():
                by_word[word].add(m["entity"])
    for m in people:
        if not is_short(m["entity"]) or m["link"] == "archivist":
            continue
        possible = by_word[m["entity"].lower().split()[-1]]
        candidates = sorted(full for full in possible if matches_short_form(m["entity"], full))
        if candidates:
            person, reason = choose(candidates, in_document[m["document_id"]], documents)
            m["entity"], m["link"] = person or m["entity"], reason
            m["candidates"] = candidates if reason == "ambiguous" else []


def link(mentions, decisions=None, spellings=None):
    """Add "entity", "link" (the reason) and "candidates" to every mention.

    decisions: {(label, name): main name}, the merges and renames made by an archivist.
    spellings: comparisons remembered from the last time, to save work.
    """
    for m in mentions:
        m["entity"], m["link"], m["candidates"] = m["value"], "exact", []
    names = [m for m in mentions if m["label"] != "DATE"]
    for m in names:
        m["entity"] = clean_name(m["value"])
    choose_labels(names)
    join_spellings(names, decisions or {}, spellings or Spellings())
    resolve_short_names(names)
    return mentions
