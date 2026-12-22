"""Tests for daily_texts.py. Run from the repository root:

    python3 -m unittest discover -s tools -v
"""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import daily_texts as dtx  # noqa: E402

REPO = dtx.REPO_ROOT


def parse_text(text: str, name="2025.txt") -> dtx.ParseResult:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / name
        path.write_text(text, encoding="utf-8")
        return dtx.parse_file(path)


def make_year(year=2025, loose=True, overrides=None) -> str:
    """A complete, valid source file for a whole year, in either layout."""
    import datetime as dt
    overrides = overrides or {}
    gap = "\n" if loose else ""
    out = []
    day = dt.date(year, 1, 1)
    while day.year == year:
        n = day.timetuple().tm_yday
        if n in overrides:
            out.append(overrides[n])
        else:
            wd, mon = dtx.WEEKDAYS[day.weekday()], dtx.MONTHS[day.month - 1]
            out.append(
                f"{wd}, {mon} {day.day} — Psalm {n % 150 + 1}\n"
                f"Genesis {n % 50 + 1}:1–10; Matthew {n % 28 + 1}:1–5\n{gap}"
                f"The Lord is my shepherd, I shall not want. Psalm 23:1\n{gap}"
                f"I am the good shepherd. John 10:11\n{gap}"
                f"Good Shepherd, lead us today and every day in your paths. Amen.\n")
        day += dt.timedelta(days=1)
    return ("\n\n" if loose else "\n").join(out)


class RealSourceFiles(unittest.TestCase):
    """Every year we have must parse cleanly from the file exactly as it was received."""

    def test_every_year_parses_without_errors(self):
        files = sorted((REPO / "source").glob("*.txt"))
        self.assertTrue(files, "no files in source/")
        for path in files:
            with self.subTest(path.name):
                result = dtx.parse_file(path)
                self.assertEqual(result.year, int(path.stem))
                self.assertEqual(result.errors, [])
                leap = result.year % 4 == 0
                self.assertEqual(len(result.days), 366 if leap else 365)
                for items in result.days.values():
                    kinds = [it[0] for it in items]
                    for kind in ("dateVerse", "watchD", "docT", "prayer"):
                        self.assertEqual(kinds.count(kind), 1, (result.year, items))

    def test_published_data_matches_the_parser(self):
        """data/*.json must be exactly what the parser makes from source/ (no hand edits)."""
        with tempfile.TemporaryDirectory() as tmp:
            for path in sorted((REPO / "source").glob("*.txt")):
                dtx.write_year(dtx.parse_file(path), Path(tmp))
            dtx.write_index(Path(tmp))
            for built in sorted(Path(tmp).glob("*.json")):
                with self.subTest(built.name):
                    published = REPO / "data" / built.name
                    self.assertTrue(published.exists(), f"data/{built.name} is missing")
                    self.assertEqual(json.loads(published.read_text("utf-8")),
                                     json.loads(built.read_text("utf-8")),
                                     f"data/{built.name} is out of date: run python3 tools/daily_texts.py")

    def test_known_tricky_days(self):
        d2025 = dtx.parse_file(REPO / "source" / "2025.txt").days
        # A reading that runs from one book into the next stays in one piece.
        self.assertIn("Romans 16:21–1 Corinthians 1:1–9", d2025[102][0])
        # "or" between two readings is kept as written.
        self.assertIn("Luke 19:28-40 or Luke 22:14-23:56", d2025[103][-4])
        # Wrapped lines are joined back together.
        watch = [it for it in d2025[43] if it[0] == "watchD"] + [it for it in d2025[43] if it[0] == "docT"]
        self.assertTrue(all("\n" not in it[1] for it in watch))
        # August 13: festival readings and watchword.
        self.assertEqual(d2025[225][0][:2], ["specialVerse", "August Thirteenth Festival†"])

        d2023 = dtx.parse_file(REPO / "source" / "2023.txt").days
        maundy = [it for it in d2023[96] if it[0] == "watchO"]
        self.assertEqual(maundy[0][1], "Maundy Thursday")
        self.assertTrue(maundy[0][2].endswith("Psalm 111:4"))


