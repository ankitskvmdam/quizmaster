"""Export the jee-data-base pickle (release v007, DataBaseChapters) to JSON without running any code from it.
Only two classes are allowed; anything else stops the load.

    python -I scripts/jee-export.py resources/jee-main/raw/DataBaseChapters-v007.pkl resources/jee-main/questions.json"""
import json
import pickle
import sys


class Chapter:  # stand-in: BUILD only fills __dict__
    pass


class Question:
    pass


ALLOWED = {("core.chapter", "Chapter"): Chapter, ("core.question", "Question"): Question}


class SafeUnpickler(pickle.Unpickler):
    def find_class(self, module, name):
        if (module, name) in ALLOWED:
            return ALLOWED[(module, name)]
        raise pickle.UnpicklingError(f"blocked: {module}.{name}")


src, dst = sys.argv[1], sys.argv[2]
with open(src, "rb") as f:
    chapters = SafeUnpickler(f).load()

out = []
for key, ch in chapters.items():
    for q in ch.__dict__["question_dict"].values():
        d = dict(q.__dict__)
        d["chapter_key"] = key
        out.append(d)

with open(dst, "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False)
print(f"{len(chapters)} chapters, {len(out)} questions -> {dst}")
