"""Turn a scanned image, PDF or text file into text, and remember where every word is on the page."""
import io
import re
import warnings
from dataclasses import dataclass, field

import cv2
import numpy as np
import pypdfium2
import pytesseract
from PIL import Image, ImageOps, ImageSequence

LANGUAGE = "ita"
MAX_PAGES = 30
MAX_PIXELS = 60_000_000    # an A3 page at 400 dpi is about 31 million
MAX_CHARACTERS = 200_000
SECONDS_PER_PAGE = 120
LONGEST_SIDE = 4000        # larger scans are reduced: slower to read, but not read better
PREVIEW_SIDE = 1600
Image.MAX_IMAGE_PIXELS = MAX_PIXELS


class UnreadableFile(ValueError):
    """The file is of the wrong kind, damaged, too large or empty."""


@dataclass
class Reading:
    """What was read from a file."""
    text: str
    pages: list = field(default_factory=list)  # one JPEG per page
    words: list = field(default_factory=list)  # {start, end, page, box, confidence}

    @property
    def confidence(self):
        """Average confidence of the OCR, from 0 to 100, or None if there was no OCR."""
        return round(sum(w["confidence"] for w in self.words) / len(self.words), 1) if self.words else None


# ---------------------------------------------------------------- image cleaning

def remove_grain(gray, scale):
    return cv2.GaussianBlur(gray, (0, 0), 1.35 * scale)


def even_background(gray):
    """Divide by an estimate of the empty paper: this removes stains and shadows."""
    paper = cv2.medianBlur(cv2.dilate(gray, np.ones((9, 9), np.uint8)), 41)
    return cv2.divide(gray, paper, scale=255)


def remove_lines(gray, scale):
    """Fill in long horizontal lines (folds, rulings), which make the OCR lose whole lines of text."""
    ink = cv2.morphologyEx(255 - gray, cv2.MORPH_OPEN, np.ones((1, int(100 * scale)), np.uint8))
    lines = cv2.dilate((ink > 25).astype(np.uint8), np.ones((5, 1), np.uint8))
    return cv2.inpaint(gray, lines, 3, cv2.INPAINT_TELEA) if lines.any() else gray


def clean_image(page):
    """Return a clean grayscale image in which the text is easier to read for the OCR."""
    gray = cv2.cvtColor(np.asarray(page.convert("RGB")), cv2.COLOR_RGB2GRAY)
    scale = min(1.5, LONGEST_SIDE / max(gray.shape))
    gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    return Image.fromarray(remove_lines(even_background(remove_grain(gray, scale)), scale))


# ---------------------------------------------------------------- reading a page

def read_words(image):
    """Run Tesseract. Return words with their line, box and confidence."""
    try:
        data = pytesseract.image_to_data(image, lang=LANGUAGE, timeout=SECONDS_PER_PAGE,
                                         output_type=pytesseract.Output.DICT)
    except RuntimeError as error:
        raise UnreadableFile("Reading this page took too long") from error
    words = []
    for i, text in enumerate(data["text"]):
        if text.strip():
            words.append({
                "text": text.strip(), "confidence": max(float(data["conf"][i]), 0),
                "line": (data["block_num"][i], data["par_num"][i], data["line_num"][i]),
                "left": data["left"][i], "top": data["top"][i],
                "width": data["width"][i], "height": data["height"][i]})
    return words


def split_lines(words):
    """Group the words of a page into lines."""
    lines = []
    for word in words:
        if not lines or word["line"] != lines[-1][0]["line"]:
            lines.append([])
        lines[-1].append(word)
    return lines


def word_gaps(line):
    """What to write after each word: a tab before a new column, otherwise a space.

    Columns leave an empty space that is much wider than a normal space.
    """
    wide = 1.5 * np.median([w["height"] for w in line])
    return ["\t" if b["left"] - a["left"] - a["width"] > wide else " " for a, b in zip(line, line[1:])]


