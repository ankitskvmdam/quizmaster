"""Turn a pdf2quiz question-paper folder into a QuizMaster previous-year paper.

    python -I scripts/paper-from-pdf2quiz.py <pdf2quiz folder> content/exams/jee-main/2026/2026-01-21-s1.yaml \
        --slug 2026-01-21-s1 --title "JEE Main 2026 (21 Jan, Shift 1)" --date 2026-01-21 --label "21 Jan, Shift 1" \
        --prefix jee-main-2026-01-21-s1 --source "..."

The folder holds pages/page_NNN.json ({"questions": [{num, text, options: [{key, text}], answer, figures: [{for}]}]})
and images/p<page>_q<n>_<k>.png, the k-th figure of the n-th question on that page, in the order of its `figures`
list; `for` is "question" or an option key. A question with no options is numerical: its answer is a number.
Questions that appear again later (an answer-key page: no text, only num and answer) are checked against the first
copy, and the script stops if any answer differs.

Figures are uploaded to ImageKit under /exams/<exam>/<paper slug>/ (keys from .env.local, as for
scripts/jee-images-upload.py) and linked from the Markdown. Rerunning re-uploads them under the same names.
"""
import argparse
import base64
import glob
import importlib.util
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent


def load(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


up = load("jee_upload", "jee-images-upload.py")
practice = load("jee_practice", "jee-practice.py")


def canonical_number(s: str) -> str | None:
    """Mirror of canonicalNumber in lib/answers.ts."""
    import re
    m = re.fullmatch(r"([+-]?)(\d*)(?:\.(\d*))?", s.strip().replace(",", ""))
    if not m or (not m.group(2) and not m.group(3)):
        return None
    whole = m.group(2).lstrip("0") or "0"
    frac = (m.group(3) or "").rstrip("0")
    body = f"{whole}.{frac}" if frac else whole
    return f"-{body}" if m.group(1) == "-" and body != "0" else body


def upload_file(path: Path, folder: str, auth: str) -> str:
    data = base64.b64encode(path.read_bytes()).decode()
    body, ctype = up.multipart({
        "file": data,
        "fileName": path.name,
        "folder": folder,
        "useUniqueFileName": "false",
        "overwriteFile": "true",
        "tags": "pyq",
    })
    req = urllib.request.Request(up.UPLOAD_URL, data=body, method="POST", headers={"Authorization": auth, "Content-Type": ctype})
    try:
        with urllib.request.urlopen(req, timeout=120, context=up.TLS) as r:
            return json.load(r)["url"]
    except urllib.error.HTTPError as e:
        sys.exit(f"ImageKit refused {path.name}: HTTP {e.code} {e.read().decode(errors='replace')[:200]}")


def read_questions(folder: Path) -> list[dict]:
    first: dict[int, dict] = {}
    key: dict[int, str] = {}
    for f in sorted(glob.glob(str(folder / "pages" / "page_*.json"))):
        page = int(Path(f).stem.split("_")[1])
        for i, q in enumerate(json.load(open(f, encoding="utf-8")).get("questions", []), 1):
            if q["num"] in first:
                key[q["num"]] = str(q["answer"]).strip()
            else:
                first[q["num"]] = dict(q, page=page, idx=i)
    nums = sorted(first)
    if nums != list(range(1, len(nums) + 1)):
        sys.exit(f"Questions are not numbered 1..{len(nums)}: {nums}")
    wrong = [(n, first[n]["answer"], key[n]) for n in key if str(first[n]["answer"]).strip() != key[n]]
    if wrong:
        sys.exit(f"Answer key disagrees with the questions: {wrong}")
    return [first[n] for n in nums]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("folder")
    ap.add_argument("out")
    ap.add_argument("--slug", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--date", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--prefix", required=True, help="question slug prefix, e.g. jee-main-2026-01-21-s1")
    ap.add_argument("--source", required=True)
    ap.add_argument("--exam", default="jee-main")
    ap.add_argument("--no-upload", action="store_true", help="link figures where they would be, without uploading")
    a = ap.parse_args()

    folder = Path(a.folder)
    questions = read_questions(folder)
    endpoint = (up.load_env("IMAGEKIT_URL_ENDPOINT") or "").rstrip("/")
    key = up.load_env("IMAGEKIT_PRIVATE_KEY")
    if not endpoint or (not key and not a.no_upload):
        sys.exit("Set IMAGEKIT_URL_ENDPOINT and IMAGEKIT_PRIVATE_KEY in .env.local.")
    auth = "Basic " + base64.b64encode(f"{key}:".encode()).decode() if key else ""
    ik_folder = f"/exams/{a.exam}/{a.slug}"

    out_questions = []
    uploaded = 0
    for q in questions:
        figs: dict[str, list[str]] = {}
        for k, fig in enumerate(q.get("figures") or [], 1):
            img = folder / "images" / f"p{q['page']}_q{q['idx']}_{k}.png"
            if not img.exists():
                sys.exit(f"Q{q['num']}: missing figure {img.name}")
            url = f"{endpoint}{ik_folder}/{img.name}" if a.no_upload else upload_file(img, ik_folder, auth)
            uploaded += 0 if a.no_upload else 1
            figs.setdefault(fig["for"], []).append(f"![figure]({url})")
        stem = "\n\n".join([q["text"].strip(), *figs.get("question", [])]).strip()
        options = {}
        for o in q["options"]:
            options[o["key"]] = " ".join([o["text"].strip(), *figs.get(o["key"], [])]).strip()
        if options:
            answer = str(q["answer"]).strip()
            if answer not in options:
                sys.exit(f"Q{q['num']}: answer {answer} is not an option")
        else:
            answer = canonical_number(str(q["answer"]))
            if answer is None:
                sys.exit(f"Q{q['num']}: numerical answer {q['answer']!r} is not a number")
        item = {
            "slug": f"{a.prefix}-{q['num']:03d}",
            "difficulty": "medium",
            "stem": stem,
        }
        if options:
            item["options"] = options
        item["answer"] = answer
        item["explanation"] = f"Answer: {'(' + answer + ')' if options else answer}. From {a.title}."
        out_questions.append(item)

    header = {"slug": a.slug, "title": a.title, "date": a.date, "label": a.label, "source": a.source}
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(practice.to_yaml(header) + "\nquestions:\n" + practice.to_yaml(out_questions, 2) + "\n",
                   encoding="utf-8", newline="\n")
    n_num = sum("options" not in q for q in out_questions)
    print(f"Wrote {len(out_questions)} questions ({len(out_questions) - n_num} with options, {n_num} numerical) to {out}; "
          f"{uploaded} figures uploaded to {ik_folder}")


if __name__ == "__main__":
    main()
