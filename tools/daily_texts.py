#!/usr/bin/env python3
"""
Turn the yearly Moravian Daily Texts file into the JSON the website reads.

Usage (from the repository root):

    python3 tools/daily_texts.py                 # rebuild every year in source/
    python3 tools/daily_texts.py source/2027.txt # rebuild one file
    python3 tools/daily_texts.py --check         # parse and report, write nothing

The source file is used exactly as it was received. Nothing in it needs to be
edited by hand. The parser works out the year from the dates in the file, so
the file can have any name.

How a file is read
------------------
Every day contains a date line such as

    Wednesday, January 1 — Psalm 1
    1 Chronicles 4:1–23; Acts 9:10–22

Those date lines are the anchors. Each day is then, in order:

    [headings, "Watchword for the week — ...", special-day readings]  (before the date)
    date line + readings
    [special-day readings]                                            (sometimes after the date)
    watchword for the day        (ends with a Bible reference)
    doctrinal text               (ends with a Bible reference)
    prayer
    [footnotes starting with † or *]

Some years put a blank line between each part, others do not, and some years
wrap long lines in the middle of a sentence. The parser joins wrapped lines by
meaning (a text runs until it ends with a Bible reference), so all layouts are
handled the same way.

JSON format (data/<year>.json)
------------------------------
    {"1": [[kind, ...], ...], "2": ..., ...}   keys are the day of the year

    ["info", text]                       a heading or footnote
    ["watchO", label, text, ref]         e.g. "Watchword for the week", "...", "Psalm 1:1"
    ["specialVerse", name, ref, ref...]  readings for a festival or holy day
    ["dateVerse", date, ref, ref...]     e.g. "Wednesday, January 1", "Psalm 1", ...
    ["watchD", text, ref]                watchword for the day
    ["docT", text, ref]                  doctrinal text

    `ref` is the Bible reference the text ends with, exactly as it appears in the text
    (e.g. "Psalm 91:4 NKJV"); the page turns it into a link. It is left out when a text
    has no reference.
    ["prayer", text]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SOURCE_DIR = REPO_ROOT / "source"
DATA_DIR = REPO_ROOT / "data"

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]

# ---------------------------------------------------------------------------
# Bible references
# ---------------------------------------------------------------------------

_NUMBERED_BOOKS = ["Samuel", "Kings", "Chronicles", "Corinthians", "Thessalonians",
                   "Timothy", "Peter", "John", "Maccabees", "Esdras"]
_BOOKS = [
    "Genesis", "Exodus", "Leviticus", "Numbers", "Deuteronomy", "Joshua", "Judges",
    "Ruth", "Ezra", "Nehemiah", "Esther", "Job", "Psalms", "Psalm", "Proverbs",
    "Ecclesiastes", "Song of Solomon", "Song of Songs", "Isaiah", "Jeremiah",
    "Lamentations", "Ezekiel", "Daniel", "Hosea", "Joel", "Amos", "Obadiah", "Jonah",
    "Micah", "Nahum", "Habakkuk", "Zephaniah", "Haggai", "Zechariah", "Malachi",
    "Matthew", "Mark", "Luke", "John", "Acts", "Romans", "Galatians", "Ephesians",
    "Philippians", "Colossians", "Titus", "Philemon", "Hebrews", "James", "Jude",
    "Revelation", "Tobit", "Judith", "Wisdom of Solomon", "Wisdom", "Sirach", "Baruch",
    "Hebrew", "Habbakuk",   # misspellings that have appeared in the files (bible.js corrects the links)
]
# (The number is optional so that a typo such as "Kings 22:29–53" for "1 Kings" is still read.)
BOOK = (r"(?:(?:[1-3] ?)?(?:" + "|".join(_NUMBERED_BOOKS) + r")|(?:"
        + "|".join(sorted(_BOOKS, key=len, reverse=True)) + r"))")

# Chapter/verse part: "1", "4:1–23", "1:2,12-14;2:18-23", "1:(1-9),10-18", "23a", "15:1-2,6-19".
_CV = r"\(?\d+[a-f]?\)?(?:\s?(?:[:.,;\-–—]\s?\(?|\(|(?<=\)))\d+(?:[a-f]|ff)?\)?)*"
# Translation marks such as NIV, NKJV, GNT, ERV, NRSVue, NASB1995.
TRANSLATIONS = r"(?:[A-Z]{2,6}(?:ue)?\d{0,4}|Phillips)"
# Books with a single chapter can be cited without a chapter number ("2 John", "Jude").
_ONE_CHAPTER = r"(?:Obadiah|Philemon|[23] ?John|Jude)"
# (A colon or period typed in place of the space, "1 Peter:2:25", is accepted and reported.)
REF = rf"(?:{BOOK}(?:\.? |[:.] ?){_CV}|{_ONE_CHAPTER}(?![\w:]))"
MISTYPED_REF_RE = re.compile(rf"(?:^|[\s;,–—-]){BOOK}[:.] ?\d")
REF_RE = re.compile(rf"^{REF}(?: {TRANSLATIONS})?$")
# A text "ends with a reference" when its last words are e.g. "Psalm 91:4 NKJV".
ENDS_WITH_REF_RE = re.compile(
    rf"(?:^|[\s\"“”’'.,;:!?)\]—–-])(?P<ref>{REF}(?:\s*\(?{TRANSLATIONS}(?:/{TRANSLATIONS})*\)?)?"
    rf"(?:\s*\((?:adapted|alt\.?|paraphrased?)\))?)[\s*†‡.]*$")
_NUM = "|".join(_NUMBERED_BOOKS)
_UNNUMBERED = "|".join(sorted(_BOOKS, key=len, reverse=True))
_BOOK_START_RE = re.compile(
    # A new reference starts after a separator ("...; Acts 9:10", "...23 Matthew 26:47")...
    # (but never between the number and the name in "1 John", "2 Corinthians").
    rf"(?:(?<=^)|(?<=[\s;,?]))(?=[1-3] ?(?:{_NUM})\.? \(?\d)"
    rf"|(?:(?<=^)|(?<=[\s;,?]))(?<![\s;,–—-][1-3] )(?<!^[1-3] )(?=(?:{_UNNUMBERED})\.? \(?\d)"
    rf"|(?:(?<=^)|(?<=[\s;,?]))(?<![1-3] )(?=(?:{_NUM})\.? \(?\d)"
    rf"|(?:(?<=^)|(?<=[\s;,?]))(?={_ONE_CHAPTER}\b)"
    # ...or glued to the previous one: "Psalm 29Acts 19:1-7", "Psalm 1111 Corinthians 8:1-13"
    # (= "Psalm 111" + "1 Corinthians 8:1-13").
    rf"|(?<=[\da-f)])(?<![A-Za-z][a-f])(?=(?:{_UNNUMBERED}) \d)"
    rf"|(?<=[\da-f])(?<![A-Za-z][a-f])(?=[1-3] ?(?:{_NUM}) \d)")


def ends_with_reference(text: str) -> bool:
    return bool(ENDS_WITH_REF_RE.search(text.strip()))


def trailing_reference(text: str) -> str:
    """The Bible reference a text ends with, exactly as written ("" if none).

    'Do not fear. Joshua 8:1' -> 'Joshua 8:1'; '... Psalm 91:4 NKJV' -> 'Psalm 91:4 NKJV'.
    For a text followed by a hymn verse, the reference ends the first line.
    """
    m = ENDS_WITH_REF_RE.search(text.split("\n")[0].strip())
    return m.group("ref") if m else ""


def with_reference(item: list[str]) -> list[str]:
    """Add the text's reference as the last element, so the page can make it a link."""
    ref = trailing_reference(item[-1])
    return item + [ref] if ref else item