def line_breaks(lines):
    """What to write after each line: a space, a new line, or an empty line (new paragraph).

    A line on paper ends either because the text reached the margin, and then the sentence
    goes on, or because the writer started a new line. If the first word of the next line would
    still have fitted, the writer started a new line on purpose.
    """
    steps = [after[0]["top"] - before[0]["top"] for before, after in zip(lines, lines[1:])]
    normal_step = np.percentile([s for s in steps if s > 0] or [1], 25)
    right_edge = max((line[-1]["left"] + line[-1]["width"] for line in lines), default=0)
    breaks = []
    for line, after, step in zip(lines, lines[1:], steps):
        room = right_edge - line[-1]["left"] - line[-1]["width"]
        fits = after[0]["width"] + line[-1]["height"] < room
        if step > 1.5 * normal_step or step < 0:
            breaks.append("\n\n")
        elif fits or "\t" in word_gaps(line) + word_gaps(after):
            breaks.append("\n")
        else:
            breaks.append(" ")
    return breaks + ["\n\n"]


def assemble(pages):
    """Join the words of all pages into one text and record the position of each word in it."""
    text, words = "", []
    for number, (page_words, width, height) in enumerate(pages):
        lines = split_lines(page_words)
        for line, line_break in zip(lines, line_breaks(lines)):
            for word, gap in zip(line, word_gaps(line) + [line_break]):
                divided = re.search(r"\w-\s$", text) and word is line[0] and word["text"][0].islower()
                if divided:  # "fale-" at the end of a line and "gnameria" on the next one
                    text = text[:-2]
                    words[-1]["end"] -= 1
                words.append({
                    "start": len(text), "end": len(text) + len(word["text"]), "page": number,
                    "box": [round(word["left"] / width, 4), round(word["top"] / height, 4),
                            round(word["width"] / width, 4), round(word["height"] / height, 4)],
                    "confidence": round(word["confidence"])})
                text += word["text"] + gap
    return text.strip(), words


# ---------------------------------------------------------------- files

def open_image(data):
    """All pages of an image file (a TIFF can have many)."""
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        image = Image.open(io.BytesIO(data), formats=("PNG", "JPEG", "TIFF"))
        if getattr(image, "n_frames", 1) > MAX_PAGES:
            raise UnreadableFile(f"The file has more than {MAX_PAGES} pages")
        return [ImageOps.exif_transpose(frame).convert("RGB") for frame in ImageSequence.Iterator(image)]


def open_pdf(data):
    pdf = pypdfium2.PdfDocument(data)
    if len(pdf) > MAX_PAGES:
        raise UnreadableFile(f"The file has more than {MAX_PAGES} pages")
    pages = []
    for page in pdf:
        # 200 dpi, or less for a page that is extremely large
        scale = min(200 / 72, LONGEST_SIDE / max(page.get_size()))
        pages.append(page.render(scale=scale).to_pil().convert("RGB"))
    return pages


def open_text(data):
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")  # old Windows files
    if "\x00" in text:
        raise UnreadableFile("This is not a text file")
    lines = ("\t".join(" ".join(cell.split()) for cell in line.split("\t")) for line in text.splitlines())
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def preview(page):
    small = page.copy()
    small.thumbnail((PREVIEW_SIDE, PREVIEW_SIDE))
    out = io.BytesIO()
    small.save(out, "JPEG", quality=80)
    return out.getvalue()


def read_file(name, data):
    """Read any supported file. Raises UnreadableFile with a message for the user."""
    suffix = name.lower().rsplit(".", 1)[-1]
    if suffix == "txt":
        reading = Reading(open_text(data))
    elif suffix in ("pdf", "png", "jpg", "jpeg", "tif", "tiff"):
        try:
            images = open_pdf(data) if suffix == "pdf" else open_image(data)
        except UnreadableFile:
            raise
        except (Image.DecompressionBombError, Image.DecompressionBombWarning) as error:
            raise UnreadableFile("The image has too many pixels") from error
        except (OSError, ValueError, SyntaxError, pypdfium2.PdfiumError) as error:
            raise UnreadableFile("The file is damaged or is not what its name says") from error
        pages = []
        for image in images:
            clean = clean_image(image)
            pages.append((read_words(clean), clean.width, clean.height))
        text, words = assemble(pages)
        reading = Reading(text, [preview(image) for image in images], words)
    else:
        raise UnreadableFile("Use a PNG, JPG, TIFF, PDF or TXT file")
    if not reading.text:
        raise UnreadableFile("No text could be read from this file")
    if len(reading.text) > MAX_CHARACTERS:
        raise UnreadableFile("The text is too long for one document")
    return reading
