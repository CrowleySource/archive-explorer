import csv
import io
import re

import pytest
from lxml import etree
from rdflib import Graph

from archive_explorer import api
from scripts.corpus import read

from .conftest import LETTER, MINUTES, WEDDING


def test_an_empty_archive(client):
    assert client.get("/api/documents").json()["results"] == []
    assert client.get("/api/documents", params={"q": "nave"}).json()["total"] == 0
    assert client.get("/api/network").json() == {"nodes": [], "links": [], "total": 0}
    assert client.get("/api/overview").json() == {"documents": 0, "reviewed": 0, "to_check": 0, "doubtful": 0}


def test_a_scan_from_upload_to_export(client):
    scan = read("dev")[8].image
    response = client.post("/api/documents", files={"file": (scan.name, scan.read_bytes())})
    assert response.status_code == 201
    doc_id = response.json()["id"]
    doc = client.get(f"/api/documents/{doc_id}").json()
    assert "mi sposo a settembre" in doc["text"] and doc["pages"] == 1
    page = client.get(f"/api/documents/{doc_id}/pages/0")
    assert page.headers["content-type"] == "image/jpeg" and page.content.startswith(b"\xff\xd8")
    found = client.get("/api/documents", params={"q": "matrimonio"}).json()["results"]
    assert found[0]["id"] == doc_id
    assert ["sposo", True] in found[0]["passage"]
    assert "Rosa Marchetti" in {n["name"] for n in client.get("/api/network").json()["nodes"]}
    Graph().parse(data=client.get("/api/export/rico").text, format="turtle")
    etree.fromstring(client.get("/api/export/ead").content)
    assert len(list(csv.reader(io.StringIO(client.get("/api/export/csv").text)))) == 2


def test_the_review_of_a_document(client, add):
    doc_id = add(LETTER)
    url = f"/api/documents/{doc_id}"
    names = {m["text"]: m["id"] for m in client.get(url).json()["mentions"]}
    doc = client.patch(f"{url}/names/{names['Carlo Bellini']}", json={"status": "accepted"}).json()
    assert {m["text"]: m["status"] for m in doc["mentions"]}["Carlo Bellini"] == "accepted"
    start = LETTER.index("porto")
    doc = client.post(f"{url}/names", json={"start": start, "end": start + 5, "label": "LOC"}).json()
    assert "porto" in {m["text"] for m in doc["mentions"]}
    doc = client.put(f"{url}/text", json={"text": LETTER.replace("tre giorni", "due giorni")}).json()
    assert doc["text_source"] == "human" and "porto" in {m["text"] for m in doc["mentions"]}
    assert client.delete(f"{url}/text").json()["text"] == LETTER
    doc = client.put(f"{url}/description", json={"title": "Prima lettera"}).json()
    assert doc["description"]["title"]["value"] == "Prima lettera"
    assert client.post(f"{url}/names/accept").status_code == 200
    assert client.put(f"{url}/reviewed", json={"reviewed": True}).json()["reviewed_at"]
    assert client.get("/api/overview").json() == {"documents": 1, "reviewed": 1, "to_check": 0, "doubtful": 0}
    assert len(client.get(f"{url}/history").json()) > 6


def test_filters(client, add):
    for number, text in enumerate((LETTER, WEDDING, MINUTES)):
        add(text, f"{number}.txt")

    def ids(**params):
        return [r["id"] for r in client.get("/api/documents", params=params).json()["results"]]
    assert ids() == [1, 3, 2]  # by date
    assert ids(order="added") == [3, 2, 1]
    assert ids(kind="verbale") == [3]
    assert ids(year_from=1920) == [3, 2] and ids(year_to=1912) == [1]
    assert ids(name="PER:Pietro Marchetti") == [1, 2]
    assert ids(name=["PER:Pietro Marchetti", "PER:Matteo Leone"]) == [2]
    assert ids(limit=1, offset=1) == [3]
    assert ids(reviewed=True) == []
    assert ids(q="cassa", mode="words", kind="lettera") == []
    answer = client.get("/api/documents").json()
    assert answer["years"] == [{"year": y, "count": 1} for y in (1912, 1921, 1924)]
    assert len(client.get("/api/network", params={"kind": "verbale"}).json()["nodes"]) == 3


def test_names_of_the_whole_archive(client, add):
    add(LETTER)
    merge = {"label": "PER", "name": "Carlo Bellini", "target": "Carlo Bellini senior"}
    assert client.post("/api/names/merge", json=merge).status_code == 204
    assert "Carlo Bellini senior" in {e["name"] for e in client.get("/api/names").json()}
    decision = client.get("/api/decisions").json()[0]
    assert client.delete("/api/decisions", params={"label": "PER", "name": decision["name"]}).status_code == 204
    assert client.post("/api/names/separate", json={"label": "PER", "name": "Carlo"}).status_code == 204
    assert client.get("/api/decisions").json()[0]["name"] == "Carlo"


def test_the_fonds(client):
    assert client.put("/api/fonds", json={"title": "Archivio di prova"}).json()["title"]["source"] == "archivist"
    assert client.put("/api/fonds", json={"date": "ieri"}).status_code == 400


def test_delete(client, add):
    doc_id = add(LETTER)
    assert client.delete(f"/api/documents/{doc_id}").status_code == 204
    assert client.get(f"/api/documents/{doc_id}").status_code == 404


