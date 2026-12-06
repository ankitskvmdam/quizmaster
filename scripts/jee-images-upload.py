"""Copy every image used by a JEE question (question text and options) to ImageKit.

    python -I scripts/jee-images-upload.py resources/jee-main/questions.json --limit 5   # try 5 first
    python -I scripts/jee-images-upload.py resources/jee-main/questions.json             # then all

Keys come from the environment or from .env.local (never put them in this file):
    IMAGEKIT_PRIVATE_KEY=...
    IMAGEKIT_URL_ENDPOINT=https://ik.imagekit.io/<your id>

ImageKit fetches each image itself from its source URL, so nothing is downloaded to this machine. Each image gets a
fixed, hard-to-guess name (a hash of its source URL) in /jee/<subject>/<chapter>. Progress is saved to
resources/jee-main/imagekit-map.json ({source url: ImageKit url}) after every upload: stop at any time and run again
to continue. Images that still fail after retries are listed in resources/jee-main/imagekit-failed.json.

Upload API (from ImageKit's official Python SDK): POST https://upload.imagekit.io/api/v1/files/upload,
multipart/form-data, HTTP Basic auth with the private key as user name.
"""
import argparse
import base64
import concurrent.futures as cf
import hashlib
import json
import os
import re
import ssl
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

UPLOAD_URL = "https://upload.imagekit.io/api/v1/files/upload"


def tls_context() -> ssl.SSLContext:
    """Verify certificates with certifi's bundle when it's installed: some Python builds (e.g. the one Inkscape ships
    on Windows) have no usable system bundle."""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


TLS = tls_context()
MAP_FILE = Path("resources/jee-main/imagekit-map.json")
FAILED_FILE = Path("resources/jee-main/imagekit-failed.json")
IMG = re.compile(r'<img[^>]*?src="([^"]+)"')


def load_env(name: str) -> str | None:
    if os.environ.get(name):
        return os.environ[name]
    env = Path(".env.local")
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() == name:
                return value.strip().strip('"').strip("'")
    return None


def image_urls(questions: list[dict]) -> dict[str, str]:
    """Unique image URLs in question text and options, each with its ImageKit folder: /jee/<subject>/<chapter> of the
    first question (by id) that uses it. Explanations are not used by the app."""
    seen: dict[str, str] = {}
    for q in sorted(questions, key=lambda q: q["question_id"]):
        text = (q.get("question") or "") + "".join(o.get("content") or "" for o in q.get("options") or [])
        for url in IMG.findall(text):
            seen.setdefault(url.replace("&amp;", "&"), f"/jee/{q['subject']}/{q['chapter_key']}")
    return seen


def file_name(url: str) -> str:
    ext = re.sub(r"[^a-z0-9]", "", url.rsplit("?", 1)[0].rsplit(".", 1)[-1].lower())[:5] or "png"
    return hashlib.sha1(url.encode()).hexdigest()[:24] + "." + ext


def multipart(fields: dict[str, str]) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    body = b"".join(
        f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items()
    ) + f"--{boundary}--\r\n".encode()
    return body, f"multipart/form-data; boundary={boundary}"


def upload(url: str, folder: str, auth: str, private: bool) -> str:
    body, ctype = multipart({
        "file": url,
        "fileName": file_name(url),
        "folder": folder,
        "useUniqueFileName": "false",
        "overwriteFile": "true",
        "isPrivateFile": "true" if private else "false",
        "tags": "jee",
    })
    req = urllib.request.Request(UPLOAD_URL, data=body, method="POST",
                                 headers={"Authorization": auth, "Content-Type": ctype})
    delay = 2.0
    for attempt in range(6):
        try:
            with urllib.request.urlopen(req, timeout=120, context=TLS) as r:
                return json.load(r)["url"]
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:200]
            if e.code in (401, 403):
                raise SystemExit(f"ImageKit refused the key (HTTP {e.code}): {detail}") from None
            if e.code != 429 and e.code < 500:
                raise RuntimeError(f"HTTP {e.code}: {detail}") from None
            last = f"HTTP {e.code}: {detail}"
        except (urllib.error.URLError, TimeoutError) as e:
            last = str(e)
        time.sleep(delay)
        delay = min(delay * 2, 60)
    raise RuntimeError(f"gave up after 6 tries: {last}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("questions", help="questions.json from scripts/jee-export.py")
    ap.add_argument("--limit", type=int, help="upload at most this many new images (to try it out)")
    ap.add_argument("--workers", type=int, default=4, help="uploads at a time (default 4)")
    ap.add_argument("--private", action="store_true", help="mark files private (served only through signed URLs)")
    a = ap.parse_args()

    key = load_env("IMAGEKIT_PRIVATE_KEY")
    if not key:
        sys.exit("Set IMAGEKIT_PRIVATE_KEY in .env.local or the environment.")
    auth = "Basic " + base64.b64encode(f"{key}:".encode()).decode()

    urls = image_urls(json.load(open(a.questions, encoding="utf-8")))
    done: dict[str, str] = json.loads(MAP_FILE.read_text(encoding="utf-8")) if MAP_FILE.exists() else {}
    todo = [u for u in urls if u not in done][: a.limit]
    print(f"{len(urls)} images in all, {len(done)} already uploaded, uploading {len(todo)} now")

    lock = threading.Lock()
    failed: dict[str, str] = {}
    count = 0

    def one(u: str):
        nonlocal count
        try:
            ik = upload(u, urls[u], auth, a.private)
        except RuntimeError as e:
            with lock:
                failed[u] = str(e)
            return
        with lock:
            done[u] = ik
            count += 1
            MAP_FILE.write_text(json.dumps(done, indent=1), encoding="utf-8")
            if count % 50 == 0 or count == len(todo):
                print(f"  {count}/{len(todo)} uploaded, {len(failed)} failed")

    try:
        with cf.ThreadPoolExecutor(a.workers) as ex:
            list(ex.map(one, todo))
    except KeyboardInterrupt:
        print("Stopped; run again to continue.")
    FAILED_FILE.write_text(json.dumps(failed, indent=1), encoding="utf-8")
    print(f"Done: {len(done)} of {len(urls)} images on ImageKit, {len(failed)} failed this run"
          + (f" (see {FAILED_FILE})" if failed else ""))
    if done:
        print("Example:", next(iter(done.values())))


if __name__ == "__main__":
    main()
