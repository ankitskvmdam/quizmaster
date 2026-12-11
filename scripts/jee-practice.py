"""Build JEE chapter practice from the jee-data-base export.

    python -I scripts/jee-practice.py resources/jee-main/questions.json content/jee [resources/jee-main/katex-bad.json]
        [--oos chemistry] [--images resources/jee-main/imagekit-map.json] [--image-endpoint https://ik.imagekit.io/<id>]
        --oos keeps that subject's out-of-syllabus questions, tagged out-of-syllabus

Reads the JSON export (see scripts/jee-export.py) and writes a `jee` course:
content/jee/<subject>/<chapter group>/<chapter>/questions.yaml. Only single-answer questions with a stored answer,
inside the current syllabus and not marked bonus are kept; questions with figures only once every figure is on ImageKit. The dataset's own explanations are NOT copied:
each explanation is the answer and the paper it came from. content/jee/ is gitignored: the questions come from a
third-party dataset and must not be published.
"""
import argparse
import collections
import html
import importlib.util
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
        self.colspan = 1
        self.skip_depth = 0

    def emit(self, s: str):
        (self.cell if self.cell is not None else self.out).append(s)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "img":
            # Figures are served from ImageKit (scripts/jee-images-upload.py); one not uploaded yet keeps the question out.
            ik = IMAGES.get(html.unescape(a.get("src") or ""))
            if not ik:
                raise Skip("image not on ImageKit")
            self.emit(f"\n\n![figure]({ik})\n\n" if self.cell is None else f"![figure]({ik})")
            return
        if tag in ("picture", "source"):
            return
        if tag in ("svg", "math", "iframe"):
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
            if a.get("rowspan", "1") != "1":
                raise Skip("merged rows")
            if self.table is None or not self.table:
                raise Skip("cell outside row")
            # A cell merged across columns is followed by empty cells, so every row keeps the same width.
            self.colspan = int(a.get("colspan") or 1)
            self.cell = []
        elif tag in ("ol", "ul"):
            if self.cell is not None or self.table is not None:
                raise Skip("list in table")
            self.emit("\n\n")
        elif tag == "li":
            self.emit("\n\n- ")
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
            self.table[-1].extend([""] * (self.colspan - 1))
            self.cell = None
        elif tag in ("ol", "ul", "li"):
            self.emit("\n\n")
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


def braced(s: str, start: int) -> int:
    """Index just past the {…} group that opens at s[start]; -1 if the braces don't close."""
    depth = 0
    for i in range(start, len(s)):
        if s[i] == "{" and (i == 0 or s[i - 1] != "\\"):
            depth += 1
        elif s[i] == "}" and s[i - 1] != "\\":
            depth -= 1
            if depth == 0:
                return i + 1
    return -1


def plain_tex_to_katex(m: str) -> str:
    """Rewrite plain-TeX constructs KaTeX doesn't know (\\matrix, \\eqalign, \\root, \\buildrel) into ones it does."""
    for macro, env in (("\\pmatrix", "pmatrix"), ("\\matrix", "matrix"), ("\\eqalign", "aligned")):
        while True:
            i = m.find(macro + "{")
            if i < 0:
                i = m.find(macro + " {")
            if i < 0:
                break
            j = m.index("{", i)
            end = braced(m, j)
            if end < 0:
                raise Skip("unclosed " + macro)
            body = m[j + 1:end - 1].replace("\\cr", "\\\\")
            m = m[:i] + "\\begin{" + env + "}" + body + "\\end{" + env + "}" + m[end:]
    m = re.sub(r"\\root\s*(\{[^{}]*\}|\S+)\s*\\of", lambda r: "\\sqrt[" + r.group(1).strip("{}") + "]", m)
    m = re.sub(r"\\buildrel\s*(\{[^{}]*\}|\S+)\s*\\over\s*(\{[^{}]*\}|\S+)",
               lambda r: "\\overset{" + r.group(1).strip("{}") + "}{" + r.group(2).strip("{}") + "}", m)
    return m


# The plain-TeX "½" idiom some questions use for small fractions: \raise…\hbox{$\scriptstyle 1$}…\lower…\hbox{…}
NICEFRAC = re.compile(r"\\raise[\d.]+ex\\hbox\{\$\\scriptstyle\s*([^$]*)\$\}\s*\\kern-?[\d.]+em/"
                      r"\\kern-?[\d.]+em\s*\\lower[\d.]+ex\\hbox\{\$\\scriptstyle\s*([^$]*)\$\}")