def split_references(text: str) -> list[str]:
    """Split a list of readings into separate references, keeping each one as written.

    "1 Chronicles 4:1–23; Acts 9:10–22"           -> ["1 Chronicles 4:1–23", "Acts 9:10–22"]
    "Job 17,18; Romans 16:21–1 Corinthians 1:1–9" -> ["Job 17,18", "Romans 16:21–1 Corinthians 1:1–9"]
    "Ecclesiastes 1:2,12-14;2:18-23; Psalm 49"    -> ["Ecclesiastes 1:2,12-14;2:18-23", "Psalm 49"]
    "Luke 19:28-40 or Luke 22:14-23:56"           -> ["Luke 19:28-40 or Luke 22:14-23:56"]
    "Psalm 70 Proverbs 22; 2 Corinthians 5:1–15"  -> ["Psalm 70", "Proverbs 22", "2 Corinthians 5:1–15"]
    """
    text = text.strip()
    starts = [m.start() for m in _BOOK_START_RE.finditer(text)]
    if not starts:
        return [text] if text else []
    if starts[0] != 0:
        starts.insert(0, 0)
    pieces = [text[a:b] for a, b in zip(starts, starts[1:] + [len(text)])]
    out: list[str] = []
    for piece in pieces:
        piece = piece.strip().rstrip(";,?").strip()
        if not piece:
            continue
        if out and re.search(r"[-–—]$", out[-1]):          # cross-book range
            out[-1] += piece
        elif out and re.search(r"\b(?:or|and)$", out[-1]):  # "Luke 1 or Luke 2"
            out[-1] += " " + piece
        else:
            out.append(piece)
    return out


