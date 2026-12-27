"""The archive: adds, finds, corrects, describes and deletes documents.

SQLite holds everything. For speed, texts, names and the search index are also kept in memory;
the links between names are worked out again after a change, the first time they are needed.
"""
import hashlib
import json
import re
import threading
from collections import Counter, defaultdict
from datetime import UTC, datetime
from itertools import combinations

from .database import connect, insert, rows, to_json
from .describe import FIELDS, FONDS_FIELDS, check_value, describe, find_date, find_type
from .extract import LABELS, MODEL, extract
from .linking import Spellings, is_short, link
from .names import clean_name
from .ocr import read_file
from .review import TextChange, move_mentions, move_words
from .search import SearchIndex, analyse, passage

DOUBTFUL_CONFIDENCE = 90  # below this, the OCR may have read the word badly (measured, see README)
DOUBTFUL_LINKS = {"ambiguous", "spelling", "most frequent", "same document"}
STATUSES = ("suggested", "accepted", "rejected")


class NotFound(LookupError):
    pass


class Duplicate(ValueError):
    def __init__(self, doc_id):
        super().__init__("This file is already in the archive")
        self.doc_id = doc_id


class Invalid(ValueError):
    pass


def now():
    return datetime.now(UTC).isoformat(timespec="seconds")


