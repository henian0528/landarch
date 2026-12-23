#!/usr/bin/env python3
"""Step 2 (data): convert data/backup-legacy/json into the new site data shards.

Outputs (site/public/data/):
  meta.json                  totals + category lists
  cases-index.json           light index for grid/search/sort (first paint)
  cases/page-0001.json ...   24 records per page (same light records)
  cases/<slug>.json          single-case detail (note/tags/full image urls)
  essais.json                handbook records for the Essais view
Image URLs point at https://img.landarch.top/<legacy key path>; the
480/1600 WebP variants are preferred with 400/960 fallbacks handled in
the frontend onerror chain, so not-yet-backfilled images never break.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "backup-legacy" / "json"
OUT = ROOT / "site" / "public" / "data"
IMG = "https://img.landarch.top"
PAGE = 80
PRIMARY = ["全部", "公园", "驿站", "庭园", "街道"]
EXTRA = ["滨水", "广场", "生态", "住区", "公共与校园", "装置与艺术", "其他"]


def img_url(key: str) -> str:
    return f"{IMG}/{key.lstrip('/')}"


def variant(key: str, suffix: str) -> str:
    """img/cas/<slug>/01-960.webp -> img/cas/<slug>/01-480.webp"""
    return re.sub(r"-\d+\.webp$", f"-{suffix}.webp", key)


def thumb_key(key: str) -> str:
    # Thumbs use the 1400 tier when a 2000 HD variant is the stored best.
    return variant(key, 1400) if key.endswith("-2000.webp") else key


def parse_location(meta_line: str, designer: str) -> str:
    s = meta_line or ""
    if designer and s.lower().startswith(designer.lower()):
        s = s[len(designer):].strip()
    parts = []
    for seg in s.split("·"):
        seg = seg.strip()
        if re.fullmatch(r"(19|20)\d{2}", seg):
            break
        if seg:
            parts.append(seg)
    loc = " · ".join(parts).strip()
    return loc or (meta_line or "")[:40]


# Manual review overrides (optional): if the feedback file exists, excluded
# slugs are dropped from the rebuilt indexes (R2 objects are never deleted)
# and reclassified slugs get their manual type. Missing file = no-op.
MANUAL_REVIEW_PATH = Path(r"E:\超级案例库\_系统与台账\LOCAL_LEDGER\manual_review_feedback.json")


def _norm_reclass(v):
    if isinstance(v, str):
        return v
    if isinstance(v, dict):
        return v.get("category") or v.get("type") or v.get("label") or ""
    return ""


def load_manual_review(path=None):
    out = {"exclude_drawings": set(), "exclude_cases": set(),
           "reclassify_drawings": {}, "reclassify_cases": {}}
    p = Path(path) if path else MANUAL_REVIEW_PATH
    if not p.is_file():
        return out
    try:
        data = json.loads(p.read_text(encoding="utf-8-sig"))
    except Exception:
        return out
    if not isinstance(data, dict):
        return out
    ex = data.get("exclude") if isinstance(data.get("exclude"), dict) else {}
    rc = data.get("reclassify") if isinstance(data.get("reclassify"), dict) else {}

    def as_list(*vals):
        for v in vals:
            if isinstance(v, list):
                return v
        return []

    for x in as_list(data.get("exclude_drawings"), ex.get("drawings")):
        out["exclude_drawings"].add(str(x))
    for x in as_list(data.get("exclude_cases"), ex.get("cases")):
        out["exclude_cases"].add(str(x))
    for src in (data.get("reclassify_drawings"), rc.get("drawings")):
        if isinstance(src, dict):
            for k, v in src.items():
                nv = _norm_reclass(v)
                if nv:
                    out["reclassify_drawings"][str(k)] = nv
    for src in (data.get("reclassify_cases"), rc.get("cases")):
        if isinstance(src, dict):
            for k, v in src.items():
                nv = _norm_reclass(v)
                if nv:
                    out["reclassify_cases"][str(k)] = nv
    # Window-1 review desk detail records: list at top level or under
    # records/items/details/drawings/feedback. Each record carries
    # drawing_id (02 relative path), sha256, human_action, human_new_category.
    recs = data if isinstance(data, list) else None
    if recs is None:
        for key in ("records", "items", "details", "drawings", "feedback"):
            if isinstance(data.get(key), list):
                recs = data[key]
                break
    for r in recs or []:
        if not isinstance(r, dict):
            continue
        action = str(r.get("human_action") or r.get("action") or "")
        newcat = _norm_reclass(r.get("human_new_category") or r.get("new_category") or "")
        keys = []
        for f in ("drawing_id", "sha256", "file_path"):
            if r.get(f):
                keys.append(str(r[f]))
        if r.get("sha256"):
            keys.append(str(r["sha256"])[:12])
        if action in ("reject_irrelevant", "reject_quality") or newcat == "实景照非图纸":
            out["exclude_drawings"].update(keys)
        elif action == "reclassify" and newcat:
            for k in keys:
                out["reclassify_drawings"][k] = newcat
    return out


ATLAS_OVERRIDES_PATH = Path(r"E:\超级案例库\_系统与台账\LOCAL_LEDGER\atlas_category_overrides.json")


def load_atlas_overrides(path=None):
    """slug -> new_type, from the AI reclassification ledger (optional).

    Accepts {"overrides": [{slug, new_type, ...}, ...]} or a plain
    {slug: new_type} dict. Missing/invalid file = no-op. Priority:
    manual_review_feedback.json (human) > atlas overrides (AI) > raw type.
    """
    out = {}
    p = Path(path) if path else ATLAS_OVERRIDES_PATH
    if not p.is_file():
        return out
    try:
        data = json.loads(p.read_text(encoding="utf-8-sig"))
    except Exception:
        return out
    if isinstance(data, dict) and isinstance(data.get("overrides"), list):
        for r in data["overrides"]:
            if isinstance(r, dict) and r.get("slug") and r.get("new_type"):
                out[str(r["slug"])] = str(r["new_type"])
    elif isinstance(data, dict):
        for k, v in data.items():
            if isinstance(v, str) and v:
                out[str(k)] = v
            elif isinstance(v, dict) and v.get("new_type"):
                out[str(k)] = str(v["new_type"])
    elif isinstance(data, list):
        for r in data:
            if isinstance(r, dict) and r.get("slug") and r.get("new_type"):
                out[str(r["slug"])] = str(r["new_type"])
    return out


def main() -> int:
    tiles = json.loads((SRC / "cases-index-raw.json").read_text(encoding="utf-8"))
    index_html = (ROOT / "data" / "backup-legacy" / "raw" / "cases-cas-index.html").read_text(encoding="utf-8", errors="replace")
    title_attr = {}
    for m in re.finditer(r'<a class="tile" href="([^"]+)/"[^>]*title="([^"]*)"', index_html):
        title_attr[m.group(1)] = m.group(2)

    cases_dir = SRC / "cases"
    light, details = [], []
    merged = []
    for tile in tiles:
        rec = json.loads((cases_dir / f"{tile['slug']}.json").read_text(encoding="utf-8"))
        merged.append((tile, rec))
    new_dir = ROOT / "data" / "new-cases"
    if new_dir.exists():
        new_recs = []
        for f in sorted(new_dir.glob("*.json")):
            rec = json.loads(f.read_text(encoding="utf-8"))
            if rec.get("slug"):
                new_recs.append(rec)
        # tiered records carry rank (S desc -> A desc); unranked legacy appended after
        new_recs.sort(key=lambda r: (0, r["rank"], r["slug"]) if isinstance(r.get("rank"), int) else (1, 0, r["slug"]))
        known = {t["slug"] for t, _ in merged}
        for rec in new_recs:
            if rec["slug"] not in known:
                merged.append(({"slug": rec["slug"], "type": rec.get("type"), "year": rec.get("year")}, rec))
    _atlas_ov = load_atlas_overrides()
    if _atlas_ov:
        _n = 0
        _kept = []
        for tile, rec in merged:
            if tile["slug"] in _atlas_ov:
                rec = {**rec, "type": _atlas_ov[tile["slug"]]}
                _n += 1
            _kept.append((tile, rec))
        merged = _kept
        print(f"atlas category overrides applied: {_n}")
    _mr = load_manual_review()
    if _mr["exclude_cases"] or _mr["reclassify_cases"]:
        kept = []
        for tile, rec in merged:
            if tile["slug"] in _mr["exclude_cases"]:
                continue
            if tile["slug"] in _mr["reclassify_cases"]:
                rec = {**rec, "type": _mr["reclassify_cases"][tile["slug"]]}
            kept.append((tile, rec))
        print(f"manual review (cases): excluded={len(merged) - len(kept)} reclassified={len(_mr['reclassify_cases'])}")
        merged = kept
    for i, (tile, rec) in enumerate(merged, 1):
        slug = tile["slug"]
        attr_title = title_attr.get(slug, rec["title"])
        en_title = ""
        if " / " in attr_title:
            cand = attr_title.split(" / ", 1)[-1].strip()
            if re.search(r"[A-Za-z]", cand):
                en_title = cand
        imgs960 = rec.get("images960") or []
        # New dual-tier records (publish_webp_r2.py): 540px thumbs + 1400px
        # reading images. Legacy records keep the single-tier behaviour.
        thumb_keys = rec.get("imagesThumb") or []
        full_keys = rec.get("imagesFull") or []
        if thumb_keys:
            first_thumb = img_url(thumb_keys[0])
            detail_imgs = [img_url(k) for k in (full_keys or imgs960)]
            detail_thumbs = [img_url(k) for k in thumb_keys]
        else:
            first_thumb = img_url(thumb_key(imgs960[0])) if imgs960 else ""
            detail_imgs = [img_url(k) for k in imgs960]
            detail_thumbs = [img_url(thumb_key(k)) for k in imgs960]
        item = {
            "id": f"{i:03d}", "code": f"N° {i:03d}", "slug": slug,
            "title": rec["title"], "enTitle": en_title,
            "designer": rec.get("designer") or "",
            "location": parse_location(rec.get("metaLine") or tile.get("metaLine") or "", rec.get("designer") or ""),
            "year": rec.get("year") or tile.get("year") or 0,
            "category": rec.get("type") or tile.get("type") or "其他",
            "area": rec.get("area") or "",
            "tags": [t for t in [rec.get("type"), rec.get("region")] if t],
            "images": [first_thumb] if first_thumb else [],
        }
        if rec.get("tier"):
            item["tier"] = rec["tier"]
        light.append(item)
        # Detail-preferred keys as stored: legacy recs carry -960 (their max),
        # publish_case recs carry -2000. Use as-is so no 404-first requests.
        details.append({
            **item,
            "note": rec.get("description") or "",
            "metaLine": rec.get("metaLine") or "",
            "images": detail_imgs,
            "images960": detail_thumbs,
            "legacyThumb400": img_url(rec["thumb400"]) if rec.get("thumb400") else "",
            "legacyUrl": rec.get("legacyUrl") or "",
        })

    essais = []
    cas_slugs = {c["slug"] for c in light}
    for f in sorted((SRC / "handbooks").glob("*.json")):
        hb = json.loads(f.read_text(encoding="utf-8"))
        title = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", hb.get("title") or hb["slug"])
        body = []
        for sec in hb.get("sections") or []:
            if sec.get("heading"):
                body.append(sec["heading"])
            body.extend(sec.get("paras") or [])
        thumb = ""
        for im in hb.get("images") or []:
            src = im.get("src960") or ""
            if src and not src.startswith("http"):
                thumb = f"https://landarch.top/cases/{hb['slug']}/{src.lstrip('/')}" if not src.startswith("cases/") else f"https://landarch.top/{src.lstrip('/')}"
            if thumb:
                break
        blocks_out = []
        for b in hb.get("blocks") or []:
            if b.get("t") == "fig":
                def mig(rel, slug=hb["slug"]):
                    base = Path(rel).name if rel else ""
                    return f"{IMG}/img/cas/handbooks/{slug}/{base}" if base else ""

                blocks_out.append({**b, "src": mig(b.get("src")), "src1600": mig(b.get("src1600"))})
            else:
                blocks_out.append(b)
        first_fig = next((b for b in blocks_out if b.get("t") == "fig"), None)
        if first_fig:
            thumb = first_fig["src"]
        essais.append({
            "id": f"N{int(hb['num']):02d}" if hb.get("num") else hb["slug"].upper(),
            "slug": hb["slug"], "date": "", "year": "", "topic": "案例手账",
            "title": title, "summary": (hb.get("dek") or hb.get("brief") or "")[:160],
            "thumb": thumb, "body": body, "blocks": blocks_out,
            "related": [hb["slug"]] if hb["slug"] in cas_slugs else [],
        })
    essais.sort(key=lambda e: e["id"])

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "cases").mkdir(parents=True, exist_ok=True)
    total = len(light)
    meta = {"totalCases": total, "totalHandbooks": len(essais),
            "primaryCategories": PRIMARY, "extraCategories": EXTRA,
            "pageSize": PAGE, "totalPages": (total + PAGE - 1) // PAGE,
            "imgHost": IMG, "source": "data/backup-legacy (legacy production scrape 2026-12-20)"}
    (OUT / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "cases-index.json").write_text(json.dumps(
        {"total": total, "primaryCategories": PRIMARY, "extraCategories": EXTRA, "items": light},
        ensure_ascii=False), encoding="utf-8")
    for stale in (OUT / "cases").glob("page-*.json"):
        if re.fullmatch(r"page-\d{4}\.json", stale.name):
            stale.unlink()
    for p in range(meta["totalPages"]):
        chunk = light[p * PAGE:(p + 1) * PAGE]
        (OUT / "cases" / f"page-{p + 1:04d}.json").write_text(json.dumps(
            {"page": p + 1, "totalPages": meta["totalPages"], "total": total, "items": chunk},
            ensure_ascii=False), encoding="utf-8")
    for d in details:
        (OUT / "cases" / f"{d['slug']}.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    (OUT / "essais.json").write_text(json.dumps({"total": len(essais), "items": essais}, ensure_ascii=False), encoding="utf-8")
    print(f"cases={total} pages={meta['totalPages']} handbooks={len(essais)}")
    print(f"cases-index bytes={(OUT / 'cases-index.json').stat().st_size}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
