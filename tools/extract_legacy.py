#!/usr/bin/env python3
"""Step 1b: extract legacy cases + handbooks from the mirrored raw HTML.

Reads data/backup-legacy/raw/cases-cas-index.html tiles, fetches every
/cases/cas/<slug>/ detail page (read-only, via Bot proxy, 6 threads),
extracts structured records to data/backup-legacy/json/, and derives the
referenced R2 object manifest (unique /img/cas/... keys). Also extracts
the 7 production handbooks listed in the legacy app.js SECTORS.
No remote writes. Contact/personal fields are never extracted.
"""
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "backup-legacy"
RAW = OUT / "raw"
JSON = OUT / "json"
BASE = "https://landarch.top"
PROXY = "socks5h://127.0.0.1:10808"


class TextParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.texts = []  # (path_tuple, text)

    def handle_starttag(self, tag, attrs):
        self.stack.append(tag)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        t = data.strip()
        if t:
            self.texts.append((tuple(self.stack), t))


def strip_tags(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s)).strip()


def fetch(url: str, dest: Path) -> str:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        return dest.read_text(encoding="utf-8", errors="replace")
    for _ in range(3):
        r = subprocess.run(["curl.exe", "-sS", "--retry", "2", "-x", PROXY, "-o", str(dest), url],
                           capture_output=True, text=True, timeout=120)
        if dest.exists() and dest.stat().st_size > 0 and r.returncode == 0:
            break
    return dest.read_text(encoding="utf-8", errors="replace") if dest.exists() else ""


def parse_index(html: str):
    tiles = []
    pat = re.compile(
        r'<a class="tile" href="(?P<slug>[^"]+)/" data-type="(?P<type>[^"]*)" data-region="(?P<region>[^"]*)"[^>]*>\s*'
        r'<img src="(?P<img>[^"]+)"[^>]*>\s*<h2[^>]*>(?P<h2>.*?)</h2>\s*<p class="meta">(?P<meta>.*?)</p>',
        re.S)
    for m in pat.finditer(html):
        meta = strip_tags(m.group("meta"))
        ym = re.search(r"\b(19|20)\d{2}\b", meta)
        tiles.append({
            "slug": m.group("slug"), "title": strip_tags(m.group("h2")),
            "type": m.group("type"), "region": m.group("region"),
            "year": int(ym.group(0)) if ym else None,
            "metaLine": meta, "thumb400": m.group("img").lstrip("/"),
        })
    return tiles


def parse_case_detail(slug: str, html: str, tile: dict):
    title_m = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S)
    kicker_m = re.search(r'class="kicker"[^>]*>CAS[^<]*?(\d{4})', html)
    meta_m = re.search(r'<aside class="intro">\s*<p class="meta">(.*?)</p>\s*<p>(.*?)</p>', html, re.S)
    designer, meta_full, desc = "", tile["metaLine"], ""
    if meta_m:
        raw = meta_m.group(1)
        designer = strip_tags(raw.split("<br>")[0])
        meta_full = strip_tags(raw)
        desc = strip_tags(meta_m.group(2))
    images = []
    for m in re.finditer(r'href="(/img/cas/[^"]+)"', html):
        key = m.group(1).lstrip("/")
        if key not in images:
            images.append(key)
    year = tile["year"]
    if not year and kicker_m:
        year = int(kicker_m.group(1))
    if not year:
        ym = re.search(r"\b(19|20)\d{2}\b", meta_full)
        year = int(ym.group(0)) if ym else None
    return {
        "slug": slug,
        "title": strip_tags(title_m.group(1)) if title_m else tile["title"],
        "designer": designer, "metaLine": meta_full, "year": year,
        "type": tile["type"], "region": tile["region"],
        "description": desc, "images960": images, "thumb400": tile["thumb400"],
        "legacyUrl": f"/cases/cas/{slug}/",
    }


