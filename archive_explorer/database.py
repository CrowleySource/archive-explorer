"""The SQLite database: tables, opening, and small helpers."""
import json
import sqlite3

SCHEMA_VERSION = 2
SCHEMA = """
CREATE TABLE documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,   -- a number is never used again after a delete
    name TEXT NOT NULL,
    sha256 TEXT NOT NULL UNIQUE,            -- of the original file: finds duplicates
    added_at TEXT NOT NULL,
    machine_text TEXT NOT NULL,             -- what the OCR read; never changes
    text TEXT NOT NULL,                     -- the current text, corrected or not
    text_source TEXT NOT NULL DEFAULT 'machine',  -- 'machine' or 'human'
    ocr_words TEXT NOT NULL,                -- JSON: position, box and confidence of each word
    ocr_confidence REAL,                    -- average, 0 to 100; NULL for text files
    search_words TEXT NOT NULL,             -- JSON: prepared for the search index
    reviewed_at TEXT                        -- when the archivist marked it as checked
);
CREATE TABLE pages (
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    number INTEGER NOT NULL, image BLOB NOT NULL, PRIMARY KEY (document_id, number));
CREATE TABLE mentions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    label TEXT NOT NULL, text TEXT NOT NULL, value TEXT NOT NULL,
    start INTEGER NOT NULL, end INTEGER NOT NULL,
    method TEXT NOT NULL,                   -- the rule or model that found it, or 'archivist'
    status TEXT NOT NULL DEFAULT 'suggested',  -- 'suggested', 'accepted' or 'rejected'
    entity_choice TEXT                      -- set when the archivist chose who this is
);
CREATE INDEX mentions_by_document ON mentions(document_id);
CREATE TABLE decisions (                    -- "this name means that person", for the whole archive
    label TEXT NOT NULL, name TEXT NOT NULL, target TEXT NOT NULL, PRIMARY KEY (label, name));
CREATE TABLE description (                  -- values written or confirmed by the archivist
    document_id INTEGER NOT NULL,           -- 0 is the description of the whole fonds
    field TEXT NOT NULL, value TEXT NOT NULL, PRIMARY KEY (document_id, field));
CREATE TABLE history (                      -- every change, who made it and when
    id INTEGER PRIMARY KEY AUTOINCREMENT, time TEXT NOT NULL, document_id INTEGER,
    agent TEXT NOT NULL,                    -- 'archivist' or the name of the software
    action TEXT NOT NULL, detail TEXT NOT NULL);
"""


class WrongDatabase(RuntimeError):
    pass


def connect(path):
    """Open the database and create the tables the first time."""
    db = sqlite3.connect(str(path), check_same_thread=False)  # Archive uses a lock
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    version = db.execute("PRAGMA user_version").fetchone()[0]
    empty = not db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table'").fetchone()
    if empty:
        db.executescript(f"BEGIN; {SCHEMA} PRAGMA user_version = {SCHEMA_VERSION}; COMMIT;")
    elif version != SCHEMA_VERSION:
        db.close()
        raise WrongDatabase(f"{path} was made by another version of this program. "
                            "Rename it, start again and load the documents again.")
    return db


def insert(db, table, **values):
    """Insert one row and return its id. Table and column names always come from our own code."""
    columns = ", ".join(values)
    marks = ", ".join("?" * len(values))
    query = f"INSERT INTO {table} ({columns}) VALUES ({marks})"  # noqa: S608
    return db.execute(query, tuple(values.values())).lastrowid


def rows(db, query, *values):
    return [dict(row) for row in db.execute(query, values)]


def to_json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
