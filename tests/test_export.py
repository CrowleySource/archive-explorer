"""The exports are checked against the official definitions of RiC-O and EAD3."""
import csv
import io
import json
from pathlib import Path

import pytest
from lxml import etree
from rdflib import RDF, XSD, Graph, Literal, URIRef

from archive_explorer.export import RICO, to_csv, to_ead, to_rico

from .conftest import find

DATA = Path(__file__).parent / "data"
ONTOLOGY = json.loads((DATA / "rico_1_1.json").read_text(encoding="utf-8"))
SCHEMA = etree.XMLSchema(etree.parse(DATA / "ead3.xsd"))
NS = {"e": "http://ead3.archivists.org/schema/"}


@pytest.fixture
def reviewed(loaded):
    """An archive with a described fonds, one checked document, and names that are hard for XML and URLs."""
    loaded.add("odd.txt", b"Verbale della seduta del 3 maggio 1922\n\n"
                          b"Parla il signor <b>Rossi & figli</b> \x0b\x01 \"ciao\".")
    loaded.set_description(0, {
        "reference_code": "IT-ABC", "title": "Archivio <Marchetti> & C.", "creator": "Famiglia Marchetti",
        "repository": "Archivio di prova", "history": "Una storia.", "scope": "Lettere."})
    loaded.accept_all(1)
    loaded.set_description(1, {"date": "1912/1913", "title": "=1+1", "access": "Libero", "notes": "Una nota"})
    loaded.update_mention(1, find(loaded, 1, "Carlo Bellini")["id"], entity="Carlo Bellini / \"Il Moro\" #1")
    return loaded


def parents(name):
    """A class and all the classes above it."""
    return {name}.union(*(parents(parent) for parent in ONTOLOGY["classes"].get(name, [])))


def problems_in(graph):
    """Compare every statement with the ontology: do the terms exist, and do they connect the right things?"""
    problems, short = [], len(str(RICO))
    kinds = {node: set().union(*(parents(str(t)[short:]) for t in graph.objects(node, RDF.type)))
             for node in set(graph.subjects(RDF.type))}
    for subject, predicate, value in graph:
        if predicate == RDF.type:
            if str(value)[short:] not in ONTOLOGY["classes"]:
                problems.append(f"unknown class {value}")
            continue
        term = str(predicate)[short:]
        if term not in ONTOLOGY["properties"]:
            problems.append(f"unknown property {predicate}")
            continue
        domain, allowed = ONTOLOGY["properties"][term]["domain"], ONTOLOGY["properties"][term]["range"]
        if domain and not kinds.get(subject, set()) & set(domain):
            problems.append(f"{term} cannot start from {subject}")
        if isinstance(value, Literal):
            if allowed and "Literal" not in allowed:
                problems.append(f"{term} needs a thing, not the text {value}")
        elif str(value) in ONTOLOGY["record_set_types"]:
            assert term == "hasRecordSetType"
        elif allowed and not kinds.get(value, set()) & set(allowed):
            problems.append(f"{term} cannot point to {value}")
    return problems


@pytest.mark.parametrize("only_accepted", [False, True])
def test_rico_follows_the_ontology(reviewed, only_accepted):
    graph = Graph().parse(data=to_rico(reviewed.for_export(only_accepted)), format="turtle")
    assert len(graph) > 20
    assert problems_in(graph) == []


def test_the_ontology_check_finds_mistakes():
    graph, record = Graph(), URIRef("http://example.org/1")
    graph.add((record, RDF.type, RICO.Record))
    graph.add((record, RICO.normalizedDateValue, Literal("1912")))  # belongs to a Date
    graph.add((record, RICO.hasInventedProperty, record))
    graph.add((record, RICO.hasCreator, Literal("Pietro")))         # needs an Agent
    assert len(problems_in(graph)) == 3


def test_rico_content(reviewed):
    text = to_rico(reviewed.for_export(), "https://archive.test/")
    graph = Graph().parse(data=text, format="turtle")
    record, base = URIRef("https://archive.test/record/2"), "https://archive.test/"
    assert (record, RICO.hasCreator, URIRef(base + "person/Rosa%20Marchetti")) in graph
    assert (record, RICO.hasAddressee, URIRef(base + "person/Pietro%20Marchetti")) in graph
    assert (URIRef(base + "date/1924-08-10"), RICO.normalizedDateValue,
            Literal("1924-08-10", datatype=XSD.date)) in graph
    notes = [str(note) for note in graph.objects(record, RICO.note)]
    assert "not checked by an archivist" in notes[0] and "Matteo Leone" in notes[0]


@pytest.mark.parametrize("only_accepted", [False, True])
def test_ead_is_valid(reviewed, only_accepted):
    root = etree.fromstring(to_ead(reviewed.for_export(only_accepted)).encode())
    SCHEMA.assertValid(root)
    assert root.xpath("string(//e:titleproper)", namespaces=NS) == "Archivio <Marchetti> & C."
    assert len(root.xpath("//e:c[@level='item']", namespaces=NS)) == 4


def test_ead_of_an_empty_archive_is_valid(archive):
    SCHEMA.assertValid(etree.fromstring(to_ead(archive.for_export()).encode()))
    Graph().parse(data=to_rico(archive.for_export()), format="turtle")
    assert len(to_csv(archive.for_export()).splitlines()) == 1


def test_ead_declares_what_nobody_has_checked(loaded):
    loaded.accept_all(1)
    fields = loaded.document(1)["description"]
    loaded.set_description(1, {name: f["value"] for name, f in fields.items() if f["value"]})
    root = etree.fromstring(to_ead(loaded.for_export()).encode())
    notes = {item.get("id"): item.xpath("string(e:processinfo)", namespaces=NS)
             for item in root.xpath("//e:c[@id]", namespaces=NS)}
    assert notes["doc1"] == ""  # everything confirmed
    assert "not checked by an archivist" in notes["doc2"]


def test_only_confirmed_values_leaves_out_suggestions(loaded):
    loaded.update_mention(1, find(loaded, 1, "Carlo Bellini")["id"], "accepted")
    data = loaded.for_export(only_accepted=True)
    assert [m["entity"] for d in data["documents"] for m in d["mentions"]] == ["Carlo Bellini"]
    assert "Rosa Marchetti" not in to_ead(data) + to_rico(data) + to_csv(data)


def test_csv(reviewed):
    rows = list(csv.DictReader(io.StringIO(to_csv(reviewed.for_export()))))
    assert len(rows) == 4
    assert rows[0]["title"] == "'=1+1"  # a spreadsheet must not run it as a formula
    assert rows[1]["people"] == "Pietro Marchetti; Matteo Leone; Rosa Marchetti"
    assert "title" in rows[1]["suggested_fields"] and "title" not in rows[0]["suggested_fields"]