def is_reference_list(text: str) -> bool:
    """True when the text is nothing but Bible references, e.g. a readings line."""
    refs = split_references(text)
    if not refs:
        return False
    for ref in refs:
        # "Luke 1 or Luke 2", and ranges that run into the next book: "Romans 16:21–1 Corinthians 1:9"
        for part in re.split(r"\s+(?:or|and)\s+|[-–—](?=(?:[1-3] ?)?[A-Z])", ref):
            if not REF_RE.match(part.strip()):
                return False
    return True


# ---------------------------------------------------------------------------
# Line types
# ---------------------------------------------------------------------------

DATE_RE = re.compile(
    r"^(?:(?P<pre>[^—–]*?)\s+)?(?P<wd>" + "|".join(WEEKDAYS) + r"),?\s+(?P<mon>" + "|".join(MONTHS)
    + r")\.?\s+(?P<day>\d{1,2})(?P<mark>[†*‡]*)(?:,\s*(?P<yr>\d{4}))?\s*(?:[—–-]+\s*(?P<rest>.*))?$")
WATCHWORD_RE = re.compile(r"^(?P<label>Watchword\s+(?:for|of)\b[^—–]*?)\s*[—–]\s*(?P<text>.+)$", re.I)
WATCHWORD_START_RE = re.compile(r"^Watchword\s+(?:for|of)\b", re.I)
GLUED_WATCHWORD_RE = re.compile(r"^(?P<heading>[A-Z][^—–]{3,80}?)\s+(?P<ww>Watchword\s+(?:for|of)\b.*)$")
TITLE_DASH_RE = re.compile(r"^(?P<name>[^—–]{2,80}?)\s*[—–]\s*(?P<rest>.+)$")
FOOTNOTE_RE = re.compile(r"^[†*‡]")
HYMN_END_RE = re.compile(r"\(\d+\*?\)$")
# A line "finishes a sentence" when it ends in . ! or ? (allowing closing quotes/brackets/markers).
SENTENCE_END_RE = re.compile(r"[.!?][\"”’')\]*†‡]*$")
HEADER_JUNK_RE = re.compile(
    r"©|\bMoravian Daily Texts?\b|^ACKNOWLEDGMENTS?$|^Bible texts in this publication|"
    r"^Verses marked|Reproduction prohibited|All rights reserved|^Contents\b", re.I)


def parse_date_line(line: str):
    """'Thursday, August 21† — Psalm 102:12–22' -> ('Thursday', 8, 21, 'Psalm 102:12–22', '').

    A heading glued to the front ('Easter Monday Monday, April 18 — Psalm 50') is returned
    separately as the last value, but only when the rest of the line is readings.
    """
    m = DATE_RE.match(line)
    if not m:
        return None
    rest = (m.group("rest") or "").strip()
    pre = (m.group("pre") or "").strip()
    if pre and not (is_title_case(pre) and len(pre) <= 60 and (not rest or is_reference_list(rest))):
        return None
    return m.group("wd"), MONTHS.index(m.group("mon")) + 1, int(m.group("day")), rest, pre


def is_title_case(name: str) -> bool:
    small = {"a", "an", "and", "the", "of", "for", "in", "on", "at", "to", "after", "before", "our", "by", "with"}
    words = re.findall(r"[A-Za-z’']+", name)
    return bool(words) and all(w[0].isupper() or w.lower() in small or not w[0].isalpha() for w in words)


def special_header(line: str):
    """'Ash Wednesday — Joel 2:1-2,12-17; Psalm 51:1-17' -> ('Ash Wednesday', 'Joel ...; Psalm ...')."""
    if parse_date_line(line) or WATCHWORD_START_RE.match(line):
        return None
    m = TITLE_DASH_RE.match(line)
    if m and is_reference_list(m.group("rest")):
        return m.group("name").strip(), m.group("rest").strip()
    return None


def titled_watchword(line: str):
    """'Maundy Thursday — He has gained renown ... Psalm 111:4' -> ('Maundy Thursday', 'He has ...')."""
    if parse_date_line(line) or WATCHWORD_START_RE.match(line):
        return None
    m = TITLE_DASH_RE.match(line)
    if m and is_title_case(m.group("name")) and len(m.group("name")) <= 50 \
            and ends_with_reference(m.group("rest")) and not is_reference_list(m.group("rest")):
        return m.group("name").strip(), m.group("rest").strip()
    return None


