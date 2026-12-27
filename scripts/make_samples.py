"""Draw the invented documents as old, damaged scans.

Usage: python -m scripts.make_samples
The images are already in the repository: you only need this to change them.
Fonts come from Google Fonts (all under the OFL or Apache licence).
"""
import random
from urllib.request import urlretrieve

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .corpus import SAMPLES, read

FONT_FOLDER = SAMPLES / "fonts"
FONT_URL = "https://raw.githubusercontent.com/google/fonts/main/"
FONTS = {  # name in the corpus: (file, size in pixels)
    "PTSerif": ("ofl/ptserif/PT_Serif-Web-Regular.ttf", 32),
    "CrimsonText": ("ofl/crimsontext/CrimsonText-Regular.ttf", 36),
    "CourierPrime": ("ofl/courierprime/CourierPrime-Regular.ttf", 31),
    "OldStandard": ("ofl/oldstandardtt/OldStandard-Regular.ttf", 35),
    "IMFellEnglish": ("ofl/imfellenglish/IMFeENrm28P.ttf", 36),
    "SpecialElite": ("apache/specialelite/SpecialElite-Regular.ttf", 31),
    "CutiveMono": ("ofl/cutivemono/CutiveMono-Regular.ttf", 32),
    "LibreBodoni": ("ofl/librebodoni/LibreBodoni%5Bwght%5D.ttf", 32),
    "LibreBaskerville": ("ofl/librebaskerville/LibreBaskerville%5Bwght%5D.ttf", 28),
    # Looks like handwriting. Only used to show where the OCR stops working.
    "HomemadeApple": ("apache/homemadeapple/HomemadeApple-Regular.ttf", 32),
    "PetitFormalScript": ("ofl/petitformalscript/PetitFormalScript-Regular.ttf", 32),
}
#          darkness of ink, blur, grain, skew, stains, text showing through, jpeg quality
DAMAGE = {
    1: dict(ink=(40, 70), blur=0.8, grain=7, skew=0.6, stains=0, ghost=0.0, quality=62),
    2: dict(ink=(65, 100), blur=1.1, grain=11, skew=1.5, stains=2, ghost=0.10, quality=55),
    3: dict(ink=(85, 125), blur=1.6, grain=15, skew=2.5, stains=4, ghost=0.18, quality=45),
}
WIDTH, MARGIN, PAPER = 1240, 105, 228


def load_font(name):
    path, size = FONTS[name]
    file = FONT_FOLDER / path.rsplit("/", 1)[-1]
    if not file.exists():
        FONT_FOLDER.mkdir(parents=True, exist_ok=True)
        urlretrieve(FONT_URL + path, file)
    return ImageFont.truetype(str(file), size)


def wrap(text, font, width):
    """Break the text into lines. Lines with tabs are table rows and stay whole."""
    lines = []
    for paragraph in text.split("\n"):
        if "\t" in paragraph:
            lines.append(paragraph)
            continue
        line = ""
        for word in paragraph.split():
            if line and font.getlength(f"{line} {word}") > width:
                lines.append(line)
                line = word
            else:
                line = f"{line} {word}".strip()
        lines.append(line)
    return lines


def draw_text(text, font, rng, ink):
    lines = wrap(text, font, WIDTH - 2 * MARGIN)
    step = int(font.size * 1.6)
    page = Image.new("L", (WIDTH, max(640, 2 * MARGIN + step * len(lines))), PAPER)
    draw = ImageDraw.Draw(page)
    # Every column of a table is as wide as its longest cell.
    rows = [line.split("\t") for line in lines if "\t" in line]
    widths = [max((font.getlength(row[i]) for row in rows if i < len(row)), default=0) + 38
              for i in range(max(map(len, rows), default=0))]
    for number, line in enumerate(lines):
        x, shade = MARGIN, rng.randint(*ink)
        for i, cell in enumerate(line.split("\t")):
            draw.text((x, MARGIN + number * step), cell, font=font, fill=shade)
            x += widths[i] if "\t" in line else 0
    return page


def scan(text, font_name, level, seed):
    """Draw the text, then age it: stains, shadow, faded ink, skew, blur and grain."""
    damage, rng, noise = DAMAGE[level], random.Random(seed), np.random.default_rng(seed)
    font = load_font(font_name)
    page = draw_text(text, font, rng, damage["ink"])
    if damage["ghost"]:  # the writing on the back of the sheet
        back = page.transpose(Image.FLIP_LEFT_RIGHT).filter(ImageFilter.GaussianBlur(3))
        back = back.transform(back.size, Image.AFFINE, (1, 0, 40, 0, 1, -23), fillcolor=PAPER)
        page = Image.fromarray(np.minimum(np.asarray(page), PAPER - damage["ghost"] * (
            PAPER - np.asarray(back, dtype=float))).astype("uint8"))
    page = page.rotate(rng.uniform(-1, 1) * damage["skew"], fillcolor=PAPER, resample=Image.BICUBIC)
    page = page.filter(ImageFilter.GaussianBlur(damage["blur"]))

    height, width = page.height, page.width
    light = np.ones((height, width))
    y, x = np.mgrid[0:height, 0:width]
    if level > 1:  # darker towards one side
        light -= 0.09 * level * (x / width if rng.random() < 0.5 else 1 - x / width)
    for _ in range(damage["stains"]):
        cx, cy, radius = rng.uniform(0, width), rng.uniform(0, height), rng.uniform(70, 190)
        distance = np.hypot(x - cx, (y - cy) * rng.uniform(0.7, 1.4)) / radius
        light -= rng.uniform(0.08, 0.2) * np.clip((1.15 - distance) / 0.3, 0, 1)  # soft edge
    if level == 3:  # a fold across the sheet
        fold = int(height * rng.uniform(0.35, 0.65))
        light[fold - 2:fold + 2] -= 0.25
    grain = noise.normal(0, damage["grain"], (height, width))
    gray = np.clip(np.asarray(page, dtype=float) * light + grain, 0, 255)[..., None]
    return Image.fromarray((gray * np.array([1.0, 0.96, 0.87])).astype("uint8"))


def main():
    for split, first_seed in (("dev", 0), ("test", 1000)):
        for seed, sample in enumerate(read(split), start=first_seed):
            sample.image.parent.mkdir(parents=True, exist_ok=True)
            scan(sample.text, sample.font, sample.level, seed).save(
                sample.image, quality=DAMAGE[sample.level]["quality"])
        print(f"{split}: {len(read(split))} scans written")


if __name__ == "__main__":
    main()
