# Archive Explorer

A local web application that turns scanned Italian documents into a described, searchable archive.
The program reads the scans and makes suggestions; **the archivist decides**, and both stay clearly apart.

![A letter with its scan, its text, and the names to check](docs/documents.png)

Dashed lines are pencil: suggested by the program. Full lines are ink: confirmed by a person.

## What it does

1. **Reads scans** (PNG, JPG, TIFF, PDF, TXT): cleans the image with OpenCV, reads it with Tesseract, and remembers
   where every word is. Click a word in the text to see it on the scan, and the other way round.
2. **Finds people, places, institutions and dates** with rules for archival formulas and a spaCy language model.
   Each name says how it was found. It reads `12-III-1912`, `8 8bre 1874` and dates written in words.
3. **Links names**: "signor Bellini", "Bellini Carlo" and a misread "Carlo Belllni" become one person. If two people
   fit equally well it chooses nobody and asks.
4. **Is made for checking**: accept, reject, change, merge or separate names, correct the text, with mouse or
   keyboard. Corrections survive when the text is read again, and a history says who did what.
5. **Suggests an ISAD(G) description** for each document, with the reason and the place on the scan it comes from.
6. **Searches by meaning**: "matrimonio in chiesa" finds "mi sposo a settembre", and says why. Filters by year, type,
   name and state of review, a timeline, and a network of names.
7. **Exports** to EAD3, RiC-O 1.1 and CSV. Values that nobody has checked are declared in the file, or left out.

It runs on your computer, without internet, accounts or API keys. The page is in Italian and English.

| Description with sources | Network | Phone |
|---|---|---|
| ![](docs/description.png) | ![](docs/network.png) | <img src="docs/phone.png" width="220"> |

## Run it

You need Python 3.12 or 3.13 and Tesseract with Italian (`apt install tesseract-ocr tesseract-ocr-ita`).

    pip install -r requirements.txt
    python -m scripts.load_samples      # 40 invented documents, about 15 seconds
    python -m archive_explorer          # then open http://127.0.0.1:8000

Your archive is one file, `archive.db` (choose another with the variable `ARCHIVE_DB`): copy it to make a backup.
The API documentation is at `/docs` (only this page needs the internet).

Tests: `pip install -r requirements-dev.txt`, `playwright install chromium`, `python -m pytest`. GitHub Actions runs
them on every push, with Python 3.12 and 3.13. A Dockerfile is included, but it has not been tried yet.

## Results

**All documents are invented and the scans are drawn by a program.** The documents and the rules have the same
author, so these numbers are optimistic. Real archives have handwriting, damaged paper and formulas that the rules do
not know.

The rules were developed on 40 documents (dev). The 30 test documents have other people, places and four other fonts.
They were frozen before the first measurement and scored once. "Version 1" is the first draft of this project on the same
test scans.

**The test scores were measured before the latest two changes to the rules**: greetings such as "Illustre" and "Spett."
are no longer taken for names, and names such as "Riccardo Dell'Acqua" are no longer cut at the apostrophe. Both mistakes
were seen in the test set, so the test set is no longer untouched for the current version, and it has not been scored
again. The dev scores are the same before and after the changes.

| | dev | **test** | test, 95% interval | version 1, test |
|---|---|---|---|---|
| OCR, wrong characters | 0.4% | **2.2%** | 0–6% | 6.9% |
| People, F1 | 0.95 | **0.93** | 0.84–0.99 | 0.59 |
| Places, F1 | 0.97 | **0.91** | 0.83–0.96 | 0.64 |
| Institutions, F1 | 0.94 | **0.80** | 0.64–0.93 | 0.13 |
| Dates, F1 | 0.97 | **0.94** | 0.86–1.00 | 0.50 |
| Suggested type / date / creator, correct | .98 / .95 / .95 | **.93 / .93 / .83** | | – |
| Search with words of the document, MRR | 0.99 | **1.00** | | 0.83 |
| Search with other words, MRR | 0.55 | **0.50** | 0.37–0.64 | 0.30 |

F1 joins "how many found names are right" and "how many right names are found", after linking. MRR is 1 when the right
document is always first and 0.5 when it is typically second. Reproduce with `python -m scripts.evaluate`
(`--split test`, `--stress`); the full output is in [docs/results](docs/results).

**What each part adds** (test set):

