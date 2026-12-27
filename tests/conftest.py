import pytest
from fastapi.testclient import TestClient

from archive_explorer.api import create_app
from archive_explorer.archive import Archive

LETTER = """Tunisi, 12 marzo 1912

Caro Antonio Ferrara,
sono arrivato dopo tre giorni di mare. Carlo Bellini mi ha trovato una stanza vicino al porto.

Pietro Marchetti"""
WEDDING = """Trapani, 10 agosto 1924

Caro Pietro,
mi sposo a settembre con Matteo Leone. La cerimonia sarà nella chiesa di San Lorenzo.

Rosa Marchetti"""
MINUTES = """SOCIETÀ OPERAIA DI BISERTA
Verbale della seduta del 22 maggio 1921

Il presidente Salvatore Russo comunica che la cassa è vuota. Il socio Bellini propone di aumentare la quota."""


@pytest.fixture
def archive(tmp_path):
    archive = Archive(tmp_path / "test.db")
    yield archive
    archive.close()


@pytest.fixture
def loaded(archive):
    """An archive with a letter (1), another letter (2) and some minutes (3)."""
    for name, text in (("letter.txt", LETTER), ("wedding.txt", WEDDING), ("minutes.txt", MINUTES)):
        archive.add(name, text.encode())
    return archive


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "api.db")) as client:
        yield client


@pytest.fixture
def add(client):
    """Upload a text through the API and return the id of the document."""
    def upload(text, name="document.txt"):
        response = client.post("/api/documents", files={"file": (name, text.encode())})
        assert response.status_code == 201, response.text
        return response.json()["id"]
    return upload


def find(archive, doc_id, text):
    """The mention with this text in a document."""
    return next(m for m in archive.document(doc_id)["mentions"] if m["text"] == text)
