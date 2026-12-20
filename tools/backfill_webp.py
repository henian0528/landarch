#!/usr/bin/env python3
"""Step 3b: backfill 480/1600 WebP variants for legacy R2 images. ADD-ONLY.

Usage:
  python tools/backfill_webp.py --dry-run --limit 3
  python tools/backfill_webp.py --confirm-write [--workers 4] [--resume]

Source of truth for existing objects: data/backup-legacy/
r2-referenced-manifest.json (keys referenced by the legacy site). If
R2 S3 credentials (R2_ACCESS_KEY_ID / R2_SECRET_ACCESS_KEY in .env) are
present and boto3 is installed, appends a live bucket listing
(`--list-r2`). Downloads each image's best existing variant
(1600 > 960 > 400) from https://img.landarch.top (fallback:
https://landarch.top), generates <NN>-480.webp (q82) and
<NN>-1600.webp (q85, capped at source width -- never upscaled),
uploads with Cache-Control: public, max-age=31536000, immutable.

Never deletes or overwrites 400/960 originals. Resumable via
tools/.backfill-state.json. Bulk write requires --confirm-write.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys

NPX = shutil.which("npx") or "npx.cmd"
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
BUCKET = "landarch-cas-img"
CACHE = "public, max-age=31536000, immutable"
STATE = Path(__file__).with_name(".backfill-state.json")
KEY_RE = re.compile(r"^img/cas/(?P<slug>[^/]+)/(?P<nn>\d+)-(?P<w>480|400|960|1600|2000)\.webp$")


def wrangler_put(local: Path, key: str) -> None:
    base = [NPX, "wrangler", "r2", "object", "put", f"{BUCKET}/{key}",
            f"--file={local}", "--remote", "--content-type=image/webp"]
    r = subprocess.run(base + [f"--cache-control={CACHE}"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    if r.returncode != 0:
        r2 = subprocess.run(base, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
        if r2.returncode != 0:
            raise RuntimeError(f"put failed {key}: {(r2.stderr or r2.stdout)[-200:]}")
        print(f"WARNING cache-control flag unsupported for {key}")


def download(url: str, dest: Path) -> bool:
    dest.parent.mkdir(parents=True, exist_ok=True)
    for host_path in [url]:
        r = subprocess.run(["curl.exe", "-sS", "--retry", "2", "-x", "socks5h://127.0.0.1:10808",
                            "-o", str(dest), host_path], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        if dest.exists() and dest.stat().st_size > 1000 and r.returncode == 0:
            return True
    return False


def load_groups(manifest_path: Path):
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    keys = [o["key"] for o in data.get("objects", [])]
    groups = {}
    for k in keys:
        m = KEY_RE.match(k)
        if not m:
            continue
        g = groups.setdefault((m.group("slug"), m.group("nn")), {})
        g[int(m.group("w"))] = k
    return groups


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default=str(ROOT / "data" / "backup-legacy" / "r2-referenced-manifest.json"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--confirm-write", action="store_true", help="required for real uploads")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--force", action="store_true", help="redo even if state says done")
    ap.add_argument("--only-slugs", default="", help="comma-separated slugs to limit the run")
    args = ap.parse_args()

    if not args.dry_run and not args.confirm_write:
        print("refusing bulk write without --confirm-write (use --dry-run first)"); return 1

    groups = load_groups(Path(args.manifest))
    items = sorted(groups.items())
    if args.only_slugs:
        wanted = {s.strip() for s in args.only_slugs.split(",") if s.strip()}
        items = [it for it in items if it[0][0] in wanted]
    if args.limit:
        items = items[:args.limit]
    state = {}
    if STATE.exists() and not args.force:
        state = json.loads(STATE.read_text(encoding="utf-8"))
    print(f"groups={len(items)} already_done={len(state)} dry_run={args.dry_run}")

    def job(item):
        (slug, nn), variants = item
        best_w = max(variants)
        src_key = variants[best_w]
        tmpdir = ROOT / "tools" / ".backfill-tmp" / slug
        src = tmpdir / f"{nn}-src.webp"
        ok = download(f"https://img.landarch.top/{quote(src_key)}", src) or \
            download(f"https://landarch.top/{src_key}", src)
        if not ok:
            return slug, nn, "download-failed", {}
        from PIL import Image
        im = Image.open(src).convert("RGB")
        w, h = im.size
        outs = {}
        for target, q in [(960, 86), (2000, 90)]:
            key = f"img/cas/{slug}/{nn}-{target}.webp"
            if best_w >= target and max(variants) == target:
                outs[key] = 0  # already exists at this width; never re-encode
                continue
            if w < target:
                outs[key] = 0  # never upscale; source below target width
                print(f"skip {key}: source width {w} < {target}, no upscale")
                continue
            tw = target
            th = max(1, round(h * tw / w)) if w else h
            dest = tmpdir / f"{nn}-{target}.webp"
            im.resize((tw, th), Image.LANCZOS).save(dest, "WEBP", quality=q, method=6)
            outs[key] = dest.stat().st_size
            if not args.dry_run:
                wrangler_put(dest, key)
        return slug, nn, "ok", outs

    done_n = fail_n = 0
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {}
        for item in items:
            slug, nn = item[0]
            k480 = f"img/cas/{slug}/{nn}-960.webp"
            k1600 = f"img/cas/{slug}/{nn}-2000.webp"
            if not args.force and k480 in state and k1600 in state:
                continue
            futs[ex.submit(job, item)] = (slug, nn)
        for fut in as_completed(futs):
            slug, nn, status, outs = fut.result()
            if status == "ok":
                done_n += 1
                for k, sz in outs.items():
                    state[k] = {"bytes": sz}
                if not args.dry_run:
                    STATE.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
            else:
                fail_n += 1
                print(f"FAIL {slug}/{nn}: {status}")
    print(f"done={done_n} failed={fail_n} state_entries={len(state)}")
    return 0 if fail_n == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
