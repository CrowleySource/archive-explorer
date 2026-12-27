"""Export the archive for other systems: RiC-O (linked data), EAD3 (XML) and CSV.

Values suggested by the program and not yet confirmed are always declared as such.
With only_accepted, they are left out.
"""
import csv
import io
import re
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from urllib.parse import quote

from rdflib import RDF, XSD, Graph, Literal, Namespace

from . import __version__
from .describe import FIELDS

SOFTWARE = f"Archive Explorer {__version__}"
NAME_KINDS = ("PER", "LOC", "ORG")


def value_of(description, field):
    return description[field]["value"]


def suggested_fields(description):
    """Names of the fields that nobody has confirmed yet."""
    return [name for name, f in description.items() if f["source"] == "machine" and f["value"]]


def by_series(documents):
    """{series: documents}, in the order in which the series first appear."""
    groups = {}
    for doc in documents:
        groups.setdefault(value_of(doc["description"], "series") or "", []).append(doc)
    return groups


def names_in(doc):
    """Every name of the document once: [(label, name)]."""
    return list(dict.fromkeys((m["label"], m["entity"]) for m in doc["mentions"] if m["label"] in NAME_KINDS))


def warning(doc):
    """A sentence that says what is still to be checked, or None."""
    fields = suggested_fields(doc["description"])
    names = sorted({m["entity"] for m in doc["mentions"] if m["status"] == "suggested" and m["label"] != "DATE"})
    parts = []
    if fields:
        parts.append(f"fields: {', '.join(fields)}")
    if names:
        parts.append(f"names: {', '.join(names)}")
    return f"Suggested by software and not checked by an archivist: {'; '.join(parts)}." if parts else None


# ---------------------------------------------------------------- RiC-O

RICO = Namespace("https://www.ica.org/standards/RiC/ontology#")
SET_TYPES = Namespace("https://www.ica.org/standards/RiC/vocabularies/recordSetTypes#")
CLASSES = {"PER": RICO.Person, "LOC": RICO.Place, "ORG": RICO.CorporateBody}


class RicoExport:
    """Builds the graph. RiC-O describes things (records, people, dates) and the relations between them."""

    def __init__(self, base):
        self.base = Namespace(base)
        self.graph = Graph()
        self.graph.bind("rico", RICO)
        self.graph.bind("recordSetTypes", SET_TYPES)

    def thing(self, kind, name, rico_class):
        """A node such as .../person/Carlo%20Bellini, with its class and name."""
        node = self.base[f"{kind}/{quote(name, safe='')}"]
        self.graph.add((node, RDF.type, rico_class))
        self.graph.add((node, RICO.name, Literal(name)))
        return node

    def named(self, label, name):
        return self.thing({"PER": "person", "LOC": "place", "ORG": "organisation"}[label], name, CLASSES[label])

    def date(self, value):
        node = self.base[f"date/{quote(value, safe='')}"]
        self.graph.add((node, RDF.type, RICO.Date))
        kind = {4: XSD.gYear, 7: XSD.gYearMonth, 10: XSD.date}.get(len(value)) if "/" not in value else None
        self.graph.add((node, RICO.normalizedDateValue, Literal(value, datatype=kind, normalize=False)))
        return node

    def describe(self, node, description):
        """The fields that a fonds and a document have in common."""
        for field, predicate in (("reference_code", RICO.identifier), ("title", RICO.title),
                                 ("extent", RICO.recordResourceExtent), ("scope", RICO.scopeAndContent),
                                 ("access", RICO.conditionsOfAccess), ("notes", RICO.note)):
            if value_of(description, field):
                self.graph.add((node, predicate, Literal(value_of(description, field))))
        if value_of(description, "date"):
            self.graph.add((node, RICO.hasCreationDate, self.date(value_of(description, "date"))))

    def add_record_set(self, path, set_type):
        node = self.base[path]
        self.graph.add((node, RDF.type, RICO.RecordSet))
        self.graph.add((node, RICO.hasRecordSetType, SET_TYPES[set_type]))
        return node

    def add_record(self, doc, parent):
        g, description = self.graph, doc["description"]
        record = self.base[f"record/{doc['id']}"]
        g.add((record, RDF.type, RICO.Record))
        g.add((record, RICO.isDirectlyIncludedIn, parent))
        self.describe(record, description)
        if value_of(description, "type"):
            form = self.thing("form", value_of(description, "type"), RICO.DocumentaryFormType)
            g.add((record, RICO.hasDocumentaryFormType, form))
        if value_of(description, "language"):
            language = self.thing("language", value_of(description, "language"), RICO.Language)
            g.add((record, RICO.hasOrHadLanguage, language))

        labels = {name: label for label, name in names_in(doc)}
        roles = {RICO.hasCreator: value_of(description, "creator"),
                 RICO.hasAddressee: value_of(description, "addressee")}
        for predicate, name in roles.items():
            if name:
                # A creator typed by the archivist may not be a name found in the text.
                kind = labels.get(name) if labels.get(name) != "LOC" else None
                agent = self.named(kind, name) if kind else self.thing("agent", name, RICO.Agent)
                g.add((record, predicate, agent))
        for label, name in names_in(doc):
            if name not in roles.values():
                g.add((record, RICO.hasOrHadSubject, self.named(label, name)))
        for m in doc["mentions"]:
            if m["label"] == "DATE" and m["entity"] != value_of(description, "date"):
                g.add((record, RICO.isAssociatedWithDate, self.date(m["entity"])))
        if warning(doc):
            g.add((record, RICO.note, Literal(warning(doc), lang="en")))


