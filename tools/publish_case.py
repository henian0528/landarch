#!/usr/bin/env python3
"""Step 3a: publish one new case.

Usage:
  python tools/publish_case.py <case_dir> [--slug SLUG] [--dry-run] [--workers 4]

<case_dir> holds the source images (jpg/png/webp, any size) and meta.json:
  {"title": "...", "enTitle": "...", "designer": "...", "location": "...",
   "year": 2026, "type": "公园", "region": "国内",
   "description": "...", "tags": ["..."]}

Pipeline: Pillow -> NN-960.webp (quality 86) + NN-2000.webp (quality 90,
never upscaled) -> `wrangler r2 object put --remote` with
Cache-Control: public, max-age=31536000, immutable ->
writes data/new-cases/<slug>.json (merged by tools/build_site_data.py).
Existing R2 objects are never deleted. Credentials stay in wrangler login
state / .env only; nothing secret is read or printed here.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile

NPX = shutil.which("npx") or "npx.cmd"
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUCKET = "landarch-cas-img"
IMG_HOST = "https://img.landarch.top"
CACHE = "public, max-age=31536000, immutable"
IMG_EXT = {".jpg", ".jpeg", ".png", ".webp"}


def slugify(s: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s or "case"


def make_variant(src: Path, dest: Path, width: int, q: int) -> dict:
    from PIL import Image

    im = Image.open(src).convert("RGB")
    w, h = im.size
    tw = min(width, w)
    th = max(1, round(h * tw / w)) if w else h
    im.resize((tw, th), Image.LANCZOS).save(dest, "WEBP", quality=q, method=6)
    return {"width": tw, "bytes": dest.stat().st_size}


def wrangler_put(local: Path, key: str) -> dict:
    base = [NPX, "wrangler", "r2", "object", "put", f"{BUCKET}/{key}",
            f"--file={local}", "--remote", "--content-type=image/webp"]
    r = subprocess.run(base + [f"--cache-control={CACHE}"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    if r.returncode == 0:
        return {"key": key, "cache_control": "set"}
    # older wrangler without --cache-control: retry bare and say so loudly.
    r2 = subprocess.run(base, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    if r2.returncode != 0:
        raise RuntimeError(f"wrangler put failed for {key}: {(r2.stderr or r2.stdout)[-300:]}")
    return {"key": key, "cache_control": "NOT SET (wrangler lacks flag; fix via S3 put)"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("case_dir")
    ap.add_argument("--slug")
    ap.add_argument("--dry-run", action="store_true", help="generate webps locally, upload nothing")
    ap.add_argument("--hd", action="store_true", help="also generate 2000px/q90 reading variant (deep handbooks)")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    case_dir = Path(args.case_dir).resolve()
    meta_path = case_dir / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8-sig")) if meta_path.exists() else {}
    slug = args.slug or slugify(str(meta.get("slug") or meta.get("enTitle") or case_dir.name))
    images = sorted(p for p in case_dir.iterdir() if p.is_file() and p.suffix.lower() in IMG_EXT)
    if not images:
        print(f"no images in {case_dir}"); return 1
    if not meta.get("title"):
        print("meta.json needs at least: title"); return 1

    if not args.dry_run:
        who = subprocess.run([NPX, "wrangler", "whoami"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
        if "not authenticated" in (who.stdout + who.stderr).lower():
            print("wrangler not logged in: run `npx wrangler login` first (Step 0)."); return 1

    tmp = Path(tempfile.mkdtemp(prefix=f"publish-{slug}-"))
    jobs = []
    keys960 = []
    for i, src in enumerate(images, 1):
        nn = f"{i:02d}"
        # Default single-tier (2026-12-20): 1400px/q84 for ordinary cases.
        # --hd (deep handbooks / explicit) adds 2000px/q90. Never upscale.
        p1400 = tmp / f"{nn}-1400.webp"
        info = make_variant(src, p1400, 1400, 84)
        k1400 = f"img/cas/{slug}/{nn}-1400.webp"
        jobs.append((p1400, k1400))
        detail_key = k1400
        msg = f"{src.name} -> 1400:{info['bytes']}B"
        if args.hd:
            p2000 = tmp / f"{nn}-2000.webp"
            info2 = make_variant(src, p2000, 2000, 90)
            k2000 = f"img/cas/{slug}/{nn}-2000.webp"
            jobs.append((p2000, k2000))
            detail_key = k2000
            msg += f" 2000:{info2['bytes']}B"
        keys960.append(detail_key)
        print(msg)

    if args.dry_run:
        print(f"DRY-RUN slug={slug} planned objects={len(jobs)} tmp={tmp}")
        for _, k in jobs:
            print(f"  put {BUCKET}/{k} cache={CACHE}")
        return 0

    results = []
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(wrangler_put, local, key): key for local, key in jobs}
        for fut in as_completed(futs):
            results.append(fut.result())
    bad_cache = [r["key"] for r in results if "NOT SET" in r["cache_control"]]
    if bad_cache:
        print(f"WARNING cache-control not set on: {bad_cache}")

    rec = {
        "slug": slug, "title": meta["title"], "enTitle": meta.get("enTitle") or "",
        "designer": meta.get("designer") or "", "location": meta.get("location") or "",
        "year": meta.get("year"), "type": meta.get("type") or "其他",
        "region": meta.get("region") or "", "description": meta.get("description") or "",
        "metaLine": " · ".join(x for x in [meta.get("designer"), meta.get("location"), str(meta.get("year") or "")] if x),
        "tags": meta.get("tags") or [meta.get("type") or "其他"],
        "images960": keys960,  # detail-preferred keys (2000 variants)
        "thumb400": f"img/cas/{slug}/01-1400.webp",
        "legacyUrl": f"/cases/cas/{slug}/",
        "source": "publish_case.py",
    }
    out = ROOT / "data" / "new-cases"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{slug}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"published slug={slug} objects={len(results)} index-record=data/new-cases/{slug}.json")
    print("next: npm --prefix site run build && wrangler deploy --env preview (after acceptance)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
