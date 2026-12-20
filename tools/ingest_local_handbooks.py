#!/usr/bin/env python3
"""Ingest the 4 local deep-archive handbooks (N08-N11) into legacy schema.

Source: D:\\景观思想库\\案例资料\\<folder>\\正文\\*.md + 图片\\*.jpg
Output: data/backup-legacy/json/handbooks/<slug>.json (same schema as
tools/extract_legacy.py, plus _local folder refs for the migrator).
Public-page rules applied: 资料来源/图像与公开 sections dropped,
caption credit/license fragments stripped, citation markers removed.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIB = Path("D:\\景观思想库\\案例资料")
OUT = ROOT / "data" / "backup-legacy" / "json" / "handbooks"

CONFIG = [
    # slug, local folder, num, short title, enTitle
    ("vaux-le-vicomte", "沃勒维孔特", 8, "沃勒维孔特", "Vaux-le-Vicomte"),
    ("qijiang-qunli", "岐江与群力", 9, "岐江与群力", "Qijiang & Qunli Parks"),
    ("high-line", "高线", 10, "高线公园", "The High Line"),
    ("parc-citroen-clement", "动态花园_克莱芒", 11, "雪铁龙公园·动态花园", "Parc André-Citroën"),
]
BAD = ("拍摄", "公版", "许可", "CC BY", "CC0", "Wikimedia", "来源", "作者", "打码")


def clean_caption(alt: str) -> str:
    sents = [s.strip() for s in re.split(r"(?<=。)", alt or "") if s.strip()]
    keep = [s for s in sents if not any(b in s for b in BAD)]
    txt = "".join(keep[:2]) if keep else (sents[0] if sents else "")
    txt = re.sub(r"©.*$", "", txt).strip()
    return txt[:220]


def clean_para(t: str) -> str:
    t = re.sub(r"\[\d+\]", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def parse_md(md_path: Path):
    lines = md_path.read_text(encoding="utf-8").splitlines()
    title, dek = "", ""
    blocks = []
    stopped = False
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if line.startswith("## "):
            head = line[3:].strip()
            if "资料来源" in head or "图像与公开" in head or "图片许可" in head:
                stopped = True
                break
            head = re.sub(r"^[^｜|]*[｜|]\s*", "", head)
            blocks.append({"t": "h", "text": head})
            continue
        if stopped:
            break
        if line.startswith("# "):
            title = line[2:].strip()
            continue
        if not dek and not blocks and "资料核验" not in line:
            dek = line
            continue
        if "资料核验" in line[:12]:
            continue
        m = re.match(r"!\[([^\]]*)\]\(([^)]+)\)", line)
        if m:
            alt, rel = m.group(1), m.group(2)
            local = (md_path.parent / rel).resolve()
            stem = Path(rel).stem
            cap = clean_caption(alt)
            blocks.append({"t": "fig", "src": f"img/{stem}-960.webp",
                           "src1600": f"img/{stem}-1600.webp",
                           "alt": cap, "caption": cap, "_local": str(local)})
            continue
        if line.startswith("http://") or line.startswith("https://"):
            continue
        txt = clean_para(line)
        if txt:
            blocks.append({"t": "p", "text": txt})
    return title, dek, blocks


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    for slug, folder, num, short_title, en_title in CONFIG:
        fdir = LIB / folder
        mds = sorted((fdir / "正文").glob("*.md"))
        if not mds:
            print(f"MISSING {folder}/正文/*.md"); return 1
        title, dek, blocks = parse_md(mds[0])
        figs = [b for b in blocks if b["t"] == "fig"]
        missing = [b["_local"] for b in figs if not Path(b["_local"]).exists()]
        if missing:
            print(f"MISSING IMAGES {slug}: {missing}"); return 1
        sections = []
        cur = None
        for b in blocks:
            if b["t"] == "h":
                cur = {"id": "", "heading": b["text"], "paras": []}
                sections.append(cur)
            elif b["t"] == "p" and cur is not None:
                cur["paras"].append(b["text"])
        rec = {
            "slug": slug, "num": num, "title": short_title, "enTitle": en_title,
            "dek": dek or title, "brief": dek, "sections": sections,
            "images": [{"src960": b["src"], "alt": b["alt"]} for b in figs],
            "blocks": blocks, "legacyUrl": f"/cases/{slug}/",
            "_localFolder": str(fdir), "_mdTitle": title,
        }
        (OUT / f"{slug}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{slug} N{num:02d} blocks={len(blocks)} figs={len(figs)} title={title[:30]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
