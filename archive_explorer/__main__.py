"""Start the program: python -m archive_explorer [--port 8000] [--reindex]"""
import argparse
import os

import uvicorn

from .api import create_app
from .archive import Archive


def main():
    parser = argparse.ArgumentParser(prog="python -m archive_explorer")
    parser.add_argument("--host", default="127.0.0.1", help="127.0.0.1 means: only from this computer")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reindex", action="store_true",
                        help="look for names again in all documents, keeping your corrections, and stop")
    options = parser.parse_args()
    if options.reindex:
        archive = Archive(os.environ.get("ARCHIVE_DB", "archive.db"))
        archive.reindex()
        print(f"{len(archive.documents)} documents read again")
    else:
        uvicorn.run(create_app(), host=options.host, port=options.port)


if __name__ == "__main__":
    main()
