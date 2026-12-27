import io

import numpy as np
import pytest
from PIL import Image

from archive_explorer import ocr
from archive_explorer.ocr import UnreadableFile, assemble, clean_image, read_file
from scripts.corpus import read
from scripts.evaluate import edits
from scripts.make_samples import FONTS


def image_bytes(image, kind="PNG", **options):
    out = io.BytesIO()
    image.save(out, kind, **options)
    return out.getvalue()


@pytest.fixture(scope="module")
def sample():
    return next(s for s in read("dev") if s.id == "dev_09")


@pytest.fixture(scope="module")
def reading(sample):
    return read_file(sample.image.name, sample.image.read_bytes())


def word(text, left, line, top=None, width=None):
    """A word as Tesseract gives it: on a page of 1000 x 1000, letters 10 wide, lines 40 apart."""
    return {"text": text, "confidence": 90, "line": (1, 1, line), "left": left, "top": top or line * 40,
            "width": width or 10 * len(text), "height": 20}


def text_of(*words):
    return assemble([(list(words), 1000, 1000)])[0]


def test_a_scan_is_read_almost_perfectly(sample, reading):
    wrong, length = edits(reading.text, sample.text)
    assert wrong / length < 0.02
    assert reading.confidence > 80


def test_the_position_of_every_word_is_known(reading):
    for w in reading.words:
        piece = reading.text[w["start"]:w["end"]]
        assert piece and not any(c.isspace() for c in piece)
        assert all(0 <= part <= 1 for part in w["box"])
    first = reading.words[0]
    assert reading.text[first["start"]:first["end"]].startswith("Trapani")
    assert first["box"][0] < 0.2 and first["box"][1] < 0.25  # top left of the page


def test_a_line_that_reaches_the_margin_goes_on():
    assert text_of(word("una", 0, 1, width=880), word("lettera", 0, 2), word("lunga", 80, 2)) == "una lettera lunga"


def test_a_short_line_is_a_real_new_line():
    assert text_of(word("Caro", 0, 1), word("Pietro,", 50, 1), word("ciao", 0, 2), word("a", 50, 2),
                   word("tutti", 70, 2, width=900)) == "Caro Pietro,\nciao a tutti"


def test_an_empty_space_starts_a_paragraph():
    text = text_of(word("Trapani", 0, 1, width=900), word("Caro", 0, 3), word("ciao", 0, 4), word("Rosa", 0, 5))
    assert text == "Trapani\n\nCaro\nciao\nRosa"


def test_a_divided_word_is_joined():
    page = [word("fale-", 0, 1, width=900), word("gnameria", 0, 2), word("bella", 90, 2)]
    text, words = assemble([(page, 1000, 1000)])
    assert text == "falegnameria bella"
    assert [text[w["start"]:w["end"]] for w in words] == ["fale", "gnameria", "bella"]


def test_columns_are_separated_by_tabs():
    text = text_of(word("Greco", 0, 1), word("Tommaso", 60, 1), word("Palermo", 400, 1),
                   word("Leone", 0, 2), word("Agata", 60, 2), word("Marsala", 400, 2))
    assert text == "Greco Tommaso\tPalermo\nLeone Agata\tMarsala"


def test_an_empty_page_has_no_text():
    assert assemble([([], 100, 100)]) == ("", [])


def test_long_lines_are_removed_and_letters_stay():
    page = np.full((200, 800), 230, np.uint8)
    page[100:103, :] = 90              # a fold across the page
    page[40:60, 100:104] = 20          # a letter
    clean = np.asarray(clean_image(Image.fromarray(page)))
    assert clean[int(101 * 1.5), 600] > 200
    assert clean[int(50 * 1.5), int(102 * 1.5)] < 120


def test_very_large_scans_are_reduced():
    assert max(clean_image(Image.new("RGB", (6000, 3000), "white")).size) == ocr.LONGEST_SIDE


def test_a_tiff_with_two_pages(sample):
    page = Image.open(sample.image)
    reading = read_file("two.tiff", image_bytes(page, "TIFF", save_all=True, append_images=[page]))
    assert len(reading.pages) == 2
    assert {w["page"] for w in reading.words} == {0, 1}
    assert reading.text.count("Trapani, 10 agosto 1924") == 2


def test_a_pdf(sample):
    reading = read_file("letter.PDF", image_bytes(Image.open(sample.image), "PDF", resolution=150))
    assert "Trapani" in reading.text
    assert reading.pages[0].startswith(b"\xff\xd8")


def test_a_photo_taken_sideways_is_turned(sample):
    image = Image.open(sample.image)
    exif = Image.Exif()
    exif[0x0112] = 6  # "turn me by 90 degrees"
    data = image_bytes(image.rotate(90, expand=True), "JPEG", exif=exif, quality=90)
    assert "Trapani" in read_file("photo.jpg", data).text


def test_text_files():
    assert read_file("a.txt", "\ufeffPerché\r\n\r\n\r\n\r\nno  no".encode()).text == "Perché\n\nno no"
    assert read_file("a.txt", "perché".encode("cp1252")).text == "perché"
    reading = read_file("a.txt", b"ciao")
    assert reading.pages == [] and reading.words == [] and reading.confidence is None


@pytest.mark.parametrize(("name", "data"), [
    ("virus.exe", b"MZ"), ("no_suffix", b"x"), ("broken.png", b"not an image"), ("broken.pdf", b"%PDF-1.4 broken"),
    ("empty.txt", b""), ("empty.jpg", b""), ("binary.txt", b"a\x00b"), ("spaces.txt", b" \n\t \n"),
    ("cut.jpg", None), ("blank.png", image_bytes(Image.new("RGB", (300, 300), "white"))),
    ("tiny.png", image_bytes(Image.new("RGB", (1, 1), "white"))),
    ("gif_inside.png", image_bytes(Image.new("P", (50, 50)), "GIF")),
])
def test_files_that_cannot_be_read(name, data, sample):
    if data is None:  # only the first part of a real scan
        data = sample.image.read_bytes()[:3000]
    with pytest.raises(UnreadableFile):
        read_file(name, data)


def test_limits(monkeypatch):
    page = Image.new("L", (50, 50), 255)
    many = image_bytes(page, "TIFF", save_all=True, append_images=[page] * 3)
    monkeypatch.setattr(ocr, "MAX_PAGES", 3)
    with pytest.raises(UnreadableFile, match="more than 3 pages"):
        read_file("many.tif", many)
    with pytest.raises(UnreadableFile, match="more than 3 pages"):
        read_file("many.pdf", image_bytes(page, "PDF", save_all=True, append_images=[page] * 3))
    monkeypatch.setattr(ocr, "MAX_CHARACTERS", 5)
    with pytest.raises(UnreadableFile, match="too long"):
        read_file("a.txt", b"too many letters")
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 100)
    with pytest.raises(UnreadableFile, match="too many pixels"):
        read_file("huge.png", image_bytes(page))


def test_all_fonts_of_the_samples_are_known():
    assert {s.font for split in ("dev", "test") for s in read(split)} <= set(FONTS)
