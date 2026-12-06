"""Tag JEE Main paper questions with the JEE course chapter they belong to, so they also join chapter practice.

    python -I scripts/jee-classify-papers.py resources/jee-main/questions.json content/jee content/exams/jee-main/*/*.yaml
    python -I scripts/jee-classify-papers.py resources/jee-main/questions.json content/jee --evaluate 600

No model is used. Each question is compared with the jee-data-base questions (TF-IDF over words and LaTeX command
names, cosine similarity), within its subject:
  - the most similar dataset question from the same year (cosine 0.6 or more) is the same question: it takes that question's chapter,
    and the dataset copy is listed in resources/jee-main/paper-matches.json so jee-practice.py can leave it out
    (one copy in practice, not two);
  - otherwise the chapter is a similarity-weighted vote of the 7 most similar dataset questions.
Subjects come from the paper's layout: three equal blocks, Physics, Chemistry, Mathematics (JEE Main's order).
Only chapters that exist in the generated course (content/jee) are chosen. Each question gets a `topic:` line;
rerunning replaces it. --evaluate N measures the vote on N dataset questions (2019 on) whose chapter is known,
leaving each one and its near-copies out.
"""
import argparse
import collections
import html
import json
import math
import random
import re
import sys
from pathlib import Path

SUBJECTS = ["physics", "chemistry", "mathematics"]
SAME = 0.85  # cosine at or above this: a near-copy (left out when measuring the vote)
SAME_YEAR = 0.6  # the best same-year, same-subject match at or above this is the same question (LaTeX spelling differs)
K = 7


def tokens(text: str) -> list[str]:
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)  # figure links
    return [t for t in re.findall(r"\\?[a-z]+|\d+", text.lower()) if len(t) > 1 or t.isdigit()]


class Index:
    def __init__(self, docs: list[dict]):
        self.docs = docs
        df = collections.Counter(t for d in docs for t in set(d["toks"]))
        n = len(docs)
        self.idf = {t: math.log((1 + n) / (1 + c)) + 1 for t, c in df.items()}
        for d in docs:
            d["vec"] = self.vector(d["toks"])

    def vector(self, toks: list[str]) -> dict[str, float]:
        tf = collections.Counter(toks)
        v = {t: (1 + math.log(c)) * self.idf.get(t, 1.0) for t, c in tf.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {t: x / norm for t, x in v.items()}

    def nearest(self, vec: dict[str, float], subject: str, skip=lambda d: False) -> list[tuple[float, dict]]:
        scored = []
        for d in self.docs:
            if d["subject"] != subject or skip(d):
                continue
            s = sum(x * d["vec"].get(t, 0.0) for t, x in vec.items())
            if s > 0:
                scored.append((s, d))
        scored.sort(key=lambda p: -p[0])
        return scored[:K]


def vote(near: list[tuple[float, dict]], allowed: set[str]) -> tuple[str | None, float]:
    score = collections.Counter()
    for s, d in near:
        if d["chapter"] in allowed:
            score[d["chapter"]] += s
    if not score:
        return None, 0.0
    (best, top), total = score.most_common(1)[0], sum(score.values())
    return best, top / total


def read_paper(path: Path) -> list[dict]:
    """The paper files are written by paper-from-pdf2quiz.py: every value is a JSON string on its own line."""
    qs, cur = [], None
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r'\s*- slug: (".*")$', line)
        if m:
            cur = {"slug": json.loads(m.group(1)), "text": ""}
            qs.append(cur)
            continue
        m = re.match(r'\s+(stem|[A-F]): (".*")$', line)
        if cur is not None and m:
            cur["text"] += " " + json.loads(m.group(2))
    return qs


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("dataset")
    ap.add_argument("course", help="the generated course folder, content/jee")
    ap.add_argument("papers", nargs="*")
    ap.add_argument("--evaluate", type=int, default=0)
    a = ap.parse_args()

    course = Path(a.course)
    allowed = {str(p.parent.relative_to(course)).replace("\\", "/") for p in course.glob("*/*/*/questions.yaml")}
    raw = json.load(open(a.dataset, encoding="utf-8"))
    docs = []
    for q in raw:
        text = (q["question"] or "") + " " + " ".join(o["content"] or "" for o in q["options"] or [])
        docs.append({"id": q["question_id"], "year": q["year"], "subject": q["subject"],
                     "chapter": f"{q['subject']}/{q['chpaterGroup']}/{q['chapter_key']}", "toks": tokens(text)})
    index = Index(docs)
    print(f"{len(docs)} dataset questions, {len(allowed)} course chapters")

    if a.evaluate:
        random.seed(20261206)
        sample = random.sample([d for d in docs if d["year"] >= 2019 and d["chapter"] in allowed], a.evaluate)
        right = collections.Counter()
        for d in sample:
            near = index.nearest(d["vec"], d["subject"], skip=lambda o, d=d: o is d or
                                 sum(x * o["vec"].get(t, 0.0) for t, x in d["vec"].items()) >= SAME)
            got, _ = vote(near, allowed)
            right[d["subject"], got == d["chapter"]] += 1
        for s in SUBJECTS:
            ok, n = right[s, True], right[s, True] + right[s, False]
            print(f"  {s}: {ok}/{n} = {ok / max(n, 1):.0%}")
        ok = sum(v for (s, t), v in right.items() if t)
        print(f"  all: {ok}/{a.evaluate} = {ok / a.evaluate:.0%}")

    matches_file = Path("resources/jee-main/paper-matches.json")
    matches = json.loads(matches_file.read_text(encoding="utf-8")) if matches_file.exists() else {}
    for paper in map(Path, a.papers):
        year = int(paper.parent.name)
        qs = read_paper(paper)
        top = max(int(q["slug"].rsplit("-", 1)[1]) for q in qs)
        block = math.ceil(top / 3)
        tags, same, low = {}, 0, []
        for q in qs:
            num = int(q["slug"].rsplit("-", 1)[1])
            subject = SUBJECTS[min((num - 1) // block, 2)]
            vec = index.vector(tokens(q["text"]))
            # The same question in the dataset: the best same-year match, each dataset question used once.
            twin = index.nearest(vec, subject, skip=lambda d: d["year"] != year or matches.get(d["id"], q["slug"]) != q["slug"])
            if twin and twin[0][0] >= SAME_YEAR and twin[0][1]["chapter"] in allowed:
                tags[q["slug"]] = twin[0][1]["chapter"]
                matches[twin[0][1]["id"]] = q["slug"]
                same += 1
                continue
            near = index.nearest(vec, subject)
            chapter, share = vote(near, allowed)
            if chapter:
                tags[q["slug"]] = chapter
                if share < 0.5:
                    low.append(q["slug"])
        # Write the tags: drop any old topic line, add one under each tagged slug.
        lines = [l for l in paper.read_text(encoding="utf-8").splitlines() if not re.match(r'\s+topic: "', l)]
        out = []
        for line in lines:
            out.append(line)
            m = re.match(r'(\s*)- slug: (".*")$', line)
            if m and json.loads(m.group(2)) in tags:
                out.append(f'{m.group(1)}  topic: "jee/{tags[json.loads(m.group(2))]}"')
        paper.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
        print(f"{paper}: {len(tags)}/{len(qs)} tagged ({same} matched in the dataset, {len(tags) - same} by vote; "
              f"{len(low)} with a weak vote)")
    matches_file.write_text(json.dumps(matches, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
