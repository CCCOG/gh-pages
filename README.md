# Moravian Daily Texts for Centralia Community Church

This repository is the Daily Text page shown on
[cccog.com/moravian](https://cccog.com/moravian). It is a static GitHub Pages
site (https://cccog.github.io/gh-pages/) embedded in the church's Squarespace
page with an iframe.

Each year the church receives the new Moravian Daily Texts as a text file. The
file is uploaded here, and a GitHub Action turns it into the data the page
reads.

- **Adding a new year:** [HOW-TO-ADD-A-NEW-YEAR.md](HOW-TO-ADD-A-NEW-YEAR.md)
  (written for non-technical users).
- **One-time GitHub settings for the account owner:**
  [ONE-TIME-SETUP.md](ONE-TIME-SETUP.md).

## How it fits together

```
source/<year>.txt      the Daily Texts file exactly as received (never edited by hand)
        │  tools/daily_texts.py
        ▼
data/<year>.json       one entry per day of the year
data/years.json        list of available years
        │  fetched by bible.js
        ▼
index.html + bible.js + bible.css   the page inside the Squarespace iframe
```

- **`tools/daily_texts.py`** reads a source file and writes `data/<year>.json`.
  It uses only the Python standard library. It works out the year from the
  dates in the file, so the file name doesn't matter.
- **`bible.js`** shows the day's text, with Previous/Next buttons, a date
  search, and the left/right arrow keys. The available years come from
  `data/years.json`, so it never needs editing for a new year.
- **`.github/workflows/daily-texts.yml`** runs on every pull request and on
  pushes to `master` that add a text file. It:
  1. moves any uploaded `.txt` into `source/<year>.txt`;
  2. rebuilds all of `data/`;
  3. runs the tests;
  4. commits the result;
  5. on a pull request, posts a plain-language comment (✅ or ❌) with a
     preview of January 1.

  If anything fails, nothing is committed, so the live site is never broken by
  a bad file.

The page's HTML (tags, classes, ids, order) must stay the same. The
Squarespace page around the iframe depends on its look and height, and we
don't control that page.

## Working on it locally

```sh
python3 tools/daily_texts.py                    # rebuild data/ from every file in source/
python3 tools/daily_texts.py --check            # report problems only; writes nothing
python3 tools/daily_texts.py --check some.txt   # try a new file before uploading it
python3 -m unittest discover -s tools -v        # run the tests
python3 -m http.server                          # then open http://localhost:8000/
```

The tests parse every year in `source/`. They also confirm that `data/` is
exactly what the parser produces, so the published JSON can't drift from its
source through hand edits.

## How the parser reads a file

The files are written by people and vary from year to year: different headers,
blank lines between sections in some years and none in others, lines wrapped
mid-sentence, Mac line breaks, Windows-1252 encoding, and so on. The parser is
built to take the file **as received**:

- Every day has a date line (`Wednesday, January 1 — Psalm 1`) followed by its
  readings. These anchor the day, and each date is checked against the
  calendar.
- After the readings come the watchword for the day and the doctrinal text.
  Each one ends with a Bible reference, so a wrapped text is joined line by
  line until a reference is reached.
- Then comes the prayer, followed by any footnotes that start with `†` or `*`.
- Anything between a day's prayer and the next date line belongs to the next
  day. That includes headings like "Palm Sunday", "Watchword for the week — …",
  and festival readings (`Ash Wednesday — Joel 2:1-2; …`).
- Every reading, and the reference at the end of every text, becomes a
  BibleGateway link. Readings are split into separate links. Cross-book ranges
  (`Romans 16:21–1 Corinthians 1:9`) and "or" (`Luke 19:28-40 or Luke 22:14-23:56`)
  are kept as written.

**Errors** block publishing: a missing or duplicate day, a wrong weekday, or a
missing text or prayer. **Warnings** are only listed for a person to look at:
an unusual reading, a very short prayer, or a heading that looks like a
sentence.

## JSON format

`data/<year>.json` maps the day of the year (`"1"` to `"366"`) to a list of
items shown in order:

| Item | Shown as |
|---|---|
| `["info", text]` | heading (`h2.info`), or `p.info` if over 45 characters |
| `["watchO", label, text, ref]` | `h3` label + `p.watchO`, e.g. "Watchword for the week" |
| `["specialVerse", name, ref, …]` | `h3` name + one linked paragraph per reading |
| `["dateVerse", date, ref, …]` | `h2.dateVerse` "Daily Text - …", `h3` "Daily Scripture Lessons", linked readings |
| `["watchD", text, ref]` | `h3.watchD` "Watchword For the Day" + `p.watchD` |
| `["docT", text, ref]` | `h3.docT` "Doctrinal Text" + `p.docT` |
| `["prayer", text]` | `h3.prayer` "Prayer" + `p.prayer` |

`ref` is the Bible reference a text ends with, exactly as it appears in the
text (for example `Psalm 91:4 NKJV`). The page makes that part of the text a
BibleGateway link. The link opens in the translation the text names, or NIV
if it names none, the same as the readings. `ref` is left out if a text has no
reference.

A text can contain `\n` line breaks, for example a hymn verse in 2016; they are
shown as `<br>`.

## If the automation doesn't run

- **No comment appears on the pull request:** open the **Actions** tab. If
  Actions are disabled, or the run failed with a permissions error, the
  account owner needs to follow [ONE-TIME-SETUP.md](ONE-TIME-SETUP.md).
- **The run shows ❌:** the comment lists each problem with its date. Usually
  the source file itself has a mistake, such as a missing day or a typo in a
  weekday. Fix it on the pull request branch, either by editing the file on
  GitHub or by uploading a corrected one, and the check runs again. To try a
  fix locally first, run `python3 tools/daily_texts.py --check path/to/file.txt`.
- **Manual fallback:** run `python3 tools/daily_texts.py` locally, then commit
  `source/` and `data/`.

## History

The project was started by [thecodinghyrax](https://github.com/thecodinghyrax).
Earlier versions used a menu-driven parser and needed the text cleaned up by
hand each year. The original files are kept in `source/` (2022 and 2026 only
exist as lightly cleaned copies). All years were rebuilt from these files with
the current parser.
