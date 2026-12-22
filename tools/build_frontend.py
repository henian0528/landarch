#!/usr/bin/env python3
"""Step 2 (frontend): engineer landarch.html (final white UI) into
site/public/index.html without changing its layout, style or copy.

Surgical, asserted replacements only:
- Tailwind Play CDN -> compiled /assets/app-YYYYMMDD.css (build:css; versioned filename because /assets/* is cached immutable)
- hardcoded PROJECTS/ESSAIS -> fetched JSON (light index + lazy detail)
- image onerror chain -> 480 -> 400 -> 960 -> 1600 -> inline SVG placeholder
- category bar / counters / essay sidebar driven by data
No visible badges, labels or developer text are added to the page.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "landarch.html"
if not SRC.exists():
    SRC = ROOT / "landarch-atlas.html"
DST = ROOT / "site" / "public" / "index.html"


def sub(html: str, pattern: str, repl: str, name: str, flags=0) -> str:
    new, n = re.subn(pattern, repl, html, count=1, flags=flags)
    if n != 1:
        print(f"FATAL: replacement not found exactly once: {name} (n={n})")
        sys.exit(1)
    print(f"ok: {name}")
    return new


def main() -> int:
    html = SRC.read_text(encoding="utf-8")
    orig_len = len(html)

    # 1. Tailwind CDN -> compiled stylesheet; drop the runtime config script.
    html = sub(html, r'<script src="https://cdn\.tailwindcss\.com"></script>',
               '<link rel="stylesheet" href="/assets/app-20261221.css" />', "tailwind-cdn")
    html = sub(html, r"<script>\s*tailwind\.config = \{.*?\};\s*</script>", "", "tailwind-config", re.S)

    # 2. Categories default to the legacy taxonomy (meta.json overrides at runtime).
    html = sub(html, r"const PRIMARY_CATEGORIES = \[.*?\];",
               "let PRIMARY_CATEGORIES = ['全部', '公园', '驿站', '庭园', '街道'];", "primary-categories")
    html = sub(html, r"const EXTRA_CATEGORIES = \[.*?\];",
               "let EXTRA_CATEGORIES = ['其他'];", "extra-categories")

    # 3. Hardcoded datasets -> runtime-loaded arrays.
    html = sub(html, r"const PROJECTS = \[.*?\n    \];", "let PROJECTS = [];", "projects-data", re.S)
    html = sub(html, r"const ESSAIS = \[.*?\n    \];", "let ESSAIS = [];", "essais-data", re.S)

    # 4. Counter: data-driven total.
    html = sub(html, r'<strong id="visible-count" class="text-ink font-medium">12</strong> / 656',
               '<strong id="visible-count" class="text-ink font-medium">0</strong> / <span id="total-count">656</span>',
               "total-count")

    # 5. Data loaders, inserted before INIT.
    loaders = '''    const __caseCache = new Map();
    async function loadData() {
      try {
        const [meta, ess] = await Promise.all([
          fetch('data/meta.json').then(r => r.json()),
          fetch('data/essais.json').then(r => r.json())
        ]);
        // Sharded atlas: load page-####.json shards (pageSize from meta)
        // instead of one giant index; fall back to cases-index.json.
        let items = [];
        try {
          const totalPages = meta.totalPages || 1;
          const pages = await Promise.all(
            Array.from({ length: totalPages }, (_, i) => i + 1).map(p =>
              fetch(`data/cases/page-${String(p).padStart(4, '0')}.json`)
                .then(r => r.ok ? r.json() : null).catch(() => null))
          );
          if (pages.every(Boolean)) items = pages.flatMap(pg => pg.items || []);
        } catch (e) { items = []; }
        if (!items.length) {
          const idx = await fetch('data/cases-index.json').then(r => r.json());
          items = idx.items || [];
        }
        items.forEach(p => { if (p.year === 0 || p.year === '0') p.year = ''; });
        PROJECTS = items;
        ESSAIS = ess.items || [];
        if (meta.primaryCategories) PRIMARY_CATEGORIES = meta.primaryCategories;
        if (meta.extraCategories) EXTRA_CATEGORIES = meta.extraCategories;
        const tc = document.getElementById('total-count');
        if (tc) tc.textContent = meta.totalCases;
        const hc = document.getElementById('hero-cases-count');
        if (hc) hc.textContent = `${meta.totalCases} CASES`;
      } catch (e) { console.warn('data load failed', e); }
    }
    async function fetchCaseDetail(slug) {
      if (!slug) return null;
      if (__caseCache.has(slug)) return __caseCache.get(slug);
      try {
        const r = await fetch(`data/cases/${slug}.json`);
        if (!r.ok) return null;
        const d = await r.json();
        if (d.year === 0 || d.year === '0') d.year = '';
        __caseCache.set(slug, d);
        return d;
      } catch (e) { return null; }
    }

    // ==================== INIT ====================
'''
    html = sub(html, r"    // ==================== INIT ====================",
               loaders, "data-loaders")

    # 6. Init becomes async and loads data first.
    html = sub(html, r"document\.addEventListener\('DOMContentLoaded', \(\) => \{",
               "document.addEventListener('DOMContentLoaded', async () => {\n      await loadData();", "init-async")

    # 7. Image fallback chain: 480 -> 400 -> 960 -> 1600 -> inline SVG placeholder.
    old_fn = r"""    function handleImgError\(imgEl, title\) \{
      imgEl\.onerror = null;
      imgEl\.src = `https://placehold\.co/800x600/F6F6F6/888888\?text=\$\{encodeURIComponent\(title\)\}`;
    \}"""
    new_fn = '''    function handleImgError(imgEl, title) {
      const cur = imgEl.src || '';
      const tried = imgEl.dataset.tried || '';
      let cand = [];
      if (cur.includes('-2000.webp')) cand = ['-1400.webp', '-960.webp', '-400.webp'];
      else if (cur.includes('-1400.webp')) cand = ['-960.webp', '-400.webp'];
      else if (cur.includes('-1600.webp')) cand = ['-960.webp', '-400.webp'];
      else if (cur.includes('-480.webp')) cand = ['-960.webp', '-400.webp'];
      else if (cur.includes('-960.webp')) cand = ['-400.webp'];
      else if (cur.includes('-400.webp')) cand = ['-960.webp'];
      const next = cand.find(s => !tried.includes(s));
      imgEl.onerror = null;
      if (next) {
        imgEl.dataset.tried = tried + next + ',';
        imgEl.onerror = () => handleImgError(imgEl, title);
        imgEl.src = cur.replace(/-(480|400|960|1400|1600|2000)\\.webp$/, next);
        return;
      }
      const label = (title || '').replace(/[<>&"]/g, '');
      const svg = `<svg xmlns='http://www.w3.org/2000/svg' width='800' height='600'><rect width='800' height='600' fill='#F6F6F6'/><text x='50%' y='52%' font-family='sans-serif' font-size='22' fill='#888888' text-anchor='middle'>${label}</text></svg>`;
      imgEl.src = 'data:image/svg+xml;utf8,' + encodeURIComponent(svg);
    }'''
    html = sub(html, old_fn, new_fn, "img-fallback-chain")

    # 8. Detail images: 1600 preferred, fall back to the existing 960.
    old_detail_img = """      img.style.opacity = '0.25';
      img.src = p.images[idx];
      img.onload = () => { img.style.opacity = '1'; };"""
    new_detail_img = """      img.style.opacity = '0.25';
      img.onerror = () => { const u = (p.images[idx] || '').replace('-2000.webp', '-1400.webp'); if (u && img.src !== u) { img.onerror = () => handleImgError(img, p.title); img.src = u; } };
      img.src = p.images[idx];
      img.onload = () => { img.style.opacity = '1'; };"""
    if old_detail_img not in html:
        print("FATAL: detail-img block not found"); return 1
    html = html.replace(old_detail_img, new_detail_img, 1)
    print("ok: detail-img-fallback")

    # 9. openDetail: merge lazy detail record (note/tags/1600 images) over the light record.
    old_open = """    function openDetail(id, updateHash = true) {
      const p = PROJECTS.find(x => x.id === id);
      if (!p) return;"""
    new_open = """    async function openDetail(id, updateHash = true) {
      let p = PROJECTS.find(x => x.id === id);
      if (!p) return;
      const __detail = await fetchCaseDetail(p.slug);
      if (__detail) p = { ...p, ...__detail };"""
    if old_open not in html:
        print("FATAL: openDetail head not found"); return 1
    html = html.replace(old_open, new_open, 1)
    print("ok: openDetail-lazy")

    # 10. Hover preload for detail (grid cards): invisible, speed only.
    old_card = '<article onclick="openDetail(\'${p.id}\')"'
    if old_card in html:
        html = html.replace(old_card, '<article onmouseenter="fetchCaseDetail(p.slug)" onclick="openDetail(\'${p.id}\')"', 1)
        print("ok: hover-preload")
    else:
        print("WARN: grid card hook not found, skipping hover preload")

    # 11. Essay sidebar driven by data (topics/years/related).
    html = sub(html, r"const topics = \['全部手账'.*?\];",
               "const topics = ['全部手账', ...new Set(ESSAIS.map(e => e.topic).filter(Boolean))];", "essay-topics")
    html = sub(html, r"const years = \['全部', '2026', '2025'\];",
               "const years = ['全部', ...[...new Set(ESSAIS.map(e => e.year).filter(Boolean))].sort().reverse()];", "essay-years")
    old_ref = """      const refIds = ['001', '004', '005', '008'];
      document.getElementById('essay-related-cases').innerHTML = refIds.map(id => {
        const p = PROJECTS.find(x => x.id === id);"""
    new_ref = """      const refSlugs = [...new Set(ESSAIS.flatMap(e => e.related || []))];
      document.getElementById('essay-related-cases').innerHTML = refSlugs.map(slug => {
        const p = PROJECTS.find(x => x.slug === slug);
        if (!p) return '';"""
    if old_ref not in html:
        print("FATAL: essay-related block not found"); return 1
    html = html.replace(old_ref, new_ref, 1)
    print("ok: essay-related")

    # 12. Bugfix: detail merge must be shared with setDetailImage/openLightbox,
    # which re-read the project by id. Without this they saw the light record
    # (single 480 image) and every detail image broke.
    old_merge = "      if (__detail) p = { ...p, ...__detail };"
    if old_merge not in html:
        print("FATAL: detail merge line not found"); return 1
    html = html.replace(old_merge, old_merge + "\n      state.detailProject = p;", 1)
    print("ok: detailProject-store")

    old_sdi = "      const p = PROJECTS.find(x => x.id === state.activeProjectId);\n      if (!p || !p.images[idx]) return;"
    if old_sdi not in html:
        print("FATAL: setDetailImage source line not found"); return 1
    html = html.replace(old_sdi, "      const p = state.detailProject || PROJECTS.find(x => x.id === state.activeProjectId);\n      if (!p || !p.images[idx]) return;", 1)
    print("ok: setDetailImage-source")

    old_thumb = '<img src="${url}" alt="" class="w-full h-full object-cover" />'
    if old_thumb not in html:
        print("FATAL: detail thumb template not found"); return 1
    html = html.replace(old_thumb, '<img src="${(p.images960 && p.images960[idx]) || url}" onerror="handleImgError(this)" alt="" class="w-full h-full object-cover" />', 1)
    print("ok: detail-thumbs-960")

    old_lb = """      const p = PROJECTS.find(x => x.id === state.activeProjectId);
      if (!p) return;
      document.getElementById('lightbox-img').src = p.images[state.activeImageIndex];"""
    new_lb = """      const p = state.detailProject || PROJECTS.find(x => x.id === state.activeProjectId);
      if (!p || !p.images[state.activeImageIndex]) return;
      const lbImg = document.getElementById('lightbox-img');
      lbImg.onerror = () => { const u = (p.images[state.activeImageIndex] || '').replace('-2000.webp', '-1400.webp'); if (u && lbImg.src !== u) { lbImg.onerror = () => handleImgError(lbImg, p.title); lbImg.src = u; } };
      lbImg.src = p.images[state.activeImageIndex];"""
    if old_lb not in html:
        print("FATAL: openLightbox block not found"); return 1
    html = html.replace(old_lb, new_lb, 1)
    print("ok: lightbox-source")

    old_hover = """        img.style.opacity = '0.4';
        img.src = p.images[0];"""
    if old_hover in html:
        html = html.replace(old_hover, """        img.style.opacity = '0.4';
        img.onerror = () => handleImgError(img, p.title);
        img.src = p.images[0];""", 1)
        print("ok: hover-preview-onerror")
    else:
        print("WARN: hover preview block not found, skipping")

    # 13. Essay reading layer: render ordered blocks (figs inline + captions),
    # fig click reuses the global lightbox. Fallback to flat body if no blocks.
    old_essay_body = "      document.getElementById('essay-modal-body').innerHTML = item.body.map(p => `<p>${p}</p>`).join('');"
    new_essay_body = """      const _bodyEl = document.getElementById('essay-modal-body');
      if (item.blocks && item.blocks.length) {
        _bodyEl.innerHTML = item.blocks.map(b => {
          if (b.t === 'h') return `<h3 class="font-serif font-medium text-[16px] text-ink pt-2">${b.text}</h3>`;
          if (b.t === 'fig') return `<figure class="my-2"><img src="${b.src}" data-full="${b.src1600 || b.src}" onerror="handleImgError(this)" onclick="openEssayLightbox(this)" alt="${(b.alt || '').replace(/"/g, '')}" loading="lazy" class="w-full h-auto rounded-sm border border-hairline cursor-zoom-in" /><figcaption class="text-xs text-muted mt-1.5 leading-relaxed">${b.caption || b.alt || ''}</figcaption></figure>`;
          return `<p>${b.text}</p>`;
        }).join('');
      } else {
        _bodyEl.innerHTML = item.body.map(p => `<p>${p}</p>`).join('');
      }"""
    if old_essay_body not in html:
        print("FATAL: essay body render line not found"); return 1
    html = html.replace(old_essay_body, new_essay_body, 1)
    print("ok: essay-blocks-render")

    old_open_essay = "    function openEssay(id) {"
    new_open_essay = """    function openEssayLightbox(imgEl) {
      const lbImg = document.getElementById('lightbox-img');
      const full = imgEl.dataset.full || imgEl.src;
      lbImg.onerror = () => { const u = full.replace('-1600.webp', '-960.webp'); if (u !== full) { lbImg.onerror = () => handleImgError(lbImg); lbImg.src = u; } };
      lbImg.src = full;
      state.lightboxMode = 'essay';
      const lb = document.getElementById('lightbox-overlay');
      lb.classList.remove('hidden'); lb.classList.add('flex');
      updateLightboxChrome();
    }
    function openEssay(id) {"""
    if html.count(old_open_essay) != 1:
        print(f"FATAL: openEssay anchor count={html.count(old_open_essay)}"); return 1
    html = html.replace(old_open_essay, new_open_essay, 1)
    print("ok: essay-lightbox-helper")

    DST.parent.mkdir(parents=True, exist_ok=True)
    DST.write_text(html, encoding="utf-8")
    print(f"wrote {DST} bytes={len(html.encode('utf-8'))} (src chars={orig_len})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
