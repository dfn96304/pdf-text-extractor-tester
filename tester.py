"""Generate labeled PDF word-boundary probes and score UTF-8 extractions."""
import argparse
import csv
import json
import random
import re
from collections import Counter
from pathlib import Path

import reportlab
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfdoc
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

WORDS = """lorem ipsum dolor sit amet elit sed do eius tempor ut labore et dolore
magna aliqua enim ad minim veniam quis sunt nisi ex ea urna duis aute irure
esse velit illum est nulla erat vitae felis proin odio quam ante arcu nunc
vel leo mi lacus orci justo massa donec eget metus nibh porta sem purus""".split()
GAPS = [0, 10, 25, 50, 75, 100, 125, 150, 175, 200, 225, 250, 300, 400, 600]
SCALES = [35, 45, 50, 60, 70, 80, 90, 95, 100, 105, 110, 125, 140, 160, 200]
FONTS = ["Helvetica", "Times-Roman", "Courier"]
GROUPS = {
    "control": [7, 9, 11, 13, 16] * 3,
    "Tw": [-2.7, -2.5, -2, -1.5, -1, -.5, 0, .25, .5, 1, 2, 4, 6, 9, 14],
    "Tc": [-.8, -.6, -.4, -.2, 0, .1, .2, .4, .6, .8, 1, 1.5, 2, 3, 4],
    "Tz": SCALES,
    "TJ": GAPS,
    "Td": GAPS,
    "Tm": GAPS,
    "glyph": GAPS,
    "BT": GAPS,
    "justify": GAPS,
    "kern": GAPS,
    "scaledTJ": SCALES,
    "matrix": SCALES,
    "mixed": GAPS,
    "split": [1, 2, 3, 4, 5] * 3,
    "encoding": ["none", "0020", "00A0", "2009", "200B"] * 3,
    "metrics": [1, 50, 100, 150, 200, 250, 278, 300, 350, 400, 500, 600, 750, 900, 1200],
    "ActualText": GAPS,
    "ocr": GAPS,
    "combined": GAPS,
}