class References(unittest.TestCase):
    def test_split_references(self):
        cases = {
            "1 Chronicles 4:1–23; Acts 9:10–22": ["1 Chronicles 4:1–23", "Acts 9:10–22"],
            "Job 17,18; Romans 16:21–1 Corinthians 1:1–9": ["Job 17,18", "Romans 16:21–1 Corinthians 1:1–9"],
            "Ezekiel 48:23–Daniel 1:21; 1 John 3:1–10": ["Ezekiel 48:23–Daniel 1:21", "1 John 3:1–10"],
            "Ecclesiastes 1:2,12-14;2:18-23; Psalm 49:1-12": ["Ecclesiastes 1:2,12-14;2:18-23", "Psalm 49:1-12"],
            "Luke 19:28-40 or Luke 22:14-23:56": ["Luke 19:28-40 or Luke 22:14-23:56"],
            "Psalm 70 Proverbs 22; 2 Corinthians 5:1–15": ["Psalm 70", "Proverbs 22", "2 Corinthians 5:1–15"],
            "Exodus 32:30–33:23 Matthew 26:47–58": ["Exodus 32:30–33:23", "Matthew 26:47–58"],
            "Psalm 29Acts 19:1-7": ["Psalm 29", "Acts 19:1-7"],
            "Psalm 1111 Corinthians 8:1-13": ["Psalm 111", "1 Corinthians 8:1-13"],
            "Daniel 5:17–6:18; 2 John": ["Daniel 5:17–6:18", "2 John"],
            "1 John 4:7-21; 2 John; 3 John": ["1 John 4:7-21", "2 John", "3 John"],
            "Ephesians 1:3-14; John 1:(1-9)10-18": ["Ephesians 1:3-14", "John 1:(1-9)10-18"],
            "Ezra 6:13–7:28, Romans 1:1–12": ["Ezra 6:13–7:28", "Romans 1:1–12"],
        }
        for text, expected in cases.items():
            with self.subTest(text):
                self.assertEqual(dtx.split_references(text), expected)
                self.assertTrue(dtx.is_reference_list(text))

    def test_not_references(self):
        for text in ["Palm Sunday", "Do not fear. Joshua 8:1", "March 1, 1457:"]:
            with self.subTest(text):
                self.assertFalse(dtx.is_reference_list(text))

    def test_ends_with_reference(self):
        for text in ["Do not fear. Joshua 8:1", "Your God reigns!” Isaiah 52:7 NIV",
                     "the Lord. Psalm 91:4 NKJV", "serve one another. Galatians 5:13 (NRSV/NKJV)",
                     "with my God.” Isaiah 49:4 NASB1995", "living in us.2 Timothy 1:14"]:
            with self.subTest(text):
                self.assertTrue(dtx.ends_with_reference(text))
        for text in ["Help us to trust in you. Amen.", "Christmas Eve"]:
            with self.subTest(text):
                self.assertFalse(dtx.ends_with_reference(text))

    def test_every_text_carries_its_reference_for_the_link(self):
        for path in sorted((REPO / "source").glob("*.txt")):
            for items in dtx.parse_file(path).days.values():
                for it in items:
                    if it[0] in ("watchD", "docT", "watchO"):
                        with self.subTest(year=path.stem, text=it[-1][-60:]):
                            ref, text = it[-1], it[-2]
                            self.assertTrue(dtx.REF_RE.match(ref.split(" (")[0]) or "(" in ref, ref)
                            self.assertIn(ref, text.split("\n")[0])

    def test_trailing_reference(self):
        cases = {"Do not fear. Joshua 8:1": "Joshua 8:1",
                 "the Lord. Psalm 91:4 NKJV": "Psalm 91:4 NKJV",
                 "living in us.2 Timothy 1:14": "2 Timothy 1:14",
                 "Help us. Amen.": ""}
        for text, ref in cases.items():
            with self.subTest(text):
                self.assertEqual(dtx.trailing_reference(text), ref)

    def test_date_lines(self):
        self.assertEqual(dtx.parse_date_line("Wednesday, January 1 — Psalm 1"),
                         ("Wednesday", 1, 1, "Psalm 1", ""))
        self.assertEqual(dtx.parse_date_line("Monday, January 1, 2024 — Psalm 1")[:4],
                         ("Monday", 1, 1, "Psalm 1"))
        self.assertEqual(dtx.parse_date_line("Thursday, August 21† — Psalm 102:12–22")[:4],
                         ("Thursday", 8, 21, "Psalm 102:12–22"))
        self.assertEqual(dtx.parse_date_line("Easter Monday Monday, April 18 — Psalm 50:16-23")[4],
                         "Easter Monday")
        self.assertIsNone(dtx.parse_date_line("We will see you on Monday, April 18 — said Paul"))


