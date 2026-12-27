"""Measure the speed with many documents. Usage: python -m scripts.benchmark 1000

The documents are texts made from the dev set with other names and years, so the OCR is not
included. Its speed is measured apart, on the sample scans and on one A4 page at 300 dpi.
"""
import io
import random
import re
import sys
import tempfile
import time
from pathlib import Path
from statistics import median

from PIL import Image

from archive_explorer.archive import Archive
from archive_explorer.names import read_list
from archive_explorer.ocr import read_file

from .corpus import read

SYLLABLES = ("bar", "cor", "del", "fan", "gar", "lom", "man", "nar", "per", "ros", "sal", "tor", "val", "zan")
ENDINGS = ("etti", "ini", "oni", "elli", "ari", "ese", "ucci", "aro")


def invented_text(samples, first_names, rng):
    """One document of the dev set in which every person has another name."""
    sample = rng.choice(samples)
    text = re.sub(r"\b1[89]\d\d\b", lambda _: str(rng.randint(1850, 1940)), sample.text)
    for person in sample.entities["PER"]:
        surname = (rng.choice(SYLLABLES) + rng.choice(SYLLABLES) + rng.choice(ENDINGS)).capitalize()
        text = text.replace(person, f"{rng.choice(first_names)} {surname}")
    return text


def timed(action, times=1):
    durations = []
    for _ in range(times):
        start = time.perf_counter()
        result = action()
        durations.append(time.perf_counter() - start)
    return median(durations), result


def show(name, seconds):
    print(f"  {name:<52}{seconds * 1000:>10.0f} ms")


def main(count):
    samples, rng = read("dev"), random.Random(1)
    first_names = [name for line in read_list("first_names.txt") for name in line.split()]
    print(f"{count} documents")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "benchmark.db"
        archive = Archive(path)
        start = time.perf_counter()
        for number in range(count):
            archive.add(f"{number}.txt", f"{invented_text(samples, first_names, rng)}\n{number}".encode())
        show("add one text, average", (time.perf_counter() - start) / count)
        show("link all names, the first time", timed(archive.overview)[0])
        print(f"  names: {len(archive.entities())}")
        show("first search after a change", timed(lambda: archive.search("morte di un genitore"))[0])
        show("search by meaning, median", timed(lambda: archive.search("una nave in partenza"), 20)[0])
        show("search by exact words, median", timed(lambda: archive.search("scuola italiana", mode="words"), 20)[0])
        show("list with a filter, median", timed(lambda: archive.search(kind="lettera"), 20)[0])
        show("network, median", timed(archive.graph, 5)[0])

        def accept_one_name():
            m = next(m for found in archive.mentions.values() for m in found if m["status"] == "suggested")
            archive.update_mention(m["document_id"], m["id"], "accepted")
            archive.document(m["document_id"])
        show("accept a name: save, link again, show; median", timed(accept_one_name, 5)[0])
        show("export to EAD data", timed(archive.for_export)[0])
        archive.close()
        seconds, archive = timed(lambda: Archive(path))
        show("open the archive again", seconds)
        archive.close()

    print("OCR")
    scans = [s.image.read_bytes() for s in samples[:10]]
    seconds = median(timed(lambda scan=scan: read_file("a.jpg", scan))[0] for scan in scans)
    show("one sample scan (1240 pixels wide), median", seconds)
    page = Image.new("RGB", (2480, 3508), (235, 228, 210))  # A4 at 300 dpi, with four letters on it
    for number, sample in enumerate(samples[:4]):
        scan = Image.open(sample.image)
        scan = scan.resize((2300, scan.height * 2300 // scan.width)).crop((0, 0, 2300, 860))
        page.paste(scan, (90, 20 + number * 870))
    out = io.BytesIO()
    page.save(out, "JPEG", quality=80)
    show("one full A4 page at 300 dpi", timed(lambda: read_file("a4.jpg", out.getvalue()))[0])


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 1000)
