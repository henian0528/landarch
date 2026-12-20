#!/usr/bin/env python3
"""Migrate legacy handbook images (Workers Assets on landarch.top) into R2.

Collects every figure file referenced by handbook blocks in
data/backup-legacy/json/handbooks/*.json, downloads it from the legacy
origin, and uploads it byte-identical to:
  landarch-cas-img/img/cas/handbooks/<slug>/<basename>
with Cache-Control: public, max-age=31536000, immutable.
Add-only, resumable via tools/.handbook-migrate-state.json.
Requires wrangler login/token in env (see AGENTS.md 2.3). Never deletes.
"""
import json
import shutil
import subprocess
import sys

NPX = shutil.which("npx") or "npx.cmd"
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "backup-legacy" / "json" / "handbooks"
TMP = ROOT / "tools" / ".handbook-tmp"
STATE = Path(__file__).with_name(".handbook-migrate-state.json")
CACHE = "public, max-age=31536000, immutable"
PROXY = "socks5h://127.0.0.1:10808"


def collect():
    files = {}  # key -> (url, local, local_src_or_None)
    for f in sorted(SRC.glob("*.json")):
        rec = json.loads(f.read_text(encoding="utf-8"))
        slug = rec["slug"]
        for b in rec.get("blocks") or []:
            if b.get("t") != "fig":
                continue
            for rel in [b.get("src"), b.get("src1600")]:
                if not rel:
                    continue
                base = Path(rel).name
                key = f"img/cas/handbooks/{slug}/{base}"
                url = f"https://landarch.top/cases/{slug}/{rel.lstrip('/')}"
                local = TMP / slug / base
                files[key] = (url, local, b.get("_local"))
    return files


def job(item):
    key, (url, local, local_src) = item
    local.parent.mkdir(parents=True, exist_ok=True)
    if local_src and Path(local_src).exists():
        # Local deep-archive source: generate this variant (960 q86 / 1600 q90, no upscale).
        import re as _re
        from PIL import Image
        m = _re.search(r"-(\d+)\.webp$", str(local))
        target = int(m.group(1)) if m else 960
        q = 90 if target >= 1600 else 86
        im = Image.open(local_src).convert("RGB")
        w, h = im.size
        tw = min(target, w)
        im.resize((tw, max(1, round(h * tw / w))), Image.LANCZOS).save(local, "WEBP", quality=q, method=6)
    elif not (local.exists() and local.stat().st_size > 0):
        r = subprocess.run(["curl.exe", "-sS", "--retry", "2", "-x", PROXY, "-o", str(local), url],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        if r.returncode != 0 or not local.exists() or local.stat().st_size == 0:
            raise RuntimeError(f"download failed {url}: {(r.stderr or '')[-160:]}")
    size = local.stat().st_size
    base = [NPX, "wrangler", "r2", "object", "put", f"landarch-cas-img/{key}",
            f"--file={local}", "--remote", "--content-type=image/webp"]
    r = subprocess.run(base + [f"--cache-control={CACHE}"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    if r.returncode != 0:
        r2 = subprocess.run(base, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
        if r2.returncode != 0:
            raise RuntimeError(f"put failed {key}: {(r2.stderr or r2.stdout)[-200:]}")
        print(f"WARNING cache-control flag unsupported for {key}")
    return key, size


def main() -> int:
    who = subprocess.run([NPX, "wrangler", "whoami"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    if "not authenticated" in (who.stdout + who.stderr).lower():
        print("wrangler not authenticated; load .env token first (see AGENTS.md)."); return 1
    files = collect()
    state = {}
    if STATE.exists():
        state = json.loads(STATE.read_text(encoding="utf-8"))
    todo = {k: v for k, v in files.items() if k not in state}
    print(f"handbook image files={len(files)} todo={len(todo)} done={len(state)}")
    done = fail = 0
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = {ex.submit(job, item): item[0] for item in todo.items()}
        for fut in as_completed(futs):
            key = futs[fut]
            try:
                k, size = fut.result()
                state[k] = {"bytes": size}
                STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
                done += 1
            except Exception as e:  # noqa: BLE001
                fail += 1
                print(f"FAIL {key}: {e}")
    print(f"migrated={done} failed={fail} total_done={len(state)}")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