def finish(s: str) -> str:
    """Turn the sub/sup markers into KaTeX and dollar-dollar maths into single-dollar inline maths."""
    s = NICEFRAC.sub(lambda r: "\\tfrac{" + r.group(1).strip() + "}{" + r.group(2).strip() + "}", s)
    s = re.sub(r"\$\$(.+?)\$\$",
               lambda m: "$" + plain_tex_to_katex(m.group(1).strip().replace("\n", " ")) + "$", s, flags=re.S)
    if "$$" in s:
        raise Skip("unbalanced $$")

    def script(m):
        tag, inner = m.group(1), m.group(2)
        if "\x00" in inner:
            raise Skip("nested sub/sup")
        mark = "_" if tag == "sub" else "^"
        # Text and maths mixed inside one sub/sup: text goes in \text{}, maths goes in as it is.
        parts = re.split(r"\$([^$]*)\$", inner)
        tex = "".join(
            (p if i % 2 else (text_math(p) if p.strip() else "")) for i, p in enumerate(parts)
        ).strip()
        return "$" + mark + "{" + tex + "}$" if tex else ""

    s = re.sub(r"\x00(sub|sup)\x01(.*?)\x00/\1\x01", script, s, flags=re.S)
    if "\x00" in s:
        raise Skip("unclosed sub/sup")
    return s


# Dataset question ids that a paper file already holds (resources/jee-main/paper-matches.json).
EXCLUDED_IDS: set[str] = set()

# Source image URL → ImageKit URL, from resources/jee-main/imagekit-map.json (loaded in main).
IMAGES: dict[str, str] = {}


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


def convert(q: dict, oos_subjects: frozenset[str] = frozenset()) -> dict:
    if q["type"] != "mcq":
        raise Skip(f"type {q['type']}")
    oos = bool(q["isOutOfSyllabus"])
    if oos and q["subject"] not in oos_subjects:
        raise Skip("out of syllabus")
    if q["isBonus"]:
        raise Skip("bonus")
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
    item = {
        "difficulty": q["difficulty"] or "medium",
        "stem": to_md(q["question"]),
        "options": options,
        "answer": answer,
        "explanation": f"Answer: ({answer}). From {paper}."
        + (" This question is outside the current JEE Main syllabus." if oos else ""),
        "source": paper,
    }
    if oos:
        item["tags"] = ["out-of-syllabus"]
    return item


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


def main(src: str, dst: str, exclude_file: str | None = None, oos_subjects: frozenset[str] = frozenset()):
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
        if q["question_id"] in EXCLUDED_IDS:
            # The chapter stays even if every one of its questions is now a paper's: paper questions are tagged to it.
            tree[q["subject"]][q["chpaterGroup"]][q["chapter_key"]]  # noqa: B018 (creates the chapter)
            skipped["in a previous-year paper"] += 1
            continue
        try:
            item = convert(q, oos_subjects)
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
                if items:  # a chapter whose questions all live in papers has no file of its own
                    write_yaml(d / "questions.yaml", items)
                counts[f"{subject}/{group}/{chapter}"] = len(items)

    total = sum(counts.values())
    print(f"Wrote {total} questions in {len(counts)} chapters to {out}")
    for s in NAMES:
        print(f"  {NAMES[s]}: {sum(v for k, v in counts.items() if k.startswith(s + '/'))}")
    print("Skipped:", dict(skipped.most_common()))
    print("Smallest chapters:", sorted(counts.items(), key=lambda kv: kv[1])[:5])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Build JEE chapter practice from the jee-data-base export.")
    ap.add_argument("src", help="questions.json from scripts/jee-export.py")
    ap.add_argument("dst", help="output folder, normally content/jee")
    ap.add_argument("exclude", nargs="?", help="JSON list of slugs to leave out (from scripts/jee-katex-check.mjs)")
    ap.add_argument("--oos", default="", help="comma-separated subjects whose out-of-syllabus questions to keep, tagged")
    ap.add_argument("--images", help="imagekit-map.json from scripts/jee-images-upload.py; without it, image questions are left out")
    ap.add_argument("--exclude-matches", help="paper-matches.json from scripts/jee-classify-papers.py: dataset questions "
                    "that are also in a paper (tagged to the same chapter) are left out, so practice has one copy")
    ap.add_argument("--image-endpoint", help="ImageKit URL endpoint (e.g. https://ik.imagekit.io/<id>): link every image "
                    "where the upload script puts it, even if it isn't uploaded yet")
    a = ap.parse_args()
    if a.image_endpoint:
        # The upload script names each file deterministically, so its URL is known before it's uploaded.
        spec = importlib.util.spec_from_file_location("jee_upload", Path(__file__).with_name("jee-images-upload.py"))
        up = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(up)
        folders = up.image_urls(json.load(open(a.src, encoding="utf-8")))
        IMAGES.update({u: f"{a.image_endpoint.rstrip('/')}{folder}/{up.file_name(u)}" for u, folder in folders.items()})
    if a.images:
        IMAGES.update(json.load(open(a.images, encoding="utf-8")))
    if a.exclude_matches:
        EXCLUDED_IDS.update(json.load(open(a.exclude_matches, encoding="utf-8")))
    main(a.src, a.dst, a.exclude, frozenset(s for s in a.oos.split(",") if s))
