"""Build JEE chapter practice from the jee-data-base export.

    python -I scripts/jee-practice.py resources/jee-main/questions.json content/jee [resources/jee-main/katex-bad.json]

Reads the JSON export (see scripts/jee-export.py) and writes a `jee` course:
content/jee/<subject>/<chapter group>/<chapter>/questions.yaml. Only single-answer questions with a stored answer,
no images, inside the current syllabus and not marked bonus are kept. The dataset's own explanations are NOT copied:
each explanation is the answer and the paper it came from. content/jee/ is gitignored: the questions come from a
third-party dataset and must not be published.
"""
import collections
import html
import json
import re
import shutil
import sys
from html.parser import HTMLParser
from pathlib import Path


SMALL = {"and", "of", "in", "the", "on", "to", "for", "a", "an", "with"}
NAMES = {"mathematics": "Mathematics", "physics": "Physics", "chemistry": "Chemistry"}
FIXED = {"d-and-f-block-elements": "d- and f-Block Elements", "p-block-elements": "p-Block Elements",
         "s-block-elements": "s-Block Elements"}


class Skip(Exception):
    """The question can't be shown faithfully as Markdown."""


def title(slug: str) -> str:
    if slug in FIXED:
        return FIXED[slug]
    words = slug.split("-")
    return " ".join(w if (i and w in SMALL) else w.capitalize() for i, w in enumerate(words))


def text_math(s: str) -> str:
    """Wrap plain text for use inside KaTeX: \\text{…} with its special characters escaped."""
    s = s.replace("\\", "\\textbackslash ").replace("{", "\\{").replace("}", "\\}")
    s = re.sub(r"([#%&_^~$])", r"\\\1", s)
    return "\\text{" + s + "}"