def is_structural(line: str) -> bool:
    """Lines that always start something new and never continue the previous paragraph."""
    return bool(parse_date_line(line) or WATCHWORD_START_RE.match(line) or FOOTNOTE_RE.match(line)
                or special_header(line))


# ---------------------------------------------------------------------------
# Reading the file
# ---------------------------------------------------------------------------

def read_source(path: Path) -> str:
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")   # older Mac/Word exports
    return text


def normalize_lines(text: str) -> list[str]:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\u2028", "\n").replace("\u2029", "\n")   # Mac "soft" line breaks
    text = text.replace("\x0c", "").replace("\ufeff", "")         # page breaks, stray BOMs
    lines = []
    for line in text.split("\n"):
        line = line.replace("\u00a0", " ").replace("\t", " ")
        line = re.sub(r" {2,}", " ", line).strip()
        lines.append(line)
    return lines


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

@dataclass
class Problem:
    level: str        # "error" blocks publishing, "warning" is worth a look
    where: str        # e.g. "April 13" or "line 1101"
    message: str


@dataclass
class ParsedDay:
    month: int
    day: int
    weekday: str
    line_no: int
    items: list[list[str]] = field(default_factory=list)


@dataclass
class ParseResult:
    year: int
    days: dict[int, list[list[str]]]
    problems: list[Problem]
    source: Path

    @property
    def errors(self):
        return [p for p in self.problems if p.level == "error"]

    @property
    def warnings(self):
        return [p for p in self.problems if p.level == "warning"]


class _Cursor:
    """Walks the lines of one stretch of the file (between two date lines)."""

    def __init__(self, lines: list[str], start: int, end: int, loose: bool):
        self.lines, self.i, self.end, self.loose = lines, start, end, loose

    def done(self):
        self.skip_blank()
        return self.i >= self.end

    def skip_blank(self):
        while self.i < self.end and not self.lines[self.i]:
            self.i += 1

    def peek(self):
        self.skip_blank()
        return self.lines[self.i] if self.i < self.end else None

    def take(self):
        line = self.peek()
        self.i += 1
        return line

    def next_line_raw(self):
        """The very next line, without skipping blank lines (None at the end)."""
        return self.lines[self.i] if self.i < self.end else None

    def take_until_reference(self, first: str) -> str:
        """A scripture text: keep joining lines until one ends with a Bible reference."""
        parts = [first]
        while not ends_with_reference(" ".join(parts)):
            nxt = self.next_line_raw()
            if nxt is None:
                break
            if not nxt:
                # A blank line ends the paragraph in "loose" files, unless what follows is
                # only the reference that belongs to this text.
                save = self.i
                self.skip_blank()
                following = self.next_line_raw()
                if following and not is_structural(following) and (
                        not self.loose or is_reference_list(following)):
                    continue
                self.i = save
                break
            if is_structural(nxt):
                break
            parts.append(nxt)
            self.i += 1
        return " ".join(parts)

    def take_hymn_verse(self):
        """A hymn verse after a text, ending with its hymn number: '... homeward way. (735)'.

        Returned with its line breaks kept, or None when there isn't one.
        """
        save = self.i
        self.skip_blank()
        verse = []
        while self.i < self.end and self.lines[self.i] and len(verse) < 16:
            line = self.lines[self.i]
            if is_structural(line) or ends_with_reference(line):
                break
            verse.append(line)
            self.i += 1
            if HYMN_END_RE.search(line):
                return "\n".join(verse)
        self.i = save
        return None

    def take_paragraph(self, first: str, sentence_rule: bool) -> str:
        """A prayer or footnote: join wrapped lines until the paragraph ends.

        A blank line always ends it. In files without blank lines between parts, a line
        that follows a finished sentence only continues the paragraph when it reads like
        more of the same, so that headings such as "Palm Sunday" are not swallowed: it is
        not a title-case heading, or (for prayers) it is itself a finished sentence.
        """
        parts = [first]
        while True:
            nxt = self.next_line_raw()
            if not nxt or is_structural(nxt):
                break
            if not self.loose and SENTENCE_END_RE.search(parts[-1]):
                more = not is_title_case(nxt) or (sentence_rule and SENTENCE_END_RE.search(nxt))
                if not more:
                    break
            parts.append(nxt)
            self.i += 1
        return " ".join(parts)

    def take_reference_lines(self, first: str) -> list[str]:
        """Readings: the rest of a date/special line plus any following lines of references."""
        text = first
        while True:
            save = self.i
            nxt = self.peek()          # (a stray blank line between the two is allowed)
            if not nxt or parse_date_line(nxt) or not is_reference_list(nxt.replace("?", ";")):
                self.i = save
                break
            text = f"{text}; {nxt}" if text else nxt
            self.i += 1
        return split_references(re.sub(r"(?<=\d)\?(?=\s?[1-3A-Z])", "; ", text))