def case_block(seed, block, fixed_size):
    rng = random.Random(seed)
    for page, (group, values) in enumerate(GROUPS.items(), 1):
        for i, v in enumerate(values):
            font, size = "Helvetica", 10
            if group in ("control", "split"):
                font = FONTS[i // 5]
            if group == "control":
                size = v
            if group == "encoding":
                size = [8, 11, 14][i // 5]
            if group == "mixed":
                font = "alternating"
            if fixed_size:
                size = fixed_size
                if group != "mixed":
                    font = "Helvetica"
                if group == "control":
                    v = size
            words = ["Lorem", "ipsum", *rng.sample(WORDS[2:], 6)]
            label = f"gap={v}/1000em"
            if group in ("Tw", "Tc", "Tz"):
                label = f"{group}={v}" + ("%" if group == "Tz" else "pt")
            elif group in ("scaledTJ", "matrix"):
                op = "Tz" if group == "scaledTJ" else "cmX"
                label = f"{op}={v}% TJ=-200"
            elif group == "control":
                label = "literal spaces"
            elif group == "split":
                label = f"chunk={v}"
            elif group == "encoding":
                label = f"code=01 ToUnicode={v}"
            elif group == "metrics":
                label = f"spaceWidth={v}/1000em"
            elif group == "justify":
                label = f"TJ=-{v}/-300 alternating"
            elif group == "kern":
                label = f"TJ=-{v} inside words"
            elif group == "combined":
                label = f"TJ=-{v} Tc=0.6pt Tz=75%"
            elif group in ("TJ", "ActualText", "ocr"):
                label = f"TJ=-{v}"
            sheet = page + block * len(GROUPS)
            number = (sheet - 1) * 15 + i + 1
            yield dict(id=f"C{number:03}", page=sheet, row=i + 1, group=group,
                       value=v, font=font, size=size, text=" ".join(words),
                       label=f"C{number:03} {group} {label} {font} {size}pt |")


def cases(seed=42):
    # Replay identical strings and parameter values so size comparisons are paired.
    for block, size in enumerate((None, 5, 20)):
        yield from case_block(seed, block, size)


def page_width(case):
    # Preserve the physical point size even at 200% horizontal scaling.
    if case["size"] != 20:
        return 720
    return 1280 if case["group"] in ("Tz", "scaledTJ", "matrix", "kern") else 900


def custom_font(c, group, v):
    """Make code 01 draw /space, or override the declared width of code 20."""
    key = f"Probe{group}{v}"
    doc = c._doc
    fonts = doc.idToObject["BasicFonts"].dict
    if key in fonts:
        return "/" + key
    f = pdfdoc.PDFType1Font()
    f.Name, f.BaseFont = key, "Helvetica"
    f.Encoding = pdfdoc.PDFName("WinAnsiEncoding")
    if group == "metrics":
        f.FirstChar, f.LastChar = 32, 126
        f.Widths = pdfdoc.PDFArray([v] + [round(stringWidth(chr(i), "Helvetica", 1000))
                                         for i in range(33, 127)])
    else:
        f.Encoding = pdfdoc.PDFDictionary(dict(
            BaseEncoding=f.Encoding, Differences=pdfdoc.PDFArray([1, "/space"])))
        if v != "none":
            cmap = f"""/CIDInit /ProcSet findresource begin
12 dict begin begincmap
/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def
/CMapName /{key} def /CMapType 2 def
1 begincodespacerange <00> <FF> endcodespacerange
1 beginbfrange <20> <7E> <0020> endbfrange
1 beginbfchar <01> <{v}> endbfchar
endcmap CMapName currentdict /CMap defineresource pop end end"""
            f.ToUnicode = doc.Reference(pdfdoc.PDFStream(content=cmap.encode()))
    fonts[key] = doc.Reference(f)
    return "/" + key


def raster(c, text, y, size):
    path = Path(reportlab.__file__).parent / "fonts" / "Vera.ttf"
    font = ImageFont.truetype(str(path), 4 * size)
    img = Image.new("L", (int(font.getlength(text)) + 8, 6 * size), 255)
    ImageDraw.Draw(img).text((2, 4 * size), text, font=font, fill=0, anchor="ls")
    c.drawImage(ImageReader(img), 31.5, y - size / 2, img.width / 4, img.height / 4)


def sample(c, case, y):
    group, v, text = case["group"], case["value"], case["text"]
    size, font = case["size"], case["font"]
    name = c._doc.getInternalFontName(FONTS[0] if group == "mixed" else font)
    if group in ("encoding", "metrics"):
        name = custom_font(c, group, v)
    if group == "ocr":
        raster(c, text, y, size)
    c.saveState()
    c.translate(32, y)
    c.setFillColorRGB(.08, .14, .22)
    if group == "matrix":
        c.scale(v / 100, 1)
    if group == "ActualText":
        c.addLiteral(f"/Span << /ActualText ({text}) >> BDC")
    # All generated words are ASCII letters, safe inside PDF literal strings.
    start = f"BT {name} {size} Tf"
    emit = c.addLiteral
    emit(start)
    words = text.split()
    if group in ("Td", "Tm", "BT", "glyph", "mixed"):
        x = previous = 0
        for i, word in enumerate(words):
            face = FONTS[i % 3] if group == "mixed" else font
            if group == "mixed":
                emit(f"{c._doc.getInternalFontName(face)} {size} Tf")
            if group == "BT" and i:
                emit("ET " + start)
            for part in word if group == "glyph" else [word]:
                if group == "Td":
                    emit(f"{x - previous:.4f} 0 Td")
                else:
                    emit(f"1 0 0 1 {x:.4f} 0 Tm")
                emit(f"({part}) Tj")
                previous = x
                x += stringWidth(part, face, size)
            x += size * v / 1000
    elif group == "split":
        for i in range(0, len(text), v):
            emit(f"({text[i:i+v]}) Tj")
    elif group in ("TJ", "scaledTJ", "matrix", "justify", "kern", "ActualText", "ocr", "combined"):
        gap = v
        if group in ("scaledTJ", "matrix"):
            gap = 200
        if group == "scaledTJ":
            emit(f"{v} Tz")
        if group == "ocr":
            emit("3 Tr")
        if group == "combined":
            emit("0.6 Tc 75 Tz")
        parts = []
        for i, word in enumerate(words):
            if i:
                if group == "kern":
                    parts.append("( )")
                else:
                    parts.append(str(-300 if group == "justify" and i % 2 == 0 else -gap))
            if group == "kern":
                word = f") {-v} (".join(word)
            parts.append(f"({word})")
        emit("[" + " ".join(parts) + "] TJ")
    elif group == "encoding":
        emit(f"<{text.replace(' ', chr(1)).encode().hex()}> Tj")
    else:
        if group in ("Tw", "Tc", "Tz"):
            emit(f"{v} {group}")
        emit(f"({text}) Tj")
    emit("ET")
    if group == "ActualText":
        emit("EMC")
    c.restoreState()


def generate(out, seed, single):
    out.mkdir(parents=True, exist_ok=True)
    records = list(cases(seed))
    pdf = Canvas(str(out / "cases.pdf"), pagesize=(720, 880), invariant=1, pageCompression=1)
    pdf.setTitle("Word spacing probes")
    for case in records:
        i = case["row"] - 1
        width = page_width(case)
        if not i:
            pdf.setPageSize((width, 880))
            title = case["group"]
            if case["size"] in (5, 20):
                title += f" ({case['size']} pt)"
            pdf.bookmarkPage(case["id"])
            pdf.addOutlineEntry(title, case["id"])
        y = 832 - i * 56
        pdf.setFillColorRGB(.88, .92, .94)
        pdf.rect(32, y - 13, width - 64, .6, fill=1, stroke=0)
        pdf.setFillColorRGB(.02, .38, .41)
        pdf.setFont("Courier-Bold", 9)
        pdf.drawString(32, y + (22 if case["size"] == 20 else 18), case["label"])
        sample(pdf, case, y)
        if i == 14:
            pdf.showPage()
        if single:
            folder = out / "single"
            folder.mkdir(exist_ok=True)
            one = Canvas(str(folder / (case["id"] + ".pdf")), pagesize=(width, 70), invariant=1)
            sample(one, case, 32)
            one.save()
    pdf.save()
    (out / "cases.json").write_text(json.dumps(records, indent=2) + "\n", encoding="utf8")


def boundaries(text):
    """Offsets in the whitespace-free string with whitespace before them."""
    positions = set()
    offset = 0
    for ch in text.strip():
        if ch.isspace():
            positions.add(offset)
        else:
            offset += 1
    return positions


def score(expected, actual):
    if actual is None:
        return "missing", None, None
    if not actual.strip():
        return "empty", None, None
    if "".join(actual.split()) != "".join(expected.split()):
        return "content", None, None
    want, got = boundaries(expected), boundaries(actual)
    lost, extra = len(want - got), len(got - want)
    status = "both" if lost and extra else "merged" if lost else "split" if extra else "ok"
    return status, lost, extra


def parse(raw):
    found = {}
    chunks = re.split(r"(C[0-9]{3})", raw)
    for key, block in zip(chunks[1::2], chunks[2::2]):
        _, separator, body = block.partition("|")
        found[key] = body.strip() if separator and key not in found else None
    return found


def check(source, manifest, report):
    records = json.loads(manifest.read_text(encoding="utf8"))
    if source.is_dir():
        found = {p.stem: p.read_text(encoding="utf8") for p in source.glob("C???.txt")}
    else:
        found = parse(source.read_text(encoding="utf8"))
    counts = Counter()
    with report.open("w", newline="", encoding="utf8") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "page", "group", "label", "status", "lost", "extra",
                         "expected", "actual"])
        for case in records:
            key = case["id"]
            body = found.get(key)
            status, lost, extra = score(case["text"], body)
            counts[status] += 1
            writer.writerow([key, case["page"], case["group"], case["label"], status,
                             lost, extra, case["text"], body])
    print(f"{report} ({len(records)} cases)", dict(counts))
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    gen = commands.add_parser("generate", help="write cases.pdf and cases.json")
    gen.add_argument("--out", type=Path, default=Path("out"))
    gen.add_argument("--seed", type=int, default=42)
    gen.add_argument("--single", action="store_true", help="also create 900 unlabeled PDFs")
    test = commands.add_parser("check", help="score a text file or directory of C###.txt files")
    test.add_argument("source", type=Path)
    test.add_argument("--manifest", type=Path, default=Path("out/cases.json"))
    test.add_argument("--report", type=Path, default=Path("report.csv"))
    test.add_argument("--strict", action="store_true", help="exit 1 for any mismatch")
    args = parser.parse_args()
    if args.command == "generate":
        generate(args.out, args.seed, args.single)
    else:
        counts = check(args.source, args.manifest, args.report)
        if args.strict and set(counts) != {"ok"}:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