class ToMarkdown(HTMLParser):
    INLINE = {"b": "**", "strong": "**", "i": "*", "em": "*"}
    IGNORED = {"span", "u", "tbody", "thead", "colgroup", "col", "div", "font"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.stack: list[str] = []
        self.table: list[list[str]] | None = None
        self.cell: list[str] | None = None
        self.skip_depth = 0

    def emit(self, s: str):
        (self.cell if self.cell is not None else self.out).append(s)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("img", "picture", "source", "svg", "math", "iframe"):
            raise Skip(tag)
        if tag == "style":
            self.skip_depth += 1
        elif tag == "p":
            self.emit("\n\n")
        elif tag == "br":
            self.emit("\n\n")
        elif tag in ("sub", "sup"):
            self.stack.append(tag)
            self.emit(f"\x00{tag}\x01")
        elif tag in self.INLINE:
            self.emit(self.INLINE[tag])
        elif tag == "table":
            if self.table is not None:
                raise Skip("nested table")
            self.table = []
        elif tag == "tr":
            if self.table is None:
                raise Skip("tr outside table")
            self.table.append([])
        elif tag in ("td", "th"):
            if a.get("colspan", "1") != "1" or a.get("rowspan", "1") != "1":
                raise Skip("merged cells")
            if self.table is None or not self.table:
                raise Skip("cell outside row")
            self.cell = []
        elif tag in ("ol", "ul", "li"):
            raise Skip("html list")
        elif tag not in self.IGNORED:
            raise Skip(f"tag {tag}")

    def handle_endtag(self, tag):
        if tag == "style":
            self.skip_depth -= 1
        elif tag in ("sub", "sup"):
            self.emit(f"\x00/{tag}\x01")
        elif tag in self.INLINE:
            self.emit(self.INLINE[tag])
        elif tag == "p":
            self.emit("\n\n")
        elif tag in ("td", "th") and self.cell is not None:
            md = finish("".join(self.cell)).replace("\n", " ").strip()
            # A pipe inside maths would split the cell.
            self.table[-1].append(md.replace("|", "\\vert "))
            self.cell = None
        elif tag == "table" and self.table is not None:
            rows = [r for r in self.table if r]
            self.table = None
            if not rows or len({len(r) for r in rows}) != 1:
                raise Skip("ragged table")
            n = len(rows[0])
            lines = ["| " + " | ".join(rows[0]) + " |", "|" + " --- |" * n]
            lines += ["| " + " | ".join(r) + " |" for r in rows[1:]]
            self.out.append("\n\n" + "\n".join(lines) + "\n\n")

    def handle_data(self, data):
        if self.skip_depth:
            return
        self.emit(data.replace("\xa0", " "))


def finish(s: str) -> str:
    """Turn the sub/sup markers into KaTeX and dollar-dollar maths into single-dollar inline maths."""
    s = re.sub(r"\$\$(.+?)\$\$", lambda m: "$" + m.group(1).strip().replace("\n", " ") + "$", s, flags=re.S)
    if "$$" in s:
        raise Skip("unbalanced $$")

    def script(m):
        tag, inner = m.group(1), m.group(2)
        if "$" in inner or "\x00" in inner:
            raise Skip("maths inside sub/sup")
        mark = "_" if tag == "sub" else "^"
        return "$" + mark + "{" + text_math(inner.strip()) + "}$" if inner.strip() else ""

    s = re.sub(r"\x00(sub|sup)\x01(.*?)\x00/\1\x01", script, s, flags=re.S)
    if "\x00" in s:
        raise Skip("unclosed sub/sup")
    return s


def to_md(raw: str) -> str:
    p = ToMarkdown()
    p.feed(raw or "")
    p.close()
    if p.table is not None:
        raise Skip("unclosed table")
    md = finish("".join(p.out))
    md = html.unescape(md)
    md = re.sub(r"[ \t]+\n", "\n", md)
    md = re.sub(r"\n{3,}", "\n\n", md)
    md = "\n".join(line.strip() if not line.startswith("|") else line for line in md.split("\n")).strip()
    if md.count("$") % 2:
        raise Skip("odd number of $")
    if not md:
        raise Skip("empty")
    lines = md.split("\n")
    item = re.compile(r"^\s*(\d+[.)]|[-*+])\s")
    for prev, cur in zip(lines, lines[1:]):
        # Same rule as lib/content/markdown-checks.ts foldedIntoList: a plain line right under a list item.
        if item.match(prev) and cur.strip() and not item.match(cur) and not cur.startswith((" ", "\t", "|")):
            raise Skip("line folded into list")
    return md


def convert(q: dict) -> dict:
    if q["type"] != "mcq":
        raise Skip(f"type {q['type']}")
    if q["isOutOfSyllabus"]:
        raise Skip("out of syllabus")
    if q["isBonus"]:
        raise Skip("bonus")
    if q["isImgQuestion"] or any(q["isImgOption"]):
        raise Skip("image")
    if len(q["correct_options"]) != 1:
        raise Skip("no answer")
    ids = [o["identifier"] for o in q["options"]]
    if len(ids) != 4:
        raise Skip("not 4 options")
    letters = "ABCD"
    letter_of = dict(zip(ids, letters))
    answer = letter_of.get(q["correct_options"][0])
    if not answer:
        raise Skip("answer not an option")
    options = {letter_of[o["identifier"]]: to_md(o["content"]) for o in q["options"]}
    if len(set(options.values())) != 4:
        raise Skip("duplicate options")
    paper = re.sub(r"\s*\(Online\)", "", q["paperTitle"] or "").strip() or f"JEE Main {q['year']}"
    return {
        "difficulty": q["difficulty"] or "medium",
        "stem": to_md(q["question"]),
        "options": options,
        "answer": answer,
        "explanation": f"Answer: ({answer}). From {paper}.",
        "source": paper,
    }


def to_yaml(data, indent: int = 0) -> str:
    """A small YAML writer: every string is double-quoted, which YAML reads exactly like a JSON string."""
    pad = " " * indent
    if isinstance(data, dict):
        lines = []
        for k, v in data.items():
            if isinstance(v, dict):
                lines.append(f"{pad}{k}:\n" + to_yaml(v, indent + 2))
            else:
                lines.append(f"{pad}{k}: {json.dumps(v, ensure_ascii=False)}")
        return "\n".join(lines)
    if isinstance(data, list):
        items = []
        for v in data:
            body = to_yaml(v, indent + 2)
            items.append(pad + "- " + body[indent + 2:])
        return "\n\n".join(items)
    return pad + json.dumps(data, ensure_ascii=False)


def main(src: str, dst: str, exclude_file: str | None = None):
    qs = json.load(open(src, encoding="utf-8"))
    # Slugs whose maths KaTeX can't render (from scripts/jee-katex-check.mjs).
    exclude = set(json.load(open(exclude_file, encoding="utf-8"))) if exclude_file else set()
    out = Path(dst)
    if out.exists():
        shutil.rmtree(out)
    skipped = collections.Counter()
    tree: dict = collections.defaultdict(lambda: collections.defaultdict(lambda: collections.defaultdict(list)))
    slugs: set[str] = set()
    # Newest first inside each chapter; ties keep a stable order by id.
    for q in sorted(qs, key=lambda q: (-(q["year"] or 0), str(q["examDate"] or ""), q["question_id"])):
        try:
            item = convert(q)
        except Skip as e:
            skipped[str(e).split(" ")[0] if str(e).startswith("tag") else str(e)] += 1
            continue
        slug = "jee-" + re.sub(r"[^a-z0-9]", "", q["question_id"].lower())
        if slug in slugs:
            slug += "-" + format(sum(ord(c) * (i + 1) for i, c in enumerate(q["question_id"])) % 4096, "x")
        if slug in slugs:
            skipped["slug clash"] += 1
            continue
        slugs.add(slug)
        if slug in exclude:
            skipped["maths KaTeX can't render"] += 1
            continue
        tree[q["subject"]][q["chpaterGroup"]][q["chapter_key"]].append({"slug": slug, **item})

    def write_yaml(path: Path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(to_yaml(data) + "\n", encoding="utf-8", newline="\n")

    write_yaml(out / "course.yaml", {"slug": "jee", "name": "JEE Main",
                                     "description": "Chapter-wise previous-year questions from JEE Main and AIEEE.",
                                     "position": 4})
    counts = {}
    for si, subject in enumerate(["mathematics", "physics", "chemistry"], 1):
        write_yaml(out / subject / "topic.yaml", {"slug": subject, "name": NAMES[subject],
                                                  "description": f"JEE Main {NAMES[subject]}, chapter by chapter.",
                                                  "position": si})
        for gi, group in enumerate(sorted(tree[subject]), 1):
            write_yaml(out / subject / group / "topic.yaml", {"slug": group, "name": title(group),
                                                              "description": f"{title(group)} chapters.",
                                                              "position": gi})
            for ci, chapter in enumerate(sorted(tree[subject][group]), 1):
                items = tree[subject][group][chapter]
                d = out / subject / group / chapter
                write_yaml(d / "topic.yaml", {"slug": chapter, "name": title(chapter),
                                              "description": f"Previous-year JEE Main questions on {title(chapter)}.",
                                              "position": ci})
                write_yaml(d / "questions.yaml", items)
                counts[f"{subject}/{group}/{chapter}"] = len(items)

    total = sum(counts.values())
    print(f"Wrote {total} questions in {len(counts)} chapters to {out}")
    for s in NAMES:
        print(f"  {NAMES[s]}: {sum(v for k, v in counts.items() if k.startswith(s + '/'))}")
    print("Skipped:", dict(skipped.most_common()))
    print("Smallest chapters:", sorted(counts.items(), key=lambda kv: kv[1])[:5])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