def _detect_year(dates, path: Path, header: str) -> int:
    hints = [int(y) for y in re.findall(r"(?<!\d)(20\d\d)(?!\d)", path.stem + " " + header)]

    def score(year):
        hits = 0
        for wd, mon, day in dates:
            try:
                if WEEKDAYS[dt.date(year, mon, day).weekday()] == wd:
                    hits += 1
            except ValueError:
                pass
        return hits

    candidates = range(2000, 2101)
    best = max(score(y) for y in candidates)
    tied = [y for y in candidates if score(y) == best]
    for hint in hints:
        if hint in tied:
            return hint
    this_year = dt.date.today().year
    return min(tied, key=lambda y: abs(y - (this_year + 1)))


def _preamble_items(cur: _Cursor, problems: list[Problem], where: str) -> list[list[str]]:
    """Headings, watchwords for the week and festival readings that come before a date line."""
    items = []
    while not cur.done():
        line = cur.take()
        glued = GLUED_WATCHWORD_RE.match(line)
        if glued and is_title_case(glued.group("heading")):
            # "Sixth Sunday after the Epiphany Watchword for the Week — ..." on one line
            items.append(["info", glued.group("heading").strip()])
            line = glued.group("ww")
        if WATCHWORD_START_RE.match(line):
            text = cur.take_until_reference(line)
            m = WATCHWORD_RE.match(text)
            if m:
                items.append(with_reference(["watchO", m.group("label").strip(), m.group("text").strip()]))
            else:
                items.append(["info", text])
                problems.append(Problem("warning", where, f"Could not split this watchword: “{text}”"))
        elif (sh := special_header(line)):
            items.append(["specialVerse", sh[0]] + cur.take_reference_lines(sh[1]))
        elif (tw := titled_watchword(line)):
            items.append(with_reference(["watchO", tw[0], tw[1]]))
        elif FOOTNOTE_RE.match(line):
            items.append(["info", cur.take_paragraph(line, sentence_rule=False)])
        else:
            items.append(["info", line])
            if len(line) > 120 or ends_with_reference(line):
                problems.append(Problem("warning", where,
                                        f"This line was shown as a heading but looks like part of a text: “{line[:100]}”"))
    return items


