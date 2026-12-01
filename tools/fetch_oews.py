#!/usr/bin/env python3
"""Refresh the project's data from the authoritative source: BLS OEWS.

The weekly GitHub Actions job runs this script. It tries to download the
latest national OEWS estimates straight from the Bureau of Labor Statistics,
updates the SQLite database with the fresh employment / median-wage figures
for the occupations this project tracks, and regenerates data/summary.json.

If anything goes wrong (no network, BLS changes the file layout, nothing
matches), it falls back to rebuilding the database from the dataset embedded
in index.html via tools/build_data.py — so the scheduled job always leaves
valid artifacts behind and never fails the workflow.

Usage:  python3 tools/fetch_oews.py     (needs: pip install openpyxl)
"""

import io
import json
import re
import sqlite3
import sys
import urllib.request
import zipfile
from pathlib import Path

# Reuse the summary logic (and paths) from build_data.py so summary.json
# always has exactly the same shape, whichever path produced it.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_data

DB_PATH = build_data.DB_PATH
SUMMARY_PATH = build_data.SUMMARY_PATH

# Try the newest OEWS release first, then the previous year's file.
OEWS_URLS = [
    "https://www.bls.gov/oes/special-requests/oesm25nat.zip",  # May 2025
    "https://www.bls.gov/oes/special-requests/oesm24nat.zip",  # May 2024
]

# BLS rejects non-browser clients, so send an ordinary browser User-Agent.
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0 Safari/537.36"
    )
}

# The project's titles are often singular ("Registered Nurse") while BLS
# titles are plural ("Registered Nurses"), and a few differ more than that.
# Map normalized project title -> normalized BLS title for the known cases;
# everything else relies on an exact normalized match.
ALIASES = {
    "home health and personal care aide": "home health and personal care aides",
    "general and operations manager": "general and operations managers",
    "registered nurse": "registered nurses",
    "customer service representative": "customer service representatives",
    "heavy truck driver": "heavy and tractor trailer truck drivers",
    "janitor and cleaner": "janitors and cleaners except maids and housekeeping cleaners",
    "software developer": "software developers",
    "accountant and auditor": "accountants and auditors",
    "bookkeeping and accounting clerk": "bookkeeping accounting and auditing clerks",
    "nursing assistant": "nursing assistants",
    "elementary school teacher": "elementary school teachers except special education",
}


def normalize(title):
    """Lowercase a title and strip punctuation so project titles and BLS
    titles can be compared apples-to-apples."""
    title = title.lower().replace("&", " and ")
    title = re.sub(r"[^a-z0-9 ]", " ", title)   # commas, hyphens, etc. -> space
    return re.sub(r"\s+", " ", title).strip()


def clean_number(value):
    """Turn an OEWS cell into an int, or None if it holds no usable number.

    OEWS uses '*' (estimate not released) and '#' (at the top of the wage
    range) instead of numbers, and formats big numbers with commas."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return int(value)
    text = str(value).replace(",", "").replace("$", "").strip()
    if text in ("", "*", "#", "-", "**"):
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def download_workbook(url):
    """Download one OEWS zip and return (workbook_bytes, workbook_name)
    for the largest .xlsx inside it."""
    request = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=60) as response:
        payload = response.read()
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        sheets = [n for n in archive.namelist() if n.lower().endswith(".xlsx")]
        if not sheets:
            raise ValueError(f"no .xlsx workbook inside {url}")
        # The national data workbook is by far the biggest file in the zip.
        name = max(sheets, key=lambda n: archive.getinfo(n).file_size)
        return archive.read(name), Path(name).name


def read_oews_rows(workbook_bytes):
    """Parse the OEWS workbook into {normalized_title: (employment, pay)}.

    Finds the header row by looking for OCC_TITLE, then reads TOT_EMP
    (total employment) and A_MEDIAN (annual median wage) by column name."""
    import openpyxl  # imported lazily so the fallback works without it

    wb = openpyxl.load_workbook(io.BytesIO(workbook_bytes), read_only=True)
    ws = wb.active
    rows = ws.iter_rows(values_only=True)

    header = None
    for row in rows:  # scan the first rows until the header shows up
        if row and any(str(c).strip() == "OCC_TITLE" for c in row if c):
            header = [str(c).strip() if c else "" for c in row]
            break
    if header is None:
        raise ValueError("OCC_TITLE header not found in workbook")
    col = {name: header.index(name) for name in ("OCC_TITLE", "TOT_EMP", "A_MEDIAN")}

    data = {}
    for row in rows:
        if not row or not row[col["OCC_TITLE"]]:
            continue
        title = normalize(str(row[col["OCC_TITLE"]]))
        employment = clean_number(row[col["TOT_EMP"]])
        pay = clean_number(row[col["A_MEDIAN"]])
        if employment is not None or pay is not None:
            data[title] = (employment, pay)
    wb.close()
    return data


def update_database(bls_data):
    """Update employment / median_pay in occupations.db for every project
    occupation that matches a BLS row. Returns (matched, updated)."""
    con = sqlite3.connect(DB_PATH)
    titles = [r[0] for r in con.execute("SELECT title FROM occupations")]
    matched = updated = 0
    for title in titles:
        key = normalize(title)
        bls_title = ALIASES.get(key, key)
        if bls_title not in bls_data:
            continue
        matched += 1
        employment, pay = bls_data[bls_title]
        # Only overwrite a column when BLS gave us a real number for it.
        assignments, params = [], []
        if employment is not None:
            assignments.append("employment = ?")
            params.append(employment)
        if pay is not None:
            assignments.append("median_pay = ?")
            params.append(pay)
        if assignments:
            params.append(title)
            con.execute(
                f"UPDATE occupations SET {', '.join(assignments)} WHERE title = ?",
                params,
            )
            updated += 1
    con.commit()
    return con, matched, updated


def write_summary(con, source_note):
    """Regenerate data/summary.json with build_data.py's exact queries,
    swapping only the 'source' note to say where the numbers came from."""
    summary = build_data.summarize(con)
    summary["source"] = source_note
    SUMMARY_PATH.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")


def run_fallback(reason):
    """Rebuild DB + summary from index.html, exactly like build_data.py."""
    print(f"FALLBACK {reason}")
    careers, rank, emp = build_data.load_dataset()
    con = build_data.build_db(careers, rank, emp)
    summary = build_data.summarize(con)
    SUMMARY_PATH.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    con.close()
    return 0


def main():
    last_error = None
    for url in OEWS_URLS:
        try:
            workbook_bytes, workbook_name = download_workbook(url)
            bls_data = read_oews_rows(workbook_bytes)
            con, matched, updated = update_database(bls_data)
            if matched == 0:
                con.close()
                raise ValueError("downloaded OEWS data matched 0 project occupations")
            write_summary(
                con,
                f"BLS OEWS national estimates ({workbook_name}), "
                "refreshed by tools/fetch_oews.py",
            )
            con.close()
            print(f"FETCHED_FRESH {workbook_name} matched={matched} updated={updated}")
            return 0
        except Exception as exc:  # any data-source problem -> try next / fall back
            last_error = exc
    return run_fallback(f"{type(last_error).__name__}: {last_error}")


if __name__ == "__main__":
    sys.exit(main())
