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
import re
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


def served_name(path: Path) -> str:
    """p5_q1_1-<8 hex of its content>.png: a re-cropped figure gets a new name, so no cache serves the old one."""
    import hashlib
    return f"{path.stem}-{hashlib.sha1(path.read_bytes()).hexdigest()[:8]}{path.suffix}"


def upload_file(path: Path, folder: str, auth: str) -> str:
    data = base64.b64encode(path.read_bytes()).decode()
    body, ctype = up.multipart({
        "file": data,
        "fileName": served_name(path),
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
    wrong = [(n, first[n]["answer"], key[n]) for n in key if str(first[n]["answer"]).strip() != key[n]]
    if wrong:
        sys.exit(f"Answer key disagrees with the questions: {wrong}")
    return [first[n] for n in nums]


MATH_SEGMENT = re.compile(r"(\$\$.+?\$\$|\$[^$]+\$)", re.DOTALL)
# A word with LaTeX in it: a command, or a sub/superscript (\rho_{oil}, v^2, 10^{-3}, \frac{1}{2}mv^2).
MATHY_WORD = re.compile(r"\S*(?:\\[A-Za-z]+|[_^]\{?[\w\-+]+\}?)\S*")
MATH_JOINER = re.compile(r"^[=<>+\-*/×]$|^\d+(?:\.\d+)?$")


# Control sequences that start with "n". Any other "\n" is an escaped line break ("\nwhere", "\nThe", "\n2").
N_COMMANDS = ("e|eq|u|abla|ot|otin|i|leq|geq|less|gtr|ewline|olimits|mid|parallel|sim|cong|subseteq|supseteq|exists|"
              "atural|earrow|warrow|eg|Rightarrow|Leftarrow|rightarrow|leftarrow|leftrightarrow|vdash|prec|succ|"
              "geqslant|leqslant|ormalsize")
LINE_BREAK = re.compile(rf"\\n(?!(?:{N_COMMANDS})(?![A-Za-z]))")
BLANK = re.compile(r"\$\s*\\?_(?:\s*\\?_)*\s*([.,]?)\s*\$")
DELIMITER = re.compile(r"\\[()\[\]]")
BLANK_RUN = re.compile(r"(?:\\?_\s*){2,}")
BLANK_MARK = "\x00"  # a fill-in blank, kept out of the maths wrapping; written as \_\_\_\_ at the end
MATHY = re.compile(r"[\\^_{}=<>+\-*/0-9]")


def normalize(text: str) -> str:
    """Before wrapping: blanks written as maths ($____$), escaped line breaks, \\( \\) and \\[ \\] delimiters (made $
    outside maths, dropped inside it), and a few commands KaTeX lacks."""
    text = BLANK.sub(lambda m: f" {BLANK_MARK}{m.group(1)} ", text)
    text = text.replace("\\textdegree", "^\\circ").replace("\\-", "")
    text = re.sub(r"\\mu(?=[A-Z])", r"\\mu ", text)
    out = []
    for i, part in enumerate(MATH_SEGMENT.split(text)):
        if i % 2:
            fence = "$$" if part.startswith("$$") else "$"
            inner = DELIMITER.sub(" ", LINE_BREAK.sub(" ", part[len(fence):-len(fence)]))
            # A blank inside maths ($____m.$, $x = ____$): the blank goes out as text, the rest stays maths.
            bits = BLANK_RUN.split(inner)
            if len(bits) > 1:
                out.append(f" {BLANK_MARK} ".join(f"{fence}{b.strip()}{fence}" if MATHY.search(b) else b.strip() for b in bits))
                continue
            out.append(f"{fence}{inner}{fence}")
        else:
            out.append(BLANK_RUN.sub(f" {BLANK_MARK} ", DELIMITER.sub("$", LINE_BREAK.sub("\n", part))))
    return "".join(out)


def repair_latex(text: str, whole: bool = False) -> str:
    """Fix pdf2quiz slips (see normalize), and
    LaTeX written without $…$. An option made only of LaTeX is wrapped whole; in a sentence, each run of mathy words
    (with the operators and numbers between them) is wrapped on its own. Text already inside $…$ is left alone."""
    text = normalize(text)
    parts = MATH_SEGMENT.split(text)
    out = []
    for i, part in enumerate(parts):
        if i % 2 or "\\" not in part and "^" not in part and "_" not in part:
            out.append(part)
            continue
        if whole and len(parts) == 1 and MATHY_WORD.search(part):
            out.append(f"${part.strip()}$")
            continue
        tokens = re.split(r"(\s+)", part)
        run: list[str] = []
        pieces: list[str] = []

        def flush():
            # A run ends on a mathy word: trailing spaces, operators and numbers go back outside the maths.
            trailer: list[str] = []
            while run and not MATHY_WORD.fullmatch(run[-1]):
                trailer.insert(0, run.pop())
            if run:
                pieces.append(f"${''.join(run)}$")
            pieces.extend(trailer)
            run.clear()

        for tok in tokens:
            if MATHY_WORD.fullmatch(tok) or (run and (not tok.strip() or MATH_JOINER.match(tok))):
                run.append(tok)
            else:
                flush()
                pieces.append(tok)
        flush()
        out.append("".join(pieces))
    text = "".join(out)
    if BLANK_MARK not in text:
        return text
    text = re.sub(f" *{BLANK_MARK} *", r" \\_\\_\\_\\_ ", text)
    return re.sub(r"(\\_) +([.,;:)])", r"\1\2", text).replace("  ", " ").strip()


def figure_owner(label: str) -> str:
    """pdf2quiz labels a figure "question", an option key ("A"), or "option A"."""
    label = label.strip()
    return label.split()[-1] if label.lower().startswith("option ") else label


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
    ap.add_argument("--skip", default="", help="question numbers to leave out, e.g. 42,55 (checked by eye or by the render check)")
    ap.add_argument("--skip-reason", default="its text did not convert cleanly", help="why --skip questions are left out")
    a = ap.parse_args()

    folder = Path(a.folder)
    questions = read_questions(folder)
    skip = {int(n) for n in a.skip.split(",") if n.strip()}
    left_out: list[tuple[int, str]] = [(n, "missing from the source") for n in
                                       sorted(set(range(1, max(q["num"] for q in questions) + 1)) - {q["num"] for q in questions})]
    endpoint = (up.load_env("IMAGEKIT_URL_ENDPOINT") or "").rstrip("/")
    key = up.load_env("IMAGEKIT_PRIVATE_KEY")
    if not endpoint or (not key and not a.no_upload):
        sys.exit("Set IMAGEKIT_URL_ENDPOINT and IMAGEKIT_PRIVATE_KEY in .env.local.")
    auth = "Basic " + base64.b64encode(f"{key}:".encode()).decode() if key else ""
    ik_folder = f"/exams/{a.exam}/{a.slug}"

    out_questions = []
    uploaded = 0
    for q in questions:
        if q["num"] in skip:
            left_out.append((q["num"], a.skip_reason))
            continue
        files = [folder / "images" / f"p{q['page']}_q{q['idx']}_{k}.png" for k in range(1, len(q.get("figures") or []) + 1)]
        missing = [f.name for f in files if not f.exists()]
        if missing:
            left_out.append((q["num"], "its figures are missing from the source"))
            continue
        owners = [figure_owner(f["for"]) for f in q.get("figures") or []]
        keys = [o["key"] for o in q["options"]]
        # Picture options sometimes come labelled "question": all options blank, one "question" figure per option.
        if keys and all(not o["text"].strip() for o in q["options"]) and not any(w in keys for w in owners) \
                and owners.count("question") == len(keys):
            owners = keys[:]
        if any(not o["text"].strip() and o["key"] not in owners for o in q["options"]):
            left_out.append((q["num"], "its picture options could not be separated"))
            continue
        figs: dict[str, list[str]] = {}
        for img, owner in zip(files, owners):
            url = f"{endpoint}{ik_folder}/{served_name(img)}" if a.no_upload else upload_file(img, ik_folder, auth)
            uploaded += 0 if a.no_upload else 1
            figs.setdefault(owner, []).append(f"![figure]({url})")
        stem = "\n\n".join([repair_latex(q["text"].strip()), *figs.get("question", [])]).strip()
        # A line starting "+ " is a reaction ("+ Br₂ → A"), not a Markdown list item.
        stem = re.sub(r"^\+ ", r"\\+ ", stem, flags=re.M)
        # A line right after a list would fold into its last item: end the list with a blank line.
        stem = re.sub(r"(^(?:[-*]|\d+[.)]) [^\n]*)\n(?!\n|[-*] |\d+[.)] )", r"\1\n\n", stem, flags=re.M)
        options = {}
        for o in q["options"]:
            options[o["key"]] = " ".join([repair_latex(o["text"].strip(), whole=True), *figs.get(o["key"], [])]).strip()
        if options:
            answer = str(q["answer"]).strip()
            if answer not in options:  # two keys (a dropped or bonus question), or a misread key
                left_out.append((q["num"], f"its answer key entry ({answer}) is not one option"))
                continue
        else:
            answer = canonical_number(str(q["answer"]))
            if answer is None:
                left_out.append((q["num"], "its answer key entry is not a plain number"))
                continue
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

    source = a.source
    if left_out:
        source += " Left out: " + ", ".join(f"Q{n} ({why})" for n, why in sorted(left_out)) + "."
        print("Left out:", ", ".join(f"Q{n} ({why})" for n, why in sorted(left_out)))
    header = {"slug": a.slug, "title": a.title, "date": a.date, "label": a.label, "source": source}
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(practice.to_yaml(header) + "\nquestions:\n" + practice.to_yaml(out_questions, 2) + "\n",
                   encoding="utf-8", newline="\n")
    n_num = sum("options" not in q for q in out_questions)
    print(f"Wrote {len(out_questions)} questions ({len(out_questions) - n_num} with options, {n_num} numerical) to {out}; "
          f"{uploaded} figures uploaded to {ik_folder}")


if __name__ == "__main__":
    main()
