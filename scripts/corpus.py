"""Read the invented documents and their correct answers from samples/source/*.txt.

Names are marked inside the text, so the text and the answers cannot drift apart:
    [Tunisi|LOC]                        a place
    [signor Bellini|PER:Carlo Bellini]  a person, with the full name to find
    [San Lorenzo|?]                     debatable: neither right nor wrong if found
"""
import re
from dataclasses import dataclass, field
from pathlib import Path

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
MARK = re.compile(r"\[([^|\]]+)\|(PER|LOC|ORG|DATE|\?)(?::([^\]]+))?\]")


@dataclass
class Sample:
    id: str
    type: str
    font: str
    level: int                                     # how damaged the scan is, 1 to 3
    text: str = ""
    date: str = ""
    creator: str = ""
    entities: dict = field(default_factory=dict)   # label -> set of names
    debatable: set = field(default_factory=set)
    queries: list = field(default_factory=list)    # (kind, query)

    @property
    def image(self):
        return SAMPLES / self.id.split("_")[0] / f"{self.id}.jpg"


def parse(block):
    head, *lines = block.strip().split("\n")
    name, kind, font, level = (part.strip() for part in head.split("|"))
    sample = Sample(name, kind, font, int(level),
                    entities={label: set() for label in ("PER", "LOC", "ORG", "DATE")})
    body = []
    for line in lines:
        if line.startswith("@"):
            key, value = line[1:].split(" ", 1)
            setattr(sample, key, value.strip())
        elif line.startswith("? "):
            kind, query = line[2:].split("|")
            sample.queries.append((kind.strip(), query.strip()))
        else:
            body.append(line)
    marked = "\n".join(body).strip()
    for text, label, full_name in MARK.findall(marked):
        if label == "?":
            sample.debatable.add(text)
        else:
            sample.entities[label].add(full_name or text)
    sample.text = MARK.sub(lambda match: match.group(1), marked)
    return sample


def read(split):
    """All samples of one set: "dev" or "test"."""
    text = (SAMPLES / "source" / f"{split}.txt").read_text(encoding="utf-8")
    return [parse(block) for block in re.split(r"^# ", text, flags=re.MULTILINE)[1:]]