class Archive:
    def __init__(self, path):
        self.lock = threading.RLock()  # the web server uses several threads
        self.db = connect(path)
        self.documents, self.mentions, self.index = {}, defaultdict(list), SearchIndex()
        self.spellings = Spellings()
        self.linked = False
        for doc in rows(self.db, "SELECT * FROM documents ORDER BY id"):
            self._remember(doc)

    def close(self):
        self.db.close()

    # ------------------------------------------------------------ memory

    def _remember(self, doc):
        """Load one document into memory. Everything here is fast: the slow results are stored."""
        doc_id = doc["id"]
        doc["ocr_words"] = json.loads(doc["ocr_words"])
        self.index.add(doc_id, json.loads(doc.pop("search_words")))
        doc["pages"] = self.db.execute("SELECT count(*) FROM pages WHERE document_id = ?", (doc_id,)).fetchone()[0]
        found = rows(self.db, "SELECT * FROM mentions WHERE document_id = ? ORDER BY start", doc_id)
        words = doc["ocr_words"]
        if doc["text"] != doc["machine_text"]:
            words = move_words(words, TextChange(doc["machine_text"], doc["text"]))
        doc["words"] = words
        for m in found:
            inside = [w["confidence"] for w in words if w["start"] < m["end"] and w["end"] > m["start"]]
            m["confidence"] = min(inside, default=None) if doc["text_source"] == "machine" else None
        self.documents[doc_id], self.mentions[doc_id] = doc, found
        self.linked = False

    def _reload(self, doc_id):
        self._remember(rows(self.db, "SELECT * FROM documents WHERE id = ?", doc_id)[0])

    def _link(self):
        """Work out who is who, and the facts used by filters, after something has changed."""
        if self.linked:
            return
        decisions = {(d["label"], d["name"]): d["target"] for d in rows(self.db, "SELECT * FROM decisions")}
        link([m for found in self.mentions.values() for m in found if m["status"] != "rejected"],
             decisions, self.spellings)
        described = defaultdict(dict)
        for d in rows(self.db, "SELECT * FROM description"):
            described[d["document_id"]][d["field"]] = d["value"]
        self.described = described
        for doc_id, doc in self.documents.items():
            found = self._valid(doc_id)
            for m in self.mentions[doc_id]:
                hard_to_read = m["confidence"] is not None and m["confidence"] < DOUBTFUL_CONFIDENCE
                m["doubtful"] = m["status"] == "suggested" and (hard_to_read or m["link"] in DOUBTFUL_LINKS)
            date = described[doc_id].get("date") or (find_date(doc["text"], found) or {}).get("value")
            doc["facts"] = {
                "type": described[doc_id].get("type") or find_type(doc["text"])["value"],
                "date": date, "title": described[doc_id].get("title"),
                "to_check": sum(m["status"] == "suggested" for m in found),
                "doubtful": sum(m["doubtful"] for m in found)}
        self.linked = True

    def _valid(self, doc_id):
        return [m for m in self.mentions[doc_id] if m["status"] != "rejected"]

    def _get(self, doc_id):
        if doc_id not in self.documents:
            raise NotFound("Document not found")
        self._link()
        return self.documents[doc_id]

    def _log(self, action, doc_id=None, agent="archivist", **detail):
        insert(self.db, "history", time=now(), document_id=doc_id, agent=agent, action=action, detail=to_json(detail))

    # ------------------------------------------------------------ adding and deleting

    def add(self, name, data):
        """Read a file and store it. Returns the number of the new document."""
        digest = hashlib.sha256(data).hexdigest()
        self._refuse_duplicate(digest)
        # These steps take seconds, so they run before the lock: others can keep working.
        reading = read_file(name, data)
        found, search_words = extract(reading.text), analyse(reading.text)
        with self.lock, self.db:
            self._refuse_duplicate(digest)
            doc_id = insert(
                self.db, "documents", name=name, sha256=digest, added_at=now(), machine_text=reading.text,
                text=reading.text, ocr_words=to_json(reading.words), ocr_confidence=reading.confidence,
                search_words=to_json(search_words))
            for number, image in enumerate(reading.pages):
                insert(self.db, "pages", document_id=doc_id, number=number, image=image)
            self._insert_mentions(doc_id, found)
            self._log("added", doc_id, name=name, sha256=digest)
            if reading.pages:
                self._log("text read", doc_id, agent="Tesseract", confidence=reading.confidence)
            self._log("names found", doc_id, agent=MODEL, count=len(found))
            self._reload(doc_id)
        return doc_id

    def _refuse_duplicate(self, digest):
        with self.lock:
            same = self.db.execute("SELECT id FROM documents WHERE sha256 = ?", (digest,)).fetchone()
        if same:
            raise Duplicate(same["id"])

    def _insert_mentions(self, doc_id, found):
        for m in found:
            insert(self.db, "mentions", document_id=doc_id, label=m["label"], text=m["text"], value=m["value"],
                   start=m["start"], end=m["end"], method=m["method"], status=m.get("status", "suggested"),
                   entity_choice=m.get("entity_choice"))

    def delete(self, doc_id):
        with self.lock, self.db:
            name = self._get(doc_id)["name"]
            self.db.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
            self.db.execute("DELETE FROM description WHERE document_id = ?", (doc_id,))
            self._log("deleted", doc_id, name=name)
            del self.documents[doc_id], self.mentions[doc_id]
            self.index.remove(doc_id)
            self.linked = False

    # ------------------------------------------------------------ correcting the text

    def correct_text(self, doc_id, text):
        """Save the archivist's transcription and look for names in it again."""
        text = re.sub(r"\n{3,}", "\n\n", text.replace("\r\n", "\n")).strip()
        if not text:
            raise Invalid("The text cannot be empty")
        with self.lock:
            doc = self._get(doc_id)
            if text == doc["text"]:
                return
            self._replace_text(doc, text, "human", "text corrected")

    def restore_text(self, doc_id):
        """Go back to what the OCR read."""
        with self.lock:
            doc = self._get(doc_id)
            self._replace_text(doc, doc["machine_text"], "machine", "text restored")

    def _replace_text(self, doc, text, source, action):
        search_words = analyse(text)
        with self.db:
            self._find_names_again(doc, text)
            self.db.execute("UPDATE documents SET text = ?, text_source = ?, search_words = ? WHERE id = ?",
                            (text, source, to_json(search_words), doc["id"]))
            self._log(action, doc["id"], characters_before=len(doc["text"]), characters_after=len(text))
            self._reload(doc["id"])

    def _find_names_again(self, doc, text):
        """Run the extraction on a new text, but keep what the archivist has decided."""
        decided = [m for m in self.mentions[doc["id"]] if m["status"] != "suggested"]
        decided = move_mentions(decided, TextChange(doc["text"], text))
        new = [m for m in extract(text)
               if all(m["end"] <= d["start"] or m["start"] >= d["end"] for d in decided)]
        self.db.execute("DELETE FROM mentions WHERE document_id = ?", (doc["id"],))
        self._insert_mentions(doc["id"], decided + new)
        self._log("names found", doc["id"], agent=MODEL, count=len(new), decisions_kept=len(decided))

    def reindex(self):
        """Read all texts again, for example with better rules. Human decisions are kept."""
        with self.lock, self.db:
            for doc_id, doc in list(self.documents.items()):
                self._find_names_again(doc, doc["text"])
                self.db.execute("UPDATE documents SET search_words = ? WHERE id = ?",
                                (to_json(analyse(doc["text"])), doc_id))
                self._reload(doc_id)

    # ------------------------------------------------------------ correcting the names

    def _mention(self, doc_id, mention_id):
        self._get(doc_id)
        for m in self.mentions[doc_id]:
            if m["id"] == mention_id:
                return m
        raise NotFound("Name not found in this document")

    def add_mention(self, doc_id, start, end, label, entity=None):
        """The archivist marks a name that the program has missed."""
        with self.lock, self.db:
            text = self._get(doc_id)["text"]
            piece = text[start:end]
            if label not in LABELS or not 0 <= start < end <= len(text) or not piece.strip():
                raise Invalid("Choose a part of the text and a type")
            if any(m["start"] < end and m["end"] > start for m in self._valid(doc_id)):
                raise Invalid("This part of the text already has a name")
            self._check_date(label, entity or piece)
            # A rejected suggestion at the same place is replaced.
            self.db.execute("DELETE FROM mentions WHERE document_id = ? AND start < ? AND end > ?",
                            (doc_id, end, start))
            mention_id = insert(
                self.db, "mentions", document_id=doc_id, label=label, text=piece, value=entity or piece, start=start,
                end=end, method="archivist", status="accepted", entity_choice=entity)
            self._log("name added", doc_id, label=label, text=piece, entity=entity)
            self._reload(doc_id)
        return mention_id

    def update_mention(self, doc_id, mention_id, status=None, label=None, entity=None):
        """Accept, reject or correct one name. Correcting it also accepts it.

        Accepting confirms both the name and who it is, so the entity is saved with the mention.
        """
        with self.lock, self.db:
            m = self._mention(doc_id, mention_id)
            if label or entity:
                status = "accepted"
            if status not in STATUSES or (label and label not in LABELS):
                raise Invalid("Unknown status or type")
            label = label or m["label"]
            entity = " ".join((entity or m.get("entity") or m["value"]).split())
            if status == "accepted":
                self._check_date(label, entity)
            is_date = label == "DATE"
            new = {"status": status, "label": label, "value": entity if is_date else m["value"],
                   "entity_choice": entity if status == "accepted" and not is_date else None}
            if m["method"] == "archivist" and status != "accepted":  # their own addition: nothing to go back to
                self.db.execute("DELETE FROM mentions WHERE id = ?", (mention_id,))
            else:
                self.db.execute("UPDATE mentions SET status = ?, label = ?, value = ?, entity_choice = ? WHERE id = ?",
                                (*new.values(), mention_id))
            self._log(f"name {status}", doc_id, text=m["text"], label=label, entity=entity)
            self._reload(doc_id)

    @staticmethod
    def _check_date(label, value):
        if label == "DATE" and check_value("date", value):
            raise Invalid("Write the date as 1912, 1912-03 or 1912-03-12")

    def accept_all(self, doc_id):
        """Accept every name that the archivist has not rejected."""
        with self.lock, self.db:
            self._get(doc_id)
            open_names = [m for m in self.mentions[doc_id] if m["status"] == "suggested"]
            for m in open_names:
                self.db.execute("UPDATE mentions SET status = 'accepted', entity_choice = ? WHERE id = ?",
                                (None if m["label"] == "DATE" else m["entity"], m["id"]))
            self._log("all names accepted", doc_id, count=len(open_names))
            self._reload(doc_id)

    def set_reviewed(self, doc_id, reviewed):
        with self.lock, self.db:
            self._get(doc_id)
            self.db.execute("UPDATE documents SET reviewed_at = ? WHERE id = ?", (now() if reviewed else None, doc_id))
            self._log("marked as reviewed" if reviewed else "review reopened", doc_id)
            self._reload(doc_id)

    # ------------------------------------------------------------ entities: one person, place...

    def entities(self):
        """Every person, place and organisation with its spellings and documents."""
        with self.lock:
            self._link()
            found = {}
            for doc_id in self.documents:
                for m in self._valid(doc_id):
                    if m["label"] == "DATE":
                        continue
                    e = found.setdefault((m["label"], m["entity"]), {
                        "label": m["label"], "name": m["entity"], "documents": set(), "spellings": Counter(),
                        "accepted": 0, "mentions": 0, "candidates": set()})
                    e["documents"].add(doc_id)
                    e["spellings"][clean_name(m["value"])] += 1
                    e["mentions"] += 1
                    e["accepted"] += m["status"] == "accepted"
                    e["candidates"].update(m["candidates"])
            return sorted(({**e, "documents": sorted(e["documents"]), "candidates": sorted(e["candidates"]),
                            "spellings": [{"name": n, "count": c} for n, c in e["spellings"].most_common()]}
                           for e in found.values()), key=lambda e: (-len(e["documents"]), e["name"]))

    def merge(self, label, name, target):
        """All names now linked to `name` will mean `target`. Also used to rename."""
        target = " ".join(target.split())
        if not target or label not in LABELS[:3]:
            raise Invalid("Write the name to use")
        with self.lock, self.db:
            entity = next((e for e in self.entities() if (e["label"], e["name"]) == (label, name)), None)
            if not entity:
                raise NotFound("Name not found")
            known = {row["name"] for row in rows(self.db, "SELECT name FROM decisions WHERE label = ? AND target = ?",
                                                 label, name)}
            # "Bellini" alone is not included: it could be someone else in another document.
            for spelling in known | {name} | {s["name"] for s in entity["spellings"] if not is_short(s["name"])}:
                self._decide(label, spelling, target)
            self.db.execute("UPDATE mentions SET entity_choice = ? WHERE label = ? AND entity_choice = ?",
                            (target, label, name))
            self._log("names merged", label=label, name=name, target=target)
            self._reload_all_mentions()

    def separate(self, label, spelling):
        """This spelling is a different person: stop linking it to anyone else."""
        with self.lock, self.db:
            self._decide(label, spelling, spelling)
            self._log("name separated", label=label, name=spelling)
            self.linked = False

    def _decide(self, label, name, target):
        self.db.execute("INSERT OR REPLACE INTO decisions VALUES (?, ?, ?)", (label, name, target))

    def forget_decision(self, label, name):
        """Undo a merge, rename or separation: the program decides again."""
        with self.lock, self.db:
            if not self.db.execute("DELETE FROM decisions WHERE label = ? AND name = ?", (label, name)).rowcount:
                raise NotFound("There is no decision about this name")
            self._log("decision removed", label=label, name=name)
            self.linked = False

    def decisions(self):
        with self.lock:
            return rows(self.db, "SELECT * FROM decisions ORDER BY label, target, name")

    def _reload_all_mentions(self):
        choices = {r["id"]: r["entity_choice"] for r in rows(self.db, "SELECT id, entity_choice FROM mentions")}
        for found in self.mentions.values():
            for m in found:
                m["entity_choice"] = choices[m["id"]]
        self.linked = False

    # ------------------------------------------------------------ description

    def fonds(self):
        """The description of the whole archive, with suggestions from its documents."""
        with self.lock:
            self._link()
            dates = sorted(d["facts"]["date"][:4] for d in self.documents.values() if d["facts"]["date"])
            count = len(self.documents)
            suggested = {
                "level": "fonds", "language": "ita" if count else None,
                "date": (dates[0] if dates[0] == dates[-1] else f"{dates[0]}/{dates[-1]}") if dates else None,
                "extent": f"{count} document{'o' if count == 1 else 'i'}" if count else None}
            return self._fields(0, FONDS_FIELDS, {k: v and {"value": v, "reason": "from the documents"}
                                                  for k, v in suggested.items()})

    def _fields(self, doc_id, fields, suggested):
        """Join the archivist's values and the machine's suggestions, and say which is which."""
        saved, result = self.described[doc_id], {}
        for field, (rule, essential) in fields.items():
            proposal = suggested.get(field)
            result[field] = {
                "rule": rule, "essential": essential, "suggestion": proposal,
                "value": saved.get(field) or (proposal and proposal["value"]),
                "source": "archivist" if field in saved else "machine" if proposal else None}
        return result

    def _suggestions(self, doc):
        return describe(doc, self._valid(doc["id"]), self.described[0].get("reference_code"))

    def description(self, doc_id):
        with self.lock:
            suggested = self._suggestions(self._get(doc_id))
            result = self._fields(doc_id, FIELDS, suggested)
            for extra in ("type", "series", "addressee"):
                result[extra] = self._fields(doc_id, {extra: ("", False)}, suggested)[extra]
            return result

    def set_description(self, doc_id, values):
        """Save fields written or confirmed by the archivist. An empty value removes the field."""
        allowed = FONDS_FIELDS if doc_id == 0 else [*FIELDS, "type", "series", "addressee"]
        with self.lock, self.db:
            if doc_id:
                self._get(doc_id)
            for field, value in values.items():
                value = value.strip()
                if field not in allowed:
                    raise Invalid(f"Unknown field: {field}")
                if value and check_value(field, value):
                    raise Invalid({"date_format": "Write the date as 1912, 1912-03, 1912-03-12 or 1912/1915",
                                   "date_order": "The first date must be before the second",
                                   "level": "The level must be fonds, series, file or item",
                                   "language": "Write the language as a three-letter code, for example ita",
                                   }[check_value(field, value)])
                if field == "reference_code" and value and self.db.execute(
                        "SELECT 1 FROM description WHERE field = 'reference_code' AND value = ? AND document_id != ?",
                        (value, doc_id)).fetchone():
                    raise Invalid("Another document already has this reference code")
                self.db.execute("DELETE FROM description WHERE document_id = ? AND field = ?", (doc_id, field))
                if value:
                    insert(self.db, "description", document_id=doc_id, field=field, value=value)
                self._log("description changed", doc_id or None, field=field, value=value)
            self.linked = False

    # ------------------------------------------------------------ reading and searching

    def document(self, doc_id):
        with self.lock:
            doc = self._get(doc_id)
            return {
                "id": doc_id, "name": doc["name"], "text": doc["text"], "machine_text": doc["machine_text"],
                "text_source": doc["text_source"], "pages": doc["pages"], "ocr_confidence": doc["ocr_confidence"],
                "added_at": doc["added_at"], "sha256": doc["sha256"], "reviewed_at": doc["reviewed_at"],
                "words": doc["words"], "doubtful_below": DOUBTFUL_CONFIDENCE,
                "mentions": [dict(m) for m in self.mentions[doc_id]],
                "description": self.description(doc_id)}

    def page_image(self, doc_id, number):
        with self.lock:
            row = self.db.execute("SELECT image FROM pages WHERE document_id = ? AND number = ?",
                                  (doc_id, number)).fetchone()
        if not row:
            raise NotFound("Page not found")
        return row["image"]

    def _summary(self, doc):
        facts = doc["facts"]
        return {"id": doc["id"], "name": doc["name"], "title": facts["title"] or self._suggested_title(doc),
                "date": facts["date"], "type": facts["type"], "to_check": facts["to_check"],
                "doubtful": facts["doubtful"], "reviewed": bool(doc["reviewed_at"])}

    def _suggested_title(self, doc):
        title = self._suggestions(doc)["title"]
        return title["value"] if title else doc["name"]

    def _filtered(self, names=(), kind=None, year_from=None, year_to=None, reviewed=None):
        """Documents that match all filters. names: [(label, entity)]."""
        for doc_id, doc in self.documents.items():
            facts = doc["facts"]
            if kind and facts["type"] != kind:
                continue
            if reviewed is not None and bool(doc["reviewed_at"]) != reviewed:
                continue
            year = int(facts["date"][:4]) if facts["date"] else None
            if (year_from or year_to) and (year is None or not (year_from or 0) <= year <= (year_to or 9999)):
                continue
            if names:
                here = {(m["label"], m["entity"]) for m in self._valid(doc_id)}
                if not here.issuperset(names):
                    continue
            yield doc

    def search(self, query="", mode="meaning", limit=50, offset=0, order="date", **filters):
        """Documents that match the filters: best answers first, or by date if there is no question."""
        with self.lock:
            self._link()
            found = {doc["id"]: doc for doc in self._filtered(**filters)}
            if query.strip():
                hits = self.index.search(query, limit=len(self.documents), mode=mode, allowed=found.keys())
            else:
                orders = {"date": lambda d: (d["facts"]["date"] is None, d["facts"]["date"] or "", d["id"]),
                          "added": lambda d: -d["id"],
                          "doubtful": lambda d: (d["reviewed_at"] is not None, -d["facts"]["doubtful"],
                                                 -d["facts"]["to_check"], d["id"])}
                hits = [{"id": doc["id"], "score": None, "matches": []}
                        for doc in sorted(found.values(), key=orders[order])]
            results = [{**self._summary(found[h["id"]]), "score": h["score"], "matches": h["matches"],
                        "passage": passage(found[h["id"]]["text"], h["matches"])}
                       for h in hits[offset:offset + limit]]
            return {"total": len(hits), "results": results,
                    "years": self._years(h["id"] for h in hits), "types": self._types(h["id"] for h in hits)}

    def _years(self, ids):
        years = Counter(int(date[:4]) for i in ids if (date := self.documents[i]["facts"]["date"]))
        return [{"year": year, "count": years[year]} for year in sorted(years)]

    def _types(self, ids):
        return dict(Counter(self.documents[i]["facts"]["type"] for i in ids).most_common())

    def graph(self, limit=60, **filters):
        """The names found in most documents, linked when they are in the same document."""
        with self.lock:
            self._link()
            found = defaultdict(set)
            for doc in self._filtered(**filters):
                for m in self._valid(doc["id"]):
                    if m["label"] != "DATE":
                        found[m["label"], m["entity"]].add(doc["id"])
            shown = sorted(found, key=lambda k: (-len(found[k]), k))[:limit]
            number = {key: i for i, key in enumerate(shown)}
            links, by_document = Counter(), defaultdict(list)
            for key in shown:
                for doc_id in found[key]:
                    by_document[doc_id].append(number[key])
            for here in by_document.values():
                links.update(combinations(sorted(here), 2))
            return {"nodes": [{"label": k[0], "name": k[1], "documents": len(found[k])} for k in shown],
                    "links": [{"source": a, "target": b, "documents": n} for (a, b), n in links.items()],
                    "total": len(found)}

    def history(self, doc_id):
        with self.lock:
            self._get(doc_id)
            events = rows(self.db, "SELECT time, agent, action, detail FROM history WHERE document_id = ? ORDER BY id",
                          doc_id)
        return [{**e, "detail": json.loads(e["detail"])} for e in events]

    def overview(self):
        """Numbers for the top of the page."""
        with self.lock:
            self._link()
            docs = self.documents.values()
            return {"documents": len(docs), "reviewed": sum(bool(d["reviewed_at"]) for d in docs),
                    "to_check": sum(d["facts"]["to_check"] for d in docs),
                    "doubtful": sum(d["facts"]["doubtful"] for d in docs)}

    def for_export(self, only_accepted=False):
        """Fonds and documents with their names and description, ready for the export formats."""
        with self.lock:
            self._link()
            documents = []
            for doc_id, doc in self.documents.items():
                names = [m for m in self._valid(doc_id) if m["status"] == "accepted" or not only_accepted]
                fields = self.description(doc_id)
                if only_accepted:
                    fields = {k: f if f["source"] == "archivist" else {**f, "value": None} for k, f in fields.items()}
                documents.append({"id": doc_id, "name": doc["name"], "reviewed": bool(doc["reviewed_at"]),
                                  "description": fields, "mentions": [dict(m) for m in names]})
            return {"fonds": self.fonds(), "documents": documents}