def parse_file(path: Path) -> ParseResult:
    path = Path(path)
    lines = normalize_lines(read_source(path))
    problems: list[Problem] = []

    date_idx = [i for i, ln in enumerate(lines) if parse_date_line(ln)]
    if not date_idx:
        raise ValueError(f"{path.name}: no date lines such as “Wednesday, January 1 — Psalm 1” were found.")
    header = " ".join(lines[:date_idx[0]])
    year = _detect_year([parse_date_line(lines[i])[:3] for i in date_idx], path, header)

    # Files with a blank line between each part ("loose") vs. none ("tight").
    after_readings_blank = sum(1 for i in date_idx if i + 2 < len(lines) and not lines[i + 2])
    loose = after_readings_blank > len(date_idx) / 2

    # Text before the first date: drop the title/copyright block, keep any headings or
    # watchword that belong to January 1.
    pre_lines = [ln if ln and not HEADER_JUNK_RE.search(ln) and len(ln) < 200 else "" for ln in lines[:date_idx[0]]]
    pending = _preamble_items(_Cursor(pre_lines, 0, len(pre_lines), loose), problems, "start of file")

    parsed: list[ParsedDay] = []
    bounds = date_idx + [len(lines)]
    for n, start in enumerate(date_idx):
        wd, mon, day, rest, heading = parse_date_line(lines[start])
        where = f"{MONTHS[mon - 1]} {day}"
        cur = _Cursor(lines, start + 1, bounds[n + 1], loose)
        pd = ParsedDay(mon, day, wd, start + 1)
        pd.items = pending + ([["info", heading]] if heading else [])
        mark = DATE_RE.match(lines[start]).group("mark")   # "August 21†" points to a footnote
        pd.items.append(["dateVerse", f"{wd}, {MONTHS[mon - 1]} {day}{mark}"] + cur.take_reference_lines(rest))

        # Festival readings or a watchword occasionally come right after the date.
        while (nxt := cur.peek()) is not None and (special_header(nxt) or WATCHWORD_START_RE.match(nxt)):
            line = cur.take()
            if (sh := special_header(line)):
                pd.items.append(["specialVerse", sh[0]] + cur.take_reference_lines(sh[1]))
            else:
                text = cur.take_until_reference(line)
                m = WATCHWORD_RE.match(text)
                pd.items.append(with_reference(["watchO", m.group("label").strip(), m.group("text").strip()])
                                if m else ["info", text])

        runaway = None   # a text that never reached its reference (and so may have eaten the prayer)
        for kind in ("watchD", "docT"):
            line = cur.take()
            if line is None or is_structural(line):
                problems.append(Problem("error", where, f"The {_NAMES[kind]} is missing."))
                if line is not None:
                    cur.i -= 1
                continue
            text = cur.take_until_reference(line)
            if (verse := cur.take_hymn_verse()):
                text += "\n\n" + verse
            pd.items.append(with_reference([kind, text]))
            if not ends_with_reference(text.split("\n")[0]):
                runaway = (kind, text)
                problems.append(Problem("warning", where,
                                        f"The {_NAMES[kind]} does not end with a Bible reference: “{text[:100]}”"))

        line = cur.take()
        if line is None or is_structural(line):
            if runaway:
                kind, text = runaway
                problems.append(Problem(
                    "error", where,
                    f"The prayer could not be found. This usually means the Bible reference at the end of the "
                    f"{_NAMES[kind]} has a typo, so the text seemed to run on into the prayer. Check the "
                    f"reference near: “…{text[-130:]}”"))
            else:
                problems.append(Problem("error", where, "The prayer is missing."))
            if line is not None:
                cur.i -= 1
        else:
            pd.items.append(["prayer", cur.take_paragraph(line, sentence_rule=True)])

        # Footnotes (†, *) right after the prayer belong to this day.
        while (nxt := cur.peek()) is not None and FOOTNOTE_RE.match(nxt):
            pd.items.append(["info", cur.take_paragraph(cur.take(), sentence_rule=False)])

        # Anything else before the next date line belongs to the next day.
        nxt_where = (f"before {MONTHS[parse_date_line(lines[bounds[n + 1]])[1] - 1]} "
                     f"{parse_date_line(lines[bounds[n + 1]])[2]}") if n + 1 < len(date_idx) else "end of file"
        pending = _preamble_items(cur, problems, nxt_where)
        parsed.append(pd)

    if pending and any(len(it[-1]) > 0 for it in pending):
        problems.append(Problem("warning", "end of file",
                                "Text after the last day was ignored: " + " / ".join(it[-1][:60] for it in pending)))

    days = _assign_days(parsed, year, problems)
    _validate(days, year, problems)
    return ParseResult(year, days, problems, path)


_NAMES = {"watchD": "watchword for the day", "docT": "doctrinal text", "prayer": "prayer"}


def _assign_days(parsed: list[ParsedDay], year: int, problems: list[Problem]):
    days: dict[int, list[list[str]]] = {}
    for pd in parsed:
        try:
            date = dt.date(year, pd.month, pd.day)
        except ValueError:
            problems.append(Problem("error", f"line {pd.line_no}", f"{MONTHS[pd.month - 1]} {pd.day} is not a real date in {year}."))
            continue
        if WEEKDAYS[date.weekday()] != pd.weekday:
            # Files sometimes include a few days from the year before or after; those are skipped.
            # Otherwise it is a typo in the weekday.
            other_years = [y for y, month in ((year - 1, 12), (year + 1, 1))
                           if pd.month == month and _weekday_ok(y, pd)]
            if not other_years:
                problems.append(Problem("error", f"line {pd.line_no}",
                                        f"“{pd.weekday}, {MONTHS[pd.month - 1]} {pd.day}” — {MONTHS[pd.month - 1]} {pd.day}, "
                                        f"{year} is a {WEEKDAYS[date.weekday()]}."))
            continue
        key = date.timetuple().tm_yday
        if key in days:
            problems.append(Problem("error", f"line {pd.line_no}",
                                    f"{MONTHS[pd.month - 1]} {pd.day} appears more than once."))
            continue
        days[key] = pd.items
    return dict(sorted(days.items()))


def _weekday_ok(year, pd):
    try:
        return WEEKDAYS[dt.date(year, pd.month, pd.day).weekday()] == pd.weekday
    except ValueError:
        return False


