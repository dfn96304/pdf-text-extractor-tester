import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import tester


class Tests(unittest.TestCase):
    def test_matrix(self):
        rows = list(tester.cases())
        self.assertEqual(len(rows), 900)
        self.assertEqual(len({r["text"] for r in rows}), 300)
        self.assertEqual(rows, list(tester.cases()))
        self.assertEqual([r["id"] for r in rows], [f"C{i:03}" for i in range(1, 901)])
        self.assertEqual({len(v) for v in tester.GROUPS.values()}, {15})
        raw = "\n".join(r["label"] + "\n" + r["text"] for r in rows)
        self.assertEqual(tester.parse(raw), {r["id"]: r["text"] for r in rows})

    def test_size_blocks(self):
        rows = list(tester.cases(seed=17))
        for block, size in enumerate((5, 20), 1):
            for i, original in enumerate(rows[:300]):
                row = rows[block * 300 + i]
                self.assertEqual(row["page"], original["page"] + block * 20)
                self.assertEqual(row["size"], size)
                self.assertIn(f"{size}pt |", row["label"])
                for key in ("group", "text", "row"):
                    self.assertEqual(row[key], original[key])
                if row["group"] != "mixed":
                    self.assertEqual(row["font"], "Helvetica")
                if row["group"] != "control":
                    self.assertEqual(row["value"], original["value"])

    def test_boundaries(self):
        for body, result in [
            ("ab\u00a0 cd\nef", ("ok", 0, 0)),
            ("abcdef", ("merged", 2, 0)),
            ("a b cd ef", ("split", 0, 1)),
            ("abc d ef", ("both", 1, 1)),
            ("ab cd", ("content", None, None)),
            ("", ("empty", None, None)),
            (None, ("missing", None, None)),
        ]:
            self.assertEqual(tester.score("ab cd ef", body), result)

    def test_markers(self):
        self.assertEqual(tester.parse("C001 Tw\n| abc\nC002 no delimiter"),
                         {"C001": "abc", "C002": None})
        self.assertIsNone(tester.parse("C001 | a C001 | b")["C001"])

    @unittest.skipUnless(shutil.which("pdftotext"), "requires Poppler")
    def test_poppler(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            tester.generate(out, 42, False)
            raw = subprocess.check_output(["pdftotext", "-layout", str(out / "cases.pdf"), "-"])
            parsed = tester.parse(raw.decode())
            for row in tester.cases():
                body = parsed[row["id"]]
                self.assertTrue(body)
                if row["group"] == "control":
                    self.assertEqual(tester.score(row["text"], body)[0], "ok")


if __name__ == "__main__":
    unittest.main()