| | with it | without it |
|---|---|---|
| Removing grain (wrong characters) | 2.2% | 19.8% |
| Evening the background | 2.2% | 50.1% |
| Removing long lines and folds | 2.2% | 4.0% |
| Rules for names (F1 people / places / institutions) | .93 / .91 / .80 | .81 / .69 / .21 |
| Language model for names | .93 / .91 / .80 | .70 / .69 / .81 |
| Linking of names (F1 people) | .93 | .78 |
| Similar words in search (MRR) | .76 | .57 (exact words, BM25) |

**Where it fails**

- **Handwriting: not supported.** In a font that looks like quick handwriting, 30 to 45% of the characters are wrong.
- Search with completely different words finds the right document first only 1 time out of 3 (in the first three results:
  6 times out of 10). "Sciopero per l'orario
  di lavoro" does not find "le operaie chiedono le otto ore": single word vectors do not understand a sentence.
- Three quarters of the OCR errors in the test set come from one register, read column by column instead of row by row.
- Names: "Congregazione di Carità di Casalmaggiore" is taken whole, town included. The model takes
  Messina, the town, for an institution.
- A grandfather and a grandson with the same name become one person until an archivist separates them.

**Do the warnings help?** Words with OCR confidence below 90 are underlined. In the test set they are 6% of the words and
contain 17 of the 18 wrong ones. Names marked with "?" are wrong 19% of the time, the others 7.5%: useful to decide where
to start, not a reason to skip the rest.

**Speed** (2 processor cores, texts made from the dev set, [details](docs/results/speed.txt)): a sample scan takes 0.3 s
to read and a full A4 page at 300 dpi 1.3 s. With 1,000 documents a search takes 16 ms and saving a decision 60 ms; with
5,000, 60 ms and 0.3 s. The first linking of 5,000 documents takes 2.3 s.

## Design decisions, and the evidence

- **A light blur instead of a strong denoiser.** Version 1 used non-local means, which erased faint letters: 5.2% wrong
  characters on dev against 0.4%, and cleaning took 18 times longer. The grain in the samples is random noise, which
  suits a blur: this must be tested again on real scans.
- **Rules before the model.** spaCy was trained on modern sentences. It reads "Il maestro Ferrara" as a town and finds
  nothing in capitals or in registers.
- **Never guess between two people.** A wrong link is harder to notice than a missing one.
- **One search score instead of two rankings.** For every word of the question: is it in the document, or something
  similar? Plus 30% for the general topic. On dev it was slightly better than joining BM25 and vectors by rank (0.78 and
  0.75, within the noise), it is simpler, and it can explain each result. About 60 variants were compared on 84
  questions, so the dev score is a little lucky.
- **The small language model.** The large one (568 MB against 42 MB) gave the same results on dev, apart from two
  institutions.
- **Decisions are stored apart from the results.** The program can read everything again with better rules
  (`python -m archive_explorer --reindex`) without touching what a person decided.
- **SQLite and memory, no search server.** Enough for thousands of documents, and nothing to install.
- **Standards are tested, not declared.** EAD3 files are validated with the official XML schema. RiC-O files are checked
  against the classes, properties, domains and ranges of the official ontology, version 1.1. A person who is only named
  in a document is exported as its subject, the nearest relation in RiC-O.

## Limits

- No login: one archivist, on their own computer. Do not put it on a public server.
- One file is one document, in one series of one fonds. There are no deeper levels.
- The original file is not kept, only its SHA-256 fingerprint and a smaller image. This is not a preservation system.
- The OCR and the rules are for Italian only.

## Structure

    archive_explorer/
      ocr.py         image cleaning, Tesseract, position of every word
      dates.py       dates, also in words and old forms
      names.py       first names, titles, capital letters (lists in data/)
      extract.py     rules and language model: where are the names?
      linking.py     who is who?
      describe.py    suggestions for the ISAD(G) fields
      search.py      search by meaning and by words
      review.py      moves decisions to the corrected text
      archive.py     brings everything together; database.py has the SQLite tables
      export.py      EAD3, RiC-O, CSV
      api.py         REST API (FastAPI)
      static/        web page in plain JavaScript, no build step
    scripts/         samples, evaluation, benchmark
    samples/         invented documents with the correct answers
    tests/           302 tests, 17 of them in a real browser
    docs/            results and screenshots

## Sources and licences

The code is under the [MIT licence](LICENSE).

Documents: invented for this project. Fonts of the page: Alegreya and Alegreya Sans (OFL). `tests/data` has the EAD3
schema (Society of American Archivists, CC0) and a list of terms taken from RiC-O 1.1 (International Council on Archives,
CC BY 4.0).