def parse_handbook(slug: str, html: str):
    title_m = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S)
    dek_m = re.search(r'class="dek">(.*?)</p>', html, re.S)
    en_m = re.search(r'class="script">(.*?)</span>', html, re.S)
    why_m = re.search(r'class="brief".*?<p class="why">(.*?)</p>', html, re.S)
    # sections: <section ... id="sN"> ... <h2 ..>..</h2> ... <p>..</p>
    sections = []
    for sm in re.finditer(r'<section[^>]*(?:id="(s\d+)")?[^>]*>(.*?)</section>', html, re.S):
        body = sm.group(2)
        hm = re.search(r"<h2[^>]*>(.*?)</h2>", body, re.S)
        if not hm:
            continue
        paras = [strip_tags(p) for p in re.findall(r"<p[^>]*>(.*?)</p>", body, re.S)]
        paras = [p for p in paras if p]
        if paras:
            sections.append({"id": sm.group(1) or "", "heading": strip_tags(hm.group(1)), "paras": paras})
    images = []
    seen = set()
    for m in re.finditer(r'<img src="([^"]+)"[^>]*alt="([^"]*)"', html):
        src = m.group(1)
        if src in seen or "decor" in src:
            continue
        seen.add(src)
        images.append({"src960": src, "alt": m.group(2)})
    num_m = re.search(r"CARNET DE CAS[^<]*<b>(\d+)</b>", html)

    def clean_caption(s):
        s = strip_tags(s or "")
        s = re.split(r"[©]|CC BY|Wikimedia|摄影[:：]", s)[0].strip()
        return s

    # Ordered reading blocks: intro, then per section heading -> figure -> paras.
    blocks = []
    if why_m:
        why_t = strip_tags(why_m.group(1))
        if why_t:
            blocks.append({"t": "p", "text": why_t})
    for sm in re.finditer(r'<section class="case-sec"[^>]*>(.*?)</section>', html, re.S):
        seg = sm.group(1)
        for tm in re.finditer(r"<h2[^>]*>(.*?)</h2>|<figure class=\"case-fig\"[^>]*>(.*?)</figure>|<p[^>]*>(.*?)</p>", seg, re.S):
            if tm.group(1) is not None:
                blocks.append({"t": "h", "text": strip_tags(tm.group(1))})
            elif tm.group(2) is not None:
                fig = tm.group(2)
                am = re.search(r'<a href="([^"]+)"[^>]*>\s*<img src="([^"]+)"[^>]*alt="([^"]*)"', fig, re.S)
                capm = re.search(r"<figcaption[^>]*>(.*?)</figcaption>", fig, re.S)
                if am:
                    blocks.append({"t": "fig", "src1600": am.group(1), "src": am.group(2),
                                   "alt": clean_caption(am.group(3)),
                                   "caption": clean_caption(capm.group(1) if capm else "")})
            elif tm.group(3) is not None:
                txt = strip_tags(tm.group(3))
                if txt:
                    blocks.append({"t": "p", "text": txt})
    return {
        "slug": slug, "num": int(num_m.group(1)) if num_m else None,
        "title": strip_tags(title_m.group(1)) if title_m else slug,
        "enTitle": strip_tags(en_m.group(1)) if en_m else "",
        "dek": strip_tags(dek_m.group(1)) if dek_m else "",
        "brief": strip_tags(why_m.group(1)) if why_m else "",
        "sections": sections, "images": images, "blocks": blocks,
        "legacyUrl": f"/cases/{slug}/",
    }


def main() -> int:
    JSON.mkdir(parents=True, exist_ok=True)
    (JSON / "cases").mkdir(exist_ok=True)
    (JSON / "handbooks").mkdir(exist_ok=True)
    index_html = (RAW / "cases-cas-index.html").read_text(encoding="utf-8", errors="replace")
    tiles = parse_index(index_html)
    print(f"index tiles: {len(tiles)}")
    (JSON / "cases-index-raw.json").write_text(json.dumps(tiles, ensure_ascii=False, indent=1), encoding="utf-8")

    def job(tile):
        slug = tile["slug"]
        dest = RAW / "cases" / f"{slug}.html"
        html = fetch(f"{BASE}/cases/cas/{slug}/", dest)
        rec = parse_case_detail(slug, html, tile)
        (JSON / "cases" / f"{slug}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
        return rec

    done, failed = [], []
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(job, t): t["slug"] for t in tiles}
        for fut in as_completed(futs):
            slug = futs[fut]
            try:
                done.append(fut.result())
            except Exception as e:  # noqa: BLE001
                failed.append({"slug": slug, "error": str(e)[:200]})
    print(f"case details ok={len(done)} failed={len(failed)}")
    if failed:
        print("FAILED:", failed[:10])

    appjs = (RAW / "app.js").read_text(encoding="utf-8", errors="replace")
    hb_slugs = sorted(set(re.findall(r"url:'cases/([a-z0-9-]+)/'", appjs)) - {"cas"})
    handbooks = []
    for slug in hb_slugs:
        dest = RAW / "handbooks" / f"{slug}.html"
        html = fetch(f"{BASE}/cases/{slug}/", dest)
        rec = parse_handbook(slug, html)
        (JSON / "handbooks" / f"{slug}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
        handbooks.append({"slug": slug, "num": rec["num"], "title": rec["title"],
                          "sections": len(rec["sections"]), "images": len(rec["images"])})
    print(f"handbooks: {handbooks}")

    keys = set()
    for rec in done:
        for k in rec["images960"]:
            keys.add(k)
        if rec["thumb400"]:
            keys.add(rec["thumb400"])
    manifest = [{"key": k} for k in sorted(keys)]
    (OUT / "r2-referenced-manifest.json").write_text(
        json.dumps({"source": "referenced by legacy cas index+details (not a bucket listing)",
                    "count": len(manifest), "objects": manifest}, ensure_ascii=False, indent=1), encoding="utf-8")
    types = {}
    regions = {}
    for t in tiles:
        types[t["type"]] = types.get(t["type"], 0) + 1
        regions[t["region"]] = regions.get(t["region"], 0) + 1
    summary = {"tiles": len(tiles), "details_ok": len(done), "details_failed": failed,
               "types": types, "regions": regions, "handbooks": handbooks,
               "referenced_r2_objects": len(manifest)}
    (JSON / "extract-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False)[:800])
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