def _validate(days, year, problems):
    total = 366 if (year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)) else 365
    for n in range(1, total + 1):
        date = dt.date(year, 1, 1) + dt.timedelta(days=n - 1)
        where = f"{MONTHS[date.month - 1]} {date.day}"
        if n not in days:
            problems.append(Problem("error", where, "This day is missing from the file."))
            continue
        kinds = [it[0] for it in days[n]]
        for kind in ("dateVerse", "watchD", "docT", "prayer"):
            if kinds.count(kind) != 1 and kind != "dateVerse":
                continue   # missing ones were already reported while parsing
        for it in days[n]:
            refs = it[2:] if it[0] in ("dateVerse", "specialVerse") else it[-1:] if len(it) > 2 else []
            for ref in refs:
                if MISTYPED_REF_RE.search(ref):
                    problems.append(Problem("warning", where,
                                            f"This reference has a typo: “{ref}” (the website link still works)."))
            if it[0] in ("dateVerse", "specialVerse"):
                if len(it) < 3:
                    problems.append(Problem("warning", where, f"No readings were found for “{it[1]}”."))
                for ref in it[2:]:
                    if not is_reference_list(ref):
                        problems.append(Problem("warning", where, f"This reading looks unusual: “{ref}”"))
            elif it[0] == "prayer" and len(it[1]) < 40:
                problems.append(Problem("warning", where, f"The prayer is very short: “{it[1]}”"))


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

def write_year(result: ParseResult, data_dir: Path = DATA_DIR) -> Path:
    data_dir.mkdir(parents=True, exist_ok=True)
    out = data_dir / f"{result.year}.json"
    # One line per item: small to download and easy to read in a pull request diff.
    days = []
    for key, items in result.days.items():
        rows = ",\n  ".join(json.dumps(it, ensure_ascii=False) for it in items)
        days.append(f'"{key}": [\n  {rows}\n ]')
    out.write_text("{\n " + ",\n ".join(days) + "\n}\n", encoding="utf-8")
    return out


def write_index(data_dir: Path = DATA_DIR) -> Path:
    years = sorted(int(p.stem) for p in data_dir.glob("[0-9][0-9][0-9][0-9].json"))
    out = data_dir / "years.json"
    out.write_text(json.dumps({"years": years}) + "\n", encoding="utf-8")
    return out


# Files people sometimes upload by mistake instead of plain text.
WRONG_FORMATS = (".doc", ".docx", ".rtf", ".rtfd", ".pages", ".pdf", ".odt")


def organize_uploads(repo: Path = REPO_ROOT) -> tuple[list[Path], list[tuple[Path, str]]]:
    """Move newly uploaded text files into source/<year>.txt.

    A file uploaded anywhere in the repository (or into source/ under any name, such as
    "DT2027 no hymns for posting.txt") is read, its year is worked out from its dates, and
    it is moved to source/<year>.txt, replacing an older copy for that year if there is one.
    Returns (moved files, problems).
    """
    source_dir = repo / "source"
    source_dir.mkdir(exist_ok=True)
    moved, problems = [], []
    skip_dirs = {".git", ".github", "data", "tools", "node_modules"}
    for path in sorted(repo.rglob("*")):
        rel = path.relative_to(repo)
        if not path.is_file() or rel.parts[0] in skip_dirs:
            continue
        if path.suffix.lower() in WRONG_FORMATS:
            problems.append((rel, "This is not a plain text (.txt) file. Please save the daily texts as "
                                  "“Plain Text” and upload that file instead."))
            continue
        if path.suffix.lower() != ".txt":
            continue
        if path.parent == source_dir and re.fullmatch(r"\d{4}", path.stem):
            continue   # already in place
        try:
            year = parse_file(path).year
        except Exception as exc:
            problems.append((rel, f"This file could not be read: {exc}"))
            continue
        target = source_dir / f"{year}.txt"
        path.replace(target)
        moved.append(target)
        print(f"Moved {rel} -> {target.relative_to(repo)}")
    return moved, problems


