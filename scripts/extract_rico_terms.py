"""Make tests/data/rico_1_1.json from the official RiC-O file.

Usage: python -m scripts.extract_rico_terms RiC-O_1-1.rdf
The file is in github.com/ICA-EGAD/RiC-O, folder ontology/current-version (licence CC BY 4.0,
International Council on Archives). We keep only what the test needs: which classes and properties
exist, and which classes each property can connect.
"""
import json
import sys
from pathlib import Path

from rdflib import OWL, RDF, RDFS, Graph, URIRef
from rdflib.collection import Collection

TARGET = Path(__file__).resolve().parent.parent / "tests" / "data" / "rico_1_1.json"


def main(path):
    g = Graph().parse(path)

    def short(uri):
        return str(uri).rsplit("#", 1)[-1]

    def allowed(prop, side):
        """Classes named by rdfs:domain or rdfs:range, directly or in a union."""
        names = set()
        for node in g.objects(prop, side):
            union = g.value(node, OWL.unionOf)
            names.update(short(c) for c in (Collection(g, union) if union else [node]))
        return sorted(names)

    classes = {short(c): sorted(short(p) for p in g.objects(c, RDFS.subClassOf) if isinstance(p, URIRef))
               for c in g.subjects(RDF.type, OWL.Class) if isinstance(c, URIRef)}
    properties = {short(p): {"domain": allowed(p, RDFS.domain), "range": allowed(p, RDFS.range)}
                  for kind in (OWL.ObjectProperty, OWL.DatatypeProperty) for p in g.subjects(RDF.type, kind)}
    vocabulary = sorted(str(s) for s in g.subjects(RDF.type, URIRef(
        "https://www.ica.org/standards/RiC/ontology#RecordSetType")))
    TARGET.write_text(json.dumps({"source": "RiC-O 1.1, International Council on Archives, CC BY 4.0",
                                  "classes": classes, "properties": properties, "record_set_types": vocabulary},
                                 indent=0, sort_keys=True), encoding="utf-8")
    print(f"{len(classes)} classes and {len(properties)} properties written to {TARGET}")


if __name__ == "__main__":
    main(sys.argv[1])