@pytest.mark.parametrize(("method", "url", "body", "status"), [
    ("GET", "/api/documents/999", None, 404), ("GET", "/api/documents/abc", None, 422),
    ("GET", "/api/documents/999/pages/0", None, 404), ("GET", "/api/documents/1/pages/5", None, 404),
    ("GET", "/api/documents/999/history", None, 404), ("DELETE", "/api/documents/999", None, 404),
    ("PUT", "/api/documents/999/text", {"text": "a"}, 404), ("PUT", "/api/documents/1/text", {"text": "  "}, 400),
    ("PUT", "/api/documents/1/text", {}, 422), ("PUT", "/api/documents/0/description", {"title": "x"}, 404),
    ("PUT", "/api/documents/1/description", {"colour": "red"}, 400),
    ("PUT", "/api/documents/1/description", {"date": "31/12/1912"}, 400),
    ("PATCH", "/api/documents/1/names/999", {"status": "accepted"}, 404),
    ("PATCH", "/api/documents/1/names/1", {"status": "maybe"}, 422),
    ("PATCH", "/api/documents/1/names/1", {}, 400),
    ("POST", "/api/documents/1/names", {"start": 5, "end": 5, "label": "PER"}, 400),
    ("POST", "/api/documents/1/names", {"start": -5, "end": 5, "label": "PER"}, 422),
    ("POST", "/api/names/merge", {"label": "PER", "name": "nobody", "target": "x"}, 404),
    ("POST", "/api/names/merge", {"label": "DATE", "name": "1912", "target": "x"}, 422),
    ("DELETE", "/api/decisions?label=PER&name=nobody", None, 404),
    ("GET", "/api/documents?mode=magic", None, 422), ("GET", "/api/documents?limit=100000", None, 422),
    ("GET", f"/api/documents?q={'a' * 301}", None, 422), ("GET", "/api/export/docx", None, 422),
    ("GET", "/api/export/rico?base=javascript:alert(1)", None, 422), ("GET", "/api/nothing", None, 404),
])
def test_wrong_requests_get_a_clear_answer(client, add, method, url, body, status):
    add(LETTER)
    response = client.request(method, url, json=body)
    assert response.status_code == status
    assert response.json()["detail"]


def test_wrong_files(client, add, monkeypatch):
    first = add(LETTER)
    same = client.post("/api/documents", files={"file": ("again.txt", LETTER.encode())})
    assert same.status_code == 409 and same.json()["id"] == first
    assert client.post("/api/documents", files={"file": ("a.png", b"no image")}).status_code == 400
    assert client.post("/api/documents").status_code == 422
    monkeypatch.setattr(api, "MAX_BYTES", 10)
    assert client.post("/api/documents", files={"file": ("a.txt", b"x" * 11)}).status_code == 413
    assert client.post("/api/documents", files={"file": ("a.txt", b"x" * 200_000)}).status_code == 413


@pytest.mark.parametrize("name", ["../../etc/passwd.txt", "C:\\Windows\\a.txt", "<img src=x onerror=alert(1)>.txt",
                                  "'; DROP TABLE documents; --.txt", "è" * 300 + ".txt"])
def test_strange_file_names_are_harmless(client, name):
    response = client.post("/api/documents", files={"file": (name, b"Un testo.")})
    if response.status_code == 201:
        stored = client.get("/api/documents/1").json()["name"]
        assert "/" not in stored and "\\" not in stored and len(stored) <= 200
    else:
        assert response.status_code == 400  # the ending was cut off with a very long name
    assert client.get("/api/overview").status_code == 200


@pytest.mark.parametrize("question", ["'", '"', "%", "\\", "<script>", "a OR 1=1", "🙂", "\x00", "(((", "* NEAR *"])
def test_strange_questions_are_harmless(client, add, question):
    add(LETTER)
    assert client.get("/api/documents", params={"q": question}).status_code == 200


def test_another_web_site_cannot_change_the_archive(client):
    for origin, status in (("http://evil.example", 403), ("null", 403), ("http://testserver", 201)):
        response = client.post("/api/documents", files={"file": ("a.txt", b"Ciao.")}, headers={"Origin": origin})
        assert response.status_code == status


def test_the_page_may_only_run_its_own_files(client):
    page = client.get("/")
    assert "default-src 'self'" in page.headers["content-security-policy"]
    assert "<script>" not in page.text and "onclick" not in page.text
    for file in ("app.js", "style.css", "fonts/alegreya.woff2"):
        assert client.get(f"/static/{file}").status_code == 200


def test_every_text_of_the_page_has_an_italian_translation():
    """Texts are written as t("..."), and the messages of the server are translated in the page."""
    static, code = api.STATIC, api.STATIC.parent
    italian = (static / "i18n.js").read_text(encoding="utf-8")
    texts = {text for file in static.glob("*.js") for text in
             re.findall(r'\bt\(\s*"((?:[^"\\]|\\.)*)"', file.read_text(encoding="utf-8"))}
    texts |= {text for file in code.glob("*.py") for text in
              re.findall(r'(?:Invalid|NotFound|UnreadableFile)\("([^"]+)"\)', file.read_text(encoding="utf-8"))}
    assert len(texts) > 100
    assert [text for text in sorted(texts) if f'"{text}":' not in italian] == []
