"""Keep human decisions, and the link to the scan, when the text is corrected."""
import re
from bisect import bisect_right
from difflib import SequenceMatcher


def split_words(text):
    """[(start, end)] of every word."""
    return [match.span() for match in re.finditer(r"\S+", text)]


class TextChange:
    """Compares two versions of a text word by word, and finds the place of old words in the new one."""

    def __init__(self, old_text, new_text):
        self.old_text, self.new_text = old_text, new_text
        self.old, self.new = split_words(old_text), split_words(new_text)
        self.starts = [start for start, _ in self.old]
        matcher = SequenceMatcher(a=[old_text[a:b] for a, b in self.old],
                                  b=[new_text[a:b] for a, b in self.new], autojunk=False)
        self.pairs = {}  # number of the old word -> number of the new word
        for kind, a1, a2, b1, b2 in matcher.get_opcodes():
            # Either the same words, or as many different ones: corrected mistakes.
            if kind == "equal" or (kind == "replace" and a2 - a1 == b2 - b1):
                self.pairs.update(zip(range(a1, a2), range(b1, b2)))

    def move(self, start, end):
        """Where is this piece of the old text now? Returns (start, end), or None if it is gone."""
        first = bisect_right(self.starts, start) - 1
        last = bisect_right(self.starts, end - 1) - 1
        if first not in self.pairs or last not in self.pairs:
            return None
        new_start = self._edge(first, start, is_end=False)
        new_end = self._edge(last, end, is_end=True)
        return (new_start, new_end) if new_end > new_start else None

    def _edge(self, number, position, is_end):
        old_start, old_end = self.old[number]
        new_start, new_end = self.new[self.pairs[number]]
        if self.old_text[old_start:old_end] == self.new_text[new_start:new_end]:
            return new_start + position - old_start
        if is_end:  # the word was corrected: take all of it, without the comma or full stop
            return new_start + len(self.new_text[new_start:new_end].rstrip(".,;:!?)»\"'"))
        return new_start


def move_mentions(mentions, change):
    """Carry the archivist's decisions over to the corrected text.

    Accepted names follow their words. A rejected name stays rejected only if it is unchanged:
    a different spelling deserves a new look.
    """
    moved = []
    for m in mentions:
        place = change.move(m["start"], m["end"])
        if not place:
            continue
        text = change.new_text[slice(*place)]
        if text != m["text"]:
            if m["status"] == "rejected":
                continue
            if m["value"] == m["text"]:
                m = {**m, "value": text}
        moved.append({**m, "start": place[0], "end": place[1], "text": text})
    return moved


def move_words(words, change):
    """Give the words read by the OCR their position in the corrected text."""
    moved = []
    for w in words:
        place = change.move(w["start"], w["end"])
        if place:
            moved.append({**w, "start": place[0], "end": place[1]})
    return moved