def to_rico(data, base="http://example.org/archive/"):
    """The archive as linked data (Turtle), with the RiC-O 1.1 ontology of the ICA."""
    export, fonds = RicoExport(base), data["fonds"]
    top = export.add_record_set("fonds", "Fonds")
    export.describe(top, fonds)
    if suggested_fields(fonds):
        export.graph.add((top, RICO.note, Literal(warning({"description": fonds, "mentions": []}), lang="en")))
    if value_of(fonds, "history"):
        export.graph.add((top, RICO.history, Literal(value_of(fonds, "history"))))
    if value_of(fonds, "creator"):
        export.graph.add((top, RICO.hasCreator, export.thing("agent", value_of(fonds, "creator"), RICO.Agent)))
    if value_of(fonds, "repository"):
        holder = export.thing("organisation", value_of(fonds, "repository"), RICO.CorporateBody)
        export.graph.add((top, RICO.hasOrHadHolder, holder))
    for number, (series, documents) in enumerate(by_series(data["documents"]).items(), start=1):
        parent = top
        if series:
            parent = export.add_record_set(f"series/{number}", "Series")
            export.graph.add((parent, RICO.title, Literal(series)))
            export.graph.add((parent, RICO.isDirectlyIncludedIn, top))
        for doc in documents:
            export.add_record(doc, parent)
    return export.graph.serialize(format="turtle")


# ---------------------------------------------------------------- EAD3

EAD = "http://ead3.archivists.org/schema/"
NOT_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")  # characters that XML forbids


def add(parent, tag, text=None, **attributes):
    element = ET.SubElement(parent, f"{{{EAD}}}{tag}", attributes)
    if text is not None:
        element.text = NOT_XML.sub("", str(text))
    return element


def add_did(parent, description, repository=None, creator_tag="name"):
    """<did>, the block that identifies a unit of description."""
    did = add(parent, "did")
    if repository:
        add(add(add(did, "repository"), "corpname"), "part", repository)
    if value_of(description, "reference_code"):
        add(did, "unitid", value_of(description, "reference_code"))
    # EAD needs at least one element here, even if there is no title yet.
    add(did, "unittitle", value_of(description, "title") or "[senza titolo]")
    if value_of(description, "date"):
        date = value_of(description, "date")
        add(did, "unitdate", date.replace("/", " - "), normal=date)
    if value_of(description, "extent"):
        add(did, "physdesc", value_of(description, "extent"))
    if value_of(description, "creator"):
        add(add(add(did, "origination"), creator_tag), "part", value_of(description, "creator"))
    if value_of(description, "language"):
        add(add(did, "langmaterial"), "language", value_of(description, "language"),
            langcode=value_of(description, "language"))
    return did