def report_markdown(results: list[ParseResult], failures: list[tuple[Path, str]],
                    focus: set[int] | None = None) -> str:
    """A plain-language report for the pull request.

    Years in `focus` (the ones just uploaded) are shown in detail, with a preview of
    January 1. Other years get a one-line summary unless something is wrong with them.
    """
    lines = []
    for path, message in failures:
        lines += [f"### ❌ `{path}`", "", message, ""]
    detailed = [r for r in results if focus is None or r.year in focus or r.errors]
    others = [r for r in results if r not in detailed]
    for r in detailed:
        total = 366 if r.year % 4 == 0 and (r.year % 100 != 0 or r.year % 400 == 0) else 365
        if r.errors:
            lines.append(f"### ❌ {r.year}: there are problems that need fixing")
            lines.append("")
            lines.append("**These must be fixed before the year can be published:**")
            lines.append("")
            lines += [f"- **{p.where}:** {p.message}" for p in r.errors]
            lines.append("")
        else:
            lines.append(f"### ✅ {r.year}: all {total} days were read successfully")
            lines.append("")
        if r.warnings:
            lines.append("<details><summary>Notes for the web helper (these do not stop publishing)</summary>")
            lines.append("")
            lines += [f"- **{p.where}:** {p.message}" for p in r.warnings]
            lines.append("")
            lines.append("</details>")
            lines.append("")
        if not r.errors and 1 in r.days:
            lines.append(f"<details><summary>Preview: January 1, {r.year}</summary>")
            lines.append("")
            lines.append(preview_markdown(r, (1,)))
            lines.append("")
            lines.append("</details>")
            lines.append("")
    if others:
        years = ", ".join(str(r.year) for r in others)
        lines.append(f"Other years already on the website were checked too and are fine ({years}).")
        lines.append("")
    return "\n".join(lines)


def preview_markdown(result: ParseResult, day_numbers=(1,)) -> str:
    out = []
    for n in day_numbers:
        for it in result.days.get(n, []):
            kind = it[0]
            if kind == "dateVerse":
                out.append(f"**Daily Text – {it[1]}**  \n{'; '.join(it[2:])}")
            elif kind == "specialVerse":
                out.append(f"**{it[1]}**  \n{'; '.join(it[2:])}")
            elif kind == "watchO":
                out.append(f"**{it[1]}**  \n{it[2]}")
            elif kind == "info":
                out.append(f"*{it[1]}*")
            else:
                title = {"watchD": "Watchword for the Day", "docT": "Doctrinal Text", "prayer": "Prayer"}[kind]
                out.append(f"**{title}**  \n{it[1].replace(chr(10), '  ' + chr(10))}")
    return "\n\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build data/<year>.json from the yearly Daily Texts file.")
    ap.add_argument("files", nargs="*", type=Path, help="source files (default: every .txt in source/)")
    ap.add_argument("--check", action="store_true", help="only report problems; do not write JSON")
    ap.add_argument("--organize", action="store_true",
                    help="first move newly uploaded .txt files into source/<year>.txt")
    ap.add_argument("--report", type=Path, help="also write a Markdown report to this file")
    ap.add_argument("--focus", type=Path, nargs="*", default=None,
                    help="source files that were just added or changed (shown in detail in the report)")
    ap.add_argument("--data-dir", type=Path, default=DATA_DIR)
    ap.add_argument("--quiet", action="store_true", help="hide warnings in the terminal output")
    args = ap.parse_args(argv)

    failures: list[tuple[Path, str]] = []
    moved: list[Path] = []
    if args.organize:
        moved, failures = organize_uploads()

    files = args.files or sorted(SOURCE_DIR.glob("*.txt"))
    if not files and not failures:
        print("No source files found.", file=sys.stderr)
        return 1

    results = []
    for path in files:
        try:
            results.append(parse_file(path))
        except Exception as exc:  # report every file, not just the first failure
            failures.append((path.relative_to(REPO_ROOT) if path.is_absolute() and REPO_ROOT in path.parents else path,
                             f"This file could not be read: {exc}"))

    years = [r.year for r in results]
    for r in results:
        if years.count(r.year) > 1:
            r.problems.append(Problem("error", r.source.name, f"More than one source file is for {r.year}."))

    ok = not failures
    for r in results:
        status = "ERRORS" if r.errors else "ok"
        print(f"{r.source.name}: {r.year}, {len(r.days)} days, {len(r.errors)} errors, {len(r.warnings)} warnings — {status}")
        for p in r.errors + ([] if args.quiet else r.warnings):
            print(f"   {p.level:7} {p.where}: {p.message}")
        if r.errors:
            ok = False
        elif not args.check:
            write_year(r, args.data_dir)
    for path, message in failures:
        print(f"{path}: {message}")
    if not args.check:
        write_index(args.data_dir)

    if args.report:
        focus = None
        if args.focus is not None or moved:
            focus_paths = {p.resolve() for p in (args.focus or [])} | {p.resolve() for p in moved}
            focus = {r.year for r in results if r.source.resolve() in focus_paths}
            # A file named on --focus may have been moved by --organize: match by year too.
            for p in args.focus or []:
                if re.fullmatch(r"\d{4}", p.stem):
                    focus.add(int(p.stem))
        args.report.write_text(report_markdown(results, failures, focus), encoding="utf-8")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