class Layouts(unittest.TestCase):
    def test_loose_and_tight_layouts_give_the_same_result(self):
        loose = parse_text(make_year(loose=True))
        tight = parse_text(make_year(loose=False))
        self.assertEqual(loose.errors, [])
        self.assertEqual(tight.errors, [])
        self.assertEqual(loose.days, tight.days)

    def test_wrapped_lines_and_headings_in_tight_layout(self):
        text = make_year(loose=False, overrides={
            13: ("Second Sunday after Epiphany\n"
                 "Watchword for the week — Jesus said, “Those who find their life\n"
                 "will lose it.” Matthew 10:39\n"
                 "Monday, January 13 — Psalm 13\n"
                 "Genesis 1:1–10; Matthew 1:1–5\n"
                 "Give generously to your needy brother and do \n"
                 "so without a grudging heart. \n"
                 "Deuteronomy 15:10 NIV\n"
                 "I am the good shepherd. John 10:11\n"
                 "God of glory, we place our trust in you. \n"
                 "In Jesus’ name, we pray. Amen.\n"
                 "† On this day something happened, which is a\n"
                 "long footnote that wraps onto a second line.\n"),
        })
        result = parse_text(text)
        self.assertEqual(result.errors, [])
        day = result.days[13]
        self.assertEqual(day[0], ["info", "Second Sunday after Epiphany"])
        self.assertEqual(day[1], ["watchO", "Watchword for the week",
                                  "Jesus said, “Those who find their life will lose it.” Matthew 10:39",
                                  "Matthew 10:39"])
        self.assertEqual(day[3], ["watchD", "Give generously to your needy brother and do so without "
                                            "a grudging heart. Deuteronomy 15:10 NIV",
                                  "Deuteronomy 15:10 NIV"])
        self.assertEqual(day[5], ["prayer", "God of glory, we place our trust in you. In Jesus’ name, we pray. Amen."])
        self.assertEqual(day[6][0], "info")
        self.assertTrue(day[6][1].endswith("onto a second line."))

    def test_header_block_is_dropped(self):
        text = ("2025 Moravian Daily Texts\n© 2024, Interprovincial Board of Communication.\n\n"
                "ACKNOWLEDGMENTS\nBible texts in this publication are quoted from the NRSV.\n\n\n"
                + make_year())
        result = parse_text(text)
        self.assertEqual(result.errors, [])
        self.assertEqual(result.days[1][0][0], "dateVerse")

    def test_year_comes_from_the_dates_not_the_file_name(self):
        result = parse_text(make_year(2027), name="DT no hymns for posting.txt")
        self.assertEqual(result.year, 2027)
        self.assertEqual(result.errors, [])

    def test_mac_line_breaks_and_old_encodings(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.txt"
            path.write_bytes(make_year().replace("\n", "\r").encode("cp1252"))
            self.assertEqual(dtx.parse_file(path).errors, [])


class Problems(unittest.TestCase):
    def test_missing_day_is_an_error(self):
        result = parse_text(make_year(overrides={50: ""}))
        self.assertTrue(any("February 19" in p.where and "missing" in p.message for p in result.errors))

    def test_wrong_weekday_is_an_error(self):
        result = parse_text(make_year(overrides={
            50: ("Monday, February 19 — Psalm 1\nGenesis 1:1; Matthew 1:1\n\n"
                 "A text. Psalm 1:1\n\nAnother. John 1:1\n\nPrayer for today. Amen.\n")}))
        self.assertTrue(any("February 19" in p.message and "Wednesday" in p.message for p in result.errors))

    def test_mistyped_reference_is_accepted_with_a_note(self):
        result = parse_text(make_year(overrides={
            50: ("Wednesday, February 19 — Psalm 1\nGenesis 1:1; Matthew 1:1\n"
                 "A text. Psalm 1:1\nAnother text. 1 Peter:2:25\nPrayer for today and always. Amen.\n")}))
        self.assertEqual(result.errors, [])
        self.assertTrue(any("1 Peter:2:25" in p.message for p in result.warnings))
        self.assertEqual(result.days[50][2], ["docT", "Another text. 1 Peter:2:25", "1 Peter:2:25"])

    def test_text_without_reference_explains_the_likely_typo(self):
        result = parse_text(make_year(loose=False, overrides={
            50: ("Wednesday, February 19 — Psalm 1\nGenesis 1:1; Matthew 1:1\n"
                 "A text. Psalm 1:1\nAnother text. Peter two\nPrayer for today and always. Amen.\n")}))
        self.assertTrue(any("typo" in p.message and p.where == "February 19" for p in result.errors))

    def test_missing_prayer_is_an_error(self):
        result = parse_text(make_year(overrides={
            50: ("Wednesday, February 19 — Psalm 1\nGenesis 1:1; Matthew 1:1\n\n"
                 "A text. Psalm 1:1\n\nAnother. John 1:1\n")}))
        self.assertTrue(any(p.where == "February 19" and "prayer" in p.message for p in result.errors))


class Uploads(unittest.TestCase):
    def test_upload_is_moved_into_source_and_built(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "source").mkdir()
            (repo / "DT2027 no hymns for posting.txt").write_text(make_year(2027), encoding="utf-8")
            (repo / "notes.docx").write_bytes(b"PK")
            moved, problems = dtx.organize_uploads(repo)
            self.assertEqual(moved, [repo / "source" / "2027.txt"])
            self.assertFalse((repo / "DT2027 no hymns for posting.txt").exists())
            self.assertEqual(len(problems), 1)
            self.assertIn("Plain Text", problems[0][1])

    def test_corrected_upload_replaces_the_earlier_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "source").mkdir()
            (repo / "source" / "2027.txt").write_text(make_year(2027), encoding="utf-8")
            corrected = make_year(2027).replace("lead us today", "guide us today", 1)
            (repo / "source" / "DT2027 corrected.txt").write_text(corrected, encoding="utf-8")
            moved, problems = dtx.organize_uploads(repo)
            self.assertEqual((moved, problems), ([repo / "source" / "2027.txt"], []))
            self.assertEqual(sorted(p.name for p in (repo / "source").iterdir()), ["2027.txt"])
            day1 = dtx.parse_file(repo / "source" / "2027.txt").days[1]
            self.assertIn("guide us today", day1[-1][1])

    def test_report_is_plain_language(self):
        good = parse_text(make_year(2027))
        bad = parse_text(make_year(2026, overrides={50: ""}))
        report = dtx.report_markdown([good, bad], [], focus={2027})
        self.assertIn("✅ 2027: all 365 days were read successfully", report)
        self.assertIn("❌ 2026", report)
        self.assertIn("February 19", report)


if __name__ == "__main__":
    unittest.main()