def add_texts(parent, description):
    for field, tag in (("history", "bioghist"), ("scope", "scopecontent"), ("access", "accessrestrict"),
                       ("notes", "odd")):
        if field in description and value_of(description, field):
            add(add(parent, tag), "p", value_of(description, field))


def add_item(parent, doc):
    description = doc["description"]
    item = add(parent, "c", level="item", id=f"doc{doc['id']}")
    creator = value_of(description, "creator")
    labels = {name: label for label, name in names_in(doc)}
    add_did(item, description, creator_tag={"PER": "persname", "ORG": "corpname"}.get(labels.get(creator), "name"))
    add_texts(item, description)
    names = names_in(doc)
    if names or value_of(description, "type"):
        access = add(item, "controlaccess")
        for label, name in names:
            add(add(access, {"PER": "persname", "LOC": "geogname", "ORG": "corpname"}[label]), "part", name)
        if value_of(description, "type"):
            add(add(access, "genreform"), "part", value_of(description, "type"))
    if warning(doc):
        add(add(item, "processinfo"), "p", warning(doc))


def to_ead(data):
    """The archive as one EAD3 finding aid: fonds, series, documents."""
    ET.register_namespace("", EAD)
    fonds = data["fonds"]
    root = ET.Element(f"{{{EAD}}}ead")

    control = add(root, "control")
    add(control, "recordid", value_of(fonds, "reference_code") or "archive")
    add(add(add(control, "filedesc"), "titlestmt"), "titleproper", value_of(fonds, "title") or "[senza titolo]")
    add(control, "maintenancestatus", value="derived")
    add(add(control, "maintenanceagency"), "agencyname", value_of(fonds, "repository") or "[da indicare]")
    event = add(add(control, "maintenancehistory"), "maintenanceevent")
    add(event, "eventtype", value="derived")
    time = datetime.now(UTC).isoformat(timespec="seconds")
    add(event, "eventdatetime", time, standarddatetime=time)
    add(event, "agenttype", value="machine")
    add(event, "agent", SOFTWARE)

    archdesc = add(root, "archdesc", level="fonds")
    add_did(archdesc, fonds, repository=value_of(fonds, "repository"))
    add_texts(archdesc, fonds)
    if suggested_fields(fonds):
        add(add(archdesc, "processinfo"), "p", warning({"description": fonds, "mentions": []}))
    if data["documents"]:
        dsc = add(archdesc, "dsc", dsctype="combined")
        for series, documents in by_series(data["documents"]).items():
            parent = dsc
            if series:
                parent = add(dsc, "c", level="series")
                add(add(parent, "did"), "unittitle", series)
            for doc in documents:
                add_item(parent, doc)
    ET.indent(root)
    return ET.tostring(root, encoding="unicode", xml_declaration=True)


# ---------------------------------------------------------------- CSV

def safe_cell(value):
    """Spreadsheets run a cell that starts with = + - @ as a formula: a quote in front stops that."""
    return f"'{value}" if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


def to_csv(data):
    """One row for each document, with the ISAD(G) fields and the names."""
    out = io.StringIO()
    columns = [*FIELDS, "type", "series", "addressee"]
    writer = csv.writer(out)
    writer.writerow(["file", *columns, "people", "places", "organisations", "reviewed", "suggested_fields"])
    for doc in data["documents"]:
        names = {label: "; ".join(n for kind, n in names_in(doc) if kind == label) for label in NAME_KINDS}
        cells = [doc["name"], *(value_of(doc["description"], c) or "" for c in columns), *names.values(),
                 "yes" if doc["reviewed"] else "no", "; ".join(suggested_fields(doc["description"]))]
        writer.writerow([safe_cell(cell) for cell in cells])
    return out.getvalue()
