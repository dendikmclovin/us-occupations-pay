#!/usr/bin/env python3
"""Build the project's data artifacts from the career dataset in index.html.

The website embeds its career dataset as JavaScript (a CAREERS array plus
RANK demand/size scores and EMP employment counts). This script:

  1. Extracts that dataset from index.html (no network, no dependencies).
  2. (Re)builds the SQLite database at data/occupations.db.
  3. Queries the database and writes a summary to data/summary.json:
     top 10 occupations by employment, top 10 by median pay, and a
     count of careers by education level.

Usage:  python3 tools/build_data.py
"""

import json
import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INDEX = ROOT / "index.html"
DB_PATH = ROOT / "data" / "occupations.db"
SUMMARY_PATH = ROOT / "data" / "summary.json"

CAREER_KEYS = ("title", "majors", "majorLabel", "edu", "eduLabel",
               "pay", "payLabel", "size", "desc")


def extract_js(html, marker):
    """Return the text of the JS array/object literal that follows marker,
    scanning with string awareness so brackets inside strings don't count."""
    start = html.index(marker) + len(marker)
    opener = html[start]
    closer = {"[": "]", "{": "}"}[opener]
    depth = 0
    in_str = False
    esc = False
    for i in range(start, len(html)):
        ch = html[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == opener:
            depth += 1
        elif ch == closer:
            depth -= 1
            if depth == 0:
                return html[start:i + 1]
    raise ValueError(f"unterminated literal after {marker!r}")


def js_to_json(text, quote_keys=False):
    if quote_keys:
        keys = "|".join(CAREER_KEYS)
        text = re.sub(r"([{,]\s*)(" + keys + r")\s*:", r'\1"\2":', text)
    text = re.sub(r",(\s*[}\]])", r"\1", text)  # drop trailing commas
    return json.loads(text)


def load_dataset():
    html = INDEX.read_text(encoding="utf-8")
    careers = js_to_json(extract_js(html, "var CAREERS="), quote_keys=True)
    rank = js_to_json(extract_js(html, "var RANK="))
    emp = js_to_json(extract_js(html, "var EMP="))
    return careers, rank, emp


def build_db(careers, rank, emp):
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()
    con = sqlite3.connect(DB_PATH)
    con.execute("""
        CREATE TABLE occupations (
            title       TEXT PRIMARY KEY,
            median_pay  INTEGER,
            education   TEXT,
            majors      TEXT,
            employment  INTEGER,
            demand      INTEGER
        )""")
    rows = []
    for c in careers:
        r = rank.get(c["title"]) or [None, None]
        rows.append((
            c["title"],
            c["pay"],
            c["eduLabel"],
            c["majorLabel"],
            emp.get(c["title"], 0),
            r[0],
        ))
    con.executemany("INSERT INTO occupations VALUES (?,?,?,?,?,?)", rows)
    con.commit()
    return con


def summarize(con):
    def q(sql):
        return [dict(zip(("title", "value"), row)) for row in con.execute(sql)]

    top_employment = q("""
        SELECT title, employment AS value FROM occupations
        ORDER BY employment DESC, title ASC LIMIT 10""")
    top_pay = q("""
        SELECT title, median_pay AS value FROM occupations
        ORDER BY median_pay DESC, title ASC LIMIT 10""")
    by_education = [
        {"education": edu, "careers": n}
        for edu, n in con.execute("""
            SELECT education, COUNT(*) FROM occupations
            GROUP BY education ORDER BY COUNT(*) DESC, education ASC""")
    ]
    total = con.execute("SELECT COUNT(*) FROM occupations").fetchone()[0]
    return {
        "source": "BLS OEWS May 2025 career dataset embedded in index.html",
        "database": "data/occupations.db (table: occupations)",
        "total_careers": total,
        "top_10_by_employment": top_employment,
        "top_10_by_median_pay": top_pay,
        "careers_by_education_level": by_education,
    }


def main():
    careers, rank, emp = load_dataset()
    con = build_db(careers, rank, emp)
    summary = summarize(con)
    SUMMARY_PATH.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    con.close()
    print(f"Extracted {len(careers)} careers from index.html")
    print(f"Wrote {DB_PATH} and {SUMMARY_PATH}")
    top = summary["top_10_by_employment"][0]
    print(f"Top by employment: {top['title']} — {top['value']:,}")


if __name__ == "__main__":
    main()
