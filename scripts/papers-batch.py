"""Import every pdf2quiz JEE Main paper folder in one go, through scripts/paper-from-pdf2quiz.py.

    python -I scripts/papers-batch.py D:/projects/pdf2quiz/question-papers --no-upload      # dry: write YAML, no upload
    python -I scripts/papers-batch.py D:/projects/pdf2quiz/question-papers --skips skips.json

Folder names give the paper: JEE-Main-<year>[-<day>-<month>][-Shift-<n>][-Online|-Offline]-PYQ-AcadXL_html.
Each paper is written to content/exams/jee-main/<year>/<slug>.yaml. Papers already in content/exams/jee-main are left
alone (pass --overwrite to redo them). --skips is a JSON {slug: [question numbers]} from paper-render-check.tsx --json:
those questions are left out as "its formula did not convert cleanly".
"""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent
OUT = HERE.parent / "content" / "exams" / "jee-main"
MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
MONTH_NAME = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
# Folders that are not papers of their own.
IGNORE = {
    "JEE-Main-2018-15-Apr-PYQ-AcadXL_html",  # the same paper as 2018-15-Apr-Shift-1-Online
    "JEE-Main-2026-21-January-Shift-1-PYQ-AcadXL_html",  # imported from its _html_claude copy
}
# The AIEEE 2012 offline paper's folder carries no date.
DATES = {("2012", "offline"): "2012-04-29"}
NAME = re.compile(r"^JEE-Main-(\d{4})(?:-(\d{1,2})-([A-Za-z]+))?(?:-Shift-(\d))?(?:-(Online|Offline))?-PYQ-AcadXL_html$")


def describe(folder: str) -> dict | None:
    m = NAME.match(folder)
    if not m:
        return None
    year, day, month, shift, mode = m.groups()
    mode = (mode or "").lower()
    if day:
        mon = MONTHS[month[:3].lower()]
        date = f"{year}-{mon:02d}-{int(day):02d}"
        when = f"{int(day)} {MONTH_NAME[mon]}"
    elif (year, mode) in DATES:
        date, when = DATES[year, mode], ""
    else:
        return None  # 2009-2011: one paper a year, imported on their own
    slug = date + (f"-s{shift}" if shift else "") + ("-online" if mode == "online" and not shift else "")
    label = ", ".join(x for x in [when, f"Shift {shift}" if shift else "", mode.capitalize()] if x)
    aieee = int(year) <= 2012
    title = f"JEE Main {year} ({'AIEEE, ' if aieee else ''}{label})"
    long_when = f"{int(day)} {month}" if day else ""
    source = (f"AcadXL PDF of the {'AIEEE' if aieee else 'JEE Main'} {year} paper"
              + (f", {long_when}" if long_when else "") + (f" Shift {shift}" if shift else "")
              + (f" ({mode})" if mode else "") + ", with its answer key.")
    return {"year": year, "slug": slug, "date": date, "label": label, "title": title, "source": source}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("root")
    ap.add_argument("--no-upload", action="store_true")
    ap.add_argument("--skips", help="JSON {slug: [numbers]} of questions to leave out")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--only", help="comma-separated slugs")
    a = ap.parse_args()
    skips = json.loads(Path(a.skips).read_text(encoding="utf-8")) if a.skips else {}
    only = set(a.only.split(",")) if a.only else None
    failed, done, unknown = [], 0, []
    for folder in sorted(os.listdir(a.root)):
        path = Path(a.root) / folder
        if not path.is_dir() or folder in IGNORE or not (path / "pages").is_dir():
            continue
        p = describe(folder)
        if p is None:
            unknown.append(folder)
            continue
        if only and p["slug"] not in only:
            continue
        out = OUT / p["year"] / f"{p['slug']}.yaml"
        if out.exists() and not a.overwrite and only is None:
            continue
        cmd = [sys.executable, "-I", str(HERE / "paper-from-pdf2quiz.py"), str(path), str(out),
               "--slug", p["slug"], "--title", p["title"], "--date", p["date"], "--label", p["label"],
               "--prefix", f"jee-main-{p['slug']}", "--source", p["source"],
               "--skip", ",".join(map(str, skips.get(p["slug"], []))),
               "--skip-reason", "its formula did not convert cleanly"]
        if a.no_upload:
            cmd.append("--no-upload")
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        tail = (r.stdout + r.stderr).strip().splitlines()
        if r.returncode:
            failed.append((folder, tail[-1] if tail else "?"))
            print(f"FAIL {p['slug']}: {tail[-1] if tail else '?'}", flush=True)
        else:
            done += 1
            print(f"ok   {p['slug']}: {tail[-1]}", flush=True)
    print(f"\n{done} written, {len(failed)} failed, {len(unknown)} folder names not understood: {unknown}")


if __name__ == "__main__":
    main()
