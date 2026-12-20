#!/usr/bin/env python3
"""Step 3a: publish one new case.

Usage:
  python tools/publish_case.py <case_dir> [--slug SLUG] [--dry-run] [--workers 4]

<case_dir> holds the source images (jpg/png/webp, any size) and meta.json:
  {"title": "...", "enTitle": "...", "designer": "...", "location": "...",
   "year": 2026, "type": "公园", "region": "国内",
   "description": "...", "tags": ["..."]}

Pipeline: Pillow -> NN-480.webp (quality 82) + NN-1600.webp (quality 85,
never upscaled) -> `wrangler r2 object put --remote` with
Cache-Control: public, max-age=31536000, immutable ->
writes data/new-cases/<slug>.json (merged by tools/build_site_data.py).
Existing R2 objects are never deleted. Credentials stay in wrangler login
state / .env only; nothing secret is read or printed here.
"""
import argparse
import json
import re
import subprocess
import sys
import tempfile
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


def make_variants(src: Path, out480: Path, out1600: Path) -> dict:
    from PIL import Image

    im = Image.open(src).convert("RGB")
    w, h = im.size

    def save(width, dest, q):
        tw = min(width, w)
        th = max(1, round(h * tw / w)) if w else h
        im.resize((tw, th), Image.LANCZOS).save(dest, "WEBP", quality=q, method=6)
        return {"width": tw, "bytes": dest.stat().st_size}

    return {"480": save(480, out480, 82), "1600": save(1600, out1600, 85)}


def wrangler_put(local: Path, key: str) -> dict:
    base = ["npx", "wrangler", "r2", "object", "put", f"{BUCKET}/{key}",
            f"--file={local}", "--remote", "--content-type=image/webp"]
    r = subprocess.run(base + [f"--cache-control={CACHE}"], capture_output=True, text=True, timeout=600)
    if r.returncode == 0:
        return {"key": key, "cache_control": "set"}
    # older wrangler without --cache-control: retry bare and say so loudly.
    r2 = subprocess.run(base, capture_output=True, text=True, timeout=600)
    if r2.returncode != 0:
        raise RuntimeError(f"wrangler put failed for {key}: {(r2.stderr or r2.stdout)[-300:]}")
    return {"key": key, "cache_control": "NOT SET (wrangler lacks flag; fix via S3 put)"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("case_dir")
    ap.add_argument("--slug")
    ap.add_argument("--dry-run", action="store_true", help="generate webps locally, upload nothing")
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
        who = subprocess.run(["npx", "wrangler", "whoami"], capture_output=True, text=True, timeout=180)
        if "not authenticated" in (who.stdout + who.stderr).lower():
            print("wrangler not logged in: run `npx wrangler login` first (Step 0)."); return 1

    tmp = Path(tempfile.mkdtemp(prefix=f"publish-{slug}-"))
    jobs = []
    keys960 = []
    for i, src in enumerate(images, 1):
        nn = f"{i:02d}"
        p480, p1600 = tmp / f"{nn}-480.webp", tmp / f"{nn}-1600.webp"
        info = make_variants(src, p480, p1600)
        k480 = f"img/cas/{slug}/{nn}-480.webp"
        k1600 = f"img/cas/{slug}/{nn}-1600.webp"
        k960 = f"img/cas/{slug}/{nn}-960.webp"  # generated name kept for frontend chain parity
        keys960.append(k1600)
        print(f"{src.name} -> 480:{info['480']['bytes']}B 1600:{info['1600']['bytes']}B")
        jobs.append((p480, k480)); jobs.append((p1600, k1600))
        # also store a 960 reading variant from the same source (no upscale)
        p960 = tmp / f"{nn}-960.webp"
        from PIL import Image
        im = Image.open(src).convert("RGB"); w, h = im.size; tw = min(960, w)
        im.resize((tw, max(1, round(h * tw / w))), Image.LANCZOS).save(p960, "WEBP", quality=85, method=6)
        jobs.append((p960, k960))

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
        "images960": keys960,  # detail-preferred keys (1600 variants)
        "thumb400": f"img/cas/{slug}/01-480.webp",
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
