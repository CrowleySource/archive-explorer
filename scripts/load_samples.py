"""Read the sample scans into the archive. Usage: python -m scripts.load_samples [dev|test]"""
import os
import sys
from contextlib import suppress

from archive_explorer.archive import Archive, Duplicate

from .corpus import read


def load(path, split="dev"):
    archive = Archive(path)
    for sample in read(split):
        with suppress(Duplicate):  # already loaded the last time
            archive.add(sample.image.name, sample.image.read_bytes())
    return archive


if __name__ == "__main__":
    print("Reading the sample scans, it takes about 15 seconds...")
    archive = load(os.environ.get("ARCHIVE_DB", "archive.db"), sys.argv[1] if len(sys.argv) > 1 else "dev")
    print(f"{len(archive.documents)} documents in the archive")
