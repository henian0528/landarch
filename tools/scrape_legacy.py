#!/usr/bin/env python3
"""Step 1: mirror the legacy production site's data assets (read-only).

Fetches landarch.top through the local Bot proxy, downloads same-origin
HTML/CSS/JS/JSON/text assets referenced by the homepage (plus any .json
URLs found inside the downloaded JS), and writes a manifest with sizes.
Images are NOT downloaded; only their URLs are recorded in the manifest.
Never writes to the remote.
"""
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urljoin, urlparse

BASE = "https://landarch.top/"
PROXY = "socks5h://127.0.0.1:10808"
OUT = Path(__file__).resolve().parent.parent / "data" / "backup-legacy"
RAW = OUT / "raw"
JSONDIR = OUT / "json"
SKIP_EXT = (".woff2", ".woff", ".ttf", ".otf", ".jpg", ".jpeg", ".png", ".gif", ".webp", ".avif", ".ico", ".mp4")


def curl(url: str, dest: Path) -> dict:
    dest.parent.mkdir(parents=True, exist_ok=True)
    code = "000"
    err = ""
    for _ in range(3):
        if dest.exists() and dest.stat().st_size > 0:
            code = "200(cached)"
            err = ""
            break
        r = subprocess.run(
            ["curl.exe", "-sS", "--retry", "2", "-x", PROXY, "-o", str(dest), url],
            capture_output=True, text=True, timeout=120,
        )
        err = (r.stderr or "")[-200:]
        if dest.exists() and dest.stat().st_size > 0 and r.returncode == 0:
            code = "200"
            break
        code = str(r.returncode)
    return {"url": url, "file": str(dest.relative_to(OUT.parent.parent)) if dest.is_relative_to(OUT.parent.parent) else str(dest),
            "http": code, "bytes": dest.stat().st_size if dest.exists() else 0, "curl_err": err}


def main() -> int:
    RAW.mkdir(parents=True, exist_ok=True)
    JSONDIR.mkdir(parents=True, exist_ok=True)
    manifest = []
    man = curl(BASE, RAW / "index.html")
    manifest.append(man)
    html = (RAW / "index.html").read_text(encoding="utf-8", errors="replace")
    refs = sorted(set(re.findall(r'(?:src|href)="([^"]+)"', html)))
    js_texts = []
    seen = set()
    for ref in refs:
        if ref.startswith(("data:", "mailto:", "#", "javascript:")):
            continue
        url = urljoin(BASE, ref)
        p = urlparse(url)
        if p.netloc != "landarch.top":
            continue
        if p.path.lower().endswith(SKIP_EXT):
            manifest.append({"url": url, "file": None, "http": "skipped-binary", "bytes": 0, "curl_err": ""})
            continue
        if url in seen:
            continue
        seen.add(url)
        # local mirror name: strip query, keep path
        rel = p.path.lstrip("/") or "index.html"
        dest = RAW / rel
        if p.path.endswith("/") or not Path(p.path).suffix:
            dest = RAW / (rel.rstrip("/") + ".html") if rel != "index.html" else dest
        m = curl(url, dest)
        manifest.append(m)
        if p.path.endswith(".js") and dest.exists():
            js_texts.append((url, dest.read_text(encoding="utf-8", errors="replace")))
        if p.path.endswith(".json") and dest.exists():
            # keep a copy under json/ by basename
            (JSONDIR / Path(p.path).name).write_bytes(dest.read_bytes())
    # hunt json / api URLs inside JS
    extra = set()
    for _, text in js_texts:
        for m in re.finditer(r'["\'](/[A-Za-z0-9_./-]+\.json[^"\']*)["\']', text):
            extra.add(m.group(1))
        for m in re.finditer(r'fetch\(\s*["\'`]([^"\'`]+)["\'`]', text):
            u = m.group(1)
            if ".json" in u or "/api/" in u or "/cas" in u:
                extra.add(u)
    for ref in sorted(extra):
        url = urljoin(BASE, ref)
        if url in seen or urlparse(url).netloc != "landarch.top":
            continue
        seen.add(url)
        rel = urlparse(url).path.lstrip("/")
        dest = RAW / rel
        m = curl(url, dest)
        manifest.append(m)
        if urlparse(url).path.endswith(".json") and dest.exists():
            (JSONDIR / Path(urlparse(url).path).name).write_bytes(dest.read_bytes())
    # analysis notes: pattern hits in JS (counts/snippets for the handoff)
    notes = {}
    for pat in [r"/img/cas/", r"cases", r"/cas/", r"fetch\(", r"\.json", r"656", r"handbook|carnet"]:
        hits = []
        for url, text in js_texts:
            n = len(re.findall(pat, text, flags=re.I))
            if n:
                hits.append(f"{url}: {n}")
        notes[pat] = hits
    (OUT / "manifest.json").write_text(json.dumps({"base": BASE, "files": manifest}, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "js-patterns.json").write_text(json.dumps(notes, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"homepage bytes: {man['bytes']}")
    for m in manifest:
        print(m["http"], m["bytes"], m["url"])
    print("notes:", json.dumps(notes, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
