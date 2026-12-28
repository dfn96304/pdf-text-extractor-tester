# PDF text extractor tester

[Open the test PDF](examples/cases.pdf) · [Expected text and settings](examples/cases.json)

900 labeled samples across 60 bookmarked pages. The same 300 Lorem Ipsum lines appear in three blocks, with 15 rows per page. Each teal label shows a stable case ID, test family, parameters and font. The sample below it has its own graphics state. Look for the first row where words run together or individual letters start splitting.

| Pages | IDs | Size |
| --- | --- | --- |
| 1–20 | C001–C300 | Original suite, mostly 10 pt |
| 21–40 | C301–C600 | 5 pt Helvetica |
| 41–60 | C601–C900 | 20 pt Helvetica |

Add 20 or 40 to a page number to compare the same sweep. For the TJ sweep, open pages 5, 25 and 45. C067, C367 and C667 use the same words and TJ=-125, giving physical gaps of 1.25, 0.625 and 2.5 pt respectively. Tw and Tc stay fixed in points. Compare at the same zoom because the 20 pt pages are wider to accommodate long lines.

The added blocks use Helvetica throughout except for the mixed-font probe, which keeps alternating faces. The control, split and encoding pages repeat their parameter sets with different text at the block's fixed size. The simulated OCR image scales with the hidden text.

For example, C067 uses `TJ=-125` with 10 pt Helvetica. The PDF advances 1.25 pt between words without drawing a space. In a local run Poppler 25.03.0 with `-layout` recovered the boundaries and PyMuPDF 1.26.6 with default text extraction merged words. Both recovered C068 at 1.5 pt. These are observations on these samples, not universal thresholds.

## Run

Use Python 3.10+ and install Poppler separately if you want to run the example extractor. Substitute your own extractor by saving its UTF-8 output to extracted.txt.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python tester.py generate
pdftotext -layout out/cases.pdf extracted.txt
python tester.py check extracted.txt
python -m unittest -v
```

Generation writes out/cases.pdf and out/cases.json. Use `--seed 123` to change the words while keeping the same parameters, and `--out DIR` to change the destination. Always score with the matching manifest. To use the bundled PDF directly, run

```sh
python tester.py check extracted.txt --manifest examples/cases.json --report results.csv
```

## Isolate extraction from reading order

The combined parser expects each C### label, a pipe, then the sample, in reading order. If the extractor rearranges labels or removes pipes, use separate files. This also works for extractors that return only the sample text.

```sh
python tester.py generate --single
mkdir -p out/text
for f in out/single/*.pdf; do
  pdftotext "$f" "out/text/$(basename "$f" .pdf).txt"
done
python tester.py check out/text --report single.csv
```

The optional PDFs contain only the probe. Their filenames carry the IDs.

## Read the CSV

Each row includes expected and actual text, label, page, status, lost boundaries and extra boundaries. The scorer compares non-whitespace characters first, then measures whitespace positions between characters. Runs of whitespace, newlines and nonbreaking spaces count as a single boundary. Zero-width space U+200B counts as a content change. Inspect the raw actual column for exact characters.

- **ok** means all word boundaries match.
- **merged**, **split** and **both** indicate missing, extra or both kinds of boundaries.
- **content** means characters changed or reading order broke. Boundary counts are left blank.
- **missing** indicates an absent file, missing or duplicate ID, or missing delimiter. **empty** indicates a blank sample.

Use `--strict` to exit 1 on any mismatch. Some probes deliberately provide no visual or encoded word boundaries, so a perfect score is neither expected nor a conformance criterion. Wording varies by case. Re-run with other seeds to check whether a result depends on the letters.

## Test matrix

The table gives page numbers in the original block. Each page holds 15 rows. The common gap sweep uses 0, 10, 25, 50, 75, 100, 125, 150, 175, 200, 225, 250, 300, 400 and 600 thousandths of an em. Negative TJ adjustments move text forward.

| Pages | Family | What varies |
| --- | --- | --- |
| 1 | control | Literal spaces across three standard fonts and five sizes |
| 2–4 | Tw, Tc, Tz | Word spacing, character spacing and horizontal scale |
| 5–9 | TJ, Td, Tm, glyph, BT | Numeric advances, relative and absolute positioning, individual glyphs and separate text objects |
| 10–11 | justify, kern | Alternating word gaps and within-word adjustments |
| 12–13 | scaledTJ, matrix | Text scale versus graphics transform with the same TJ adjustment |
| 14–15 | mixed, split | Font switches per word and literal strings fragmented across Tj calls |
| 16 | encoding | Code 01 draws /space with absent, normal, nonbreaking, thin or zero-width Unicode mapping |
| 17 | metrics | Declared space widths from 1 to 1200 thousandths of an em |
| 18 | ActualText | Marked content supplies the intended text over a TJ sweep |
| 19 | ocr | Raster text with independently spaced invisible text (Tr 3), simulating an OCR layer |
| 20 | combined | TJ sweep with Tc and Tz applied together |

Spacing and width extremes are intentional. The OCR page tests an existing hidden layer without running OCR. To diagnose downstream cleanup, score the raw extraction and the processed text separately. The suite focuses on horizontal Latin text and does not exhaust PDF features such as vertical writing or complex shaping.
