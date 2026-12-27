# The sample documents

Everything here is **invented** for this project: people, facts, letters and institutions' papers. Some towns and
institutions exist, but the documents do not. The scans are drawn by `scripts/make_samples.py`: paper colour, grain,
blur, skew, shadow, stains, a fold, and the writing on the back showing through.

| | dev | test |
|---|---|---|
| documents | 40 | 30 |
| letters / telegrams | 24 / 2 | 13 / 2 |
| minutes, notices, registers, certificates, receipts | 14 | 15 |
| damage light / medium / heavy | 14 / 19 / 7 | 10 / 15 / 5 |
| questions | 84 | 63 |

- `source/*.txt` holds the text with the correct answers marked inside: `[signor Bellini|PER:Carlo Bellini]`.
- The test set has other people, other places and four fonts that dev does not have. It was frozen before the
  first measurement: `test.sha256` holds the fingerprint of every file, and a test fails if one changes.

## Rules for the answers

- **PER**: people, with the fullest name that the collection gives. **LOC**: towns, countries, rivers, streets.
  **ORG**: institutions with a proper name.
- **DATE**: only dates with a year. A year in words without a month is not marked.
- `[San Lorenzo|?]`: debatable (is a church a place or an institution?). Finding it is neither right nor wrong.
- Questions of kind `words` share words with the document; `meaning` avoid them on purpose; `name` are misspelt names.

Fonts, all from Google Fonts: PT Serif, Crimson Text, Courier Prime, Old Standard, IM Fell English, Cutive Mono,
Libre Bodoni, Libre Baskerville, Petit Formal Script (OFL), Special Elite and Homemade Apple (Apache 2.0). They are
downloaded only if you draw the scans again.
