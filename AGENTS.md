# AGENTS.md — landarch.top 项目总说明书（2026-12-20 重写版）

> 接手 `landarch.top` 前先读本文件和 `LANDARCH_HANDOFF.md`（历史审计，部分结论已被本文取代，以本文为准）。
> 对话用中文，时间标 America/Los_Angeles。先给结论和可点链接，再补细节。
> **正式发布红线：先部署预览站 `landarch-preview`，经站长明确验收后才可部署正式域 `landarch.top`。**
> **数据红线：绝不清空/删除 R2 桶 `landarch-cas-img` 的任何现有对象；所有图片操作只增不删。**
> **凭据红线：密钥只写本机 `.env`（已 gitignore），只用占位符 `<CF_API_TOKEN>` 等，严禁用密钥写代码、文档、截图或回复。**

## 0. 本次架构变更（取代旧版「盒子」方案）

- 原机器人盒子虚拟机（`/workspace/case-gasworks`）随会员到期停用，**自 2026-12-20 起以本机 Windows 为唯一开发与发布源头**：`D:\园境-landarch\`（下称「仓库根」）。
- 代码同步备份到 GitHub 私有仓库（账号 `henian0528`，仓库名 `landarch`，以 `git remote -v` 实测为准）；默认分支 `main`。
- 旧「贴纸架布局冻结」条款随旧 UI 一并退役（仅保留第 6 节历史锚点记录）。新 UI 标准见第 3 节，不得自行改版式/配色，不得在界面加任何技术角标、画幅标签或开发者说明文字。

## 1. 项目定位与 content 规模（2026-12-20 实测）

- 网站：个人独立站「园境 · Cao Zhengwen」，域名 **landarch.top**。结构：图册（Atlas，案例网格/目录）＋ 手账（Essais）＋ 图谱与简历（Graph & CV）三栏单页应用，详情走 `#/cas/<id>` 哈希路由。
- **图册真实数据已全量打捞并核验：656 条，与交接档案口径一致**，分布：公园 155、庭园 147、街道 60、驿站 93、其他 201；国内 292、国外 364。原始抓取于 `data/backup-legacy/`（见第 4 节，只读底稿）。
- **手账真实生产数据 7 篇**（N01 煤气厂公园 … N07 波特兰开放空间序列），正文已抽为结构化 JSON。预览站另有 4 篇（N08–N11）未进本次数据（正式生产只有 7 篇）。
- 扩容目标（已确认）：从 656 条支撑到数万案例。数据层为静态分片 JSON（见第 2 节），首屏只拉轻量索引，详情按需拉单条，单页不再全量渲染。
- 历史原型 `landarch-draft/`、`landarch-v2/`、`landarch-v3/` 与三个 `.tar.gz` 为旧稿，仅供对照，**不是部署源**。

## 2. 技术架构与 Cloudflare 清单

### 2.1 工程（仓库根 `site/`）

- Cloudflare **Workers + Static Assets**，无 Worker 脚本逻辑、无框架（原生 HTML/CSS/JS）。
- 定稿 UI 源文件：仓库根 `landarch.html`（纯白 #FFFFFF、Inter/Noto Serif SC/Noto Sans SC/JetBrains Mono、轻量微动效、三栏）。工程化产物经 `tools/build_frontend.py` 生成 `site/public/index.html`（仅数据层替换，版式/文案/动效不动）；`tools/build_site_data.py` 从底稿生成下列数据文件：
  - `site/public/data/meta.json`：总量、分类、分页参数；
  - `site/public/data/cases-index.json`：656 条轻量索引（id/code/slug/title/enTitle/designer/location/year/category/tags/首图960），当前约 270 KB；
  - `site/public/data/cases/page-0001.json … page-0028.json`：每页 24 条轻量记录（同上分片）；
  - `site/public/data/cases/<slug>.json`：单条详情（note/tags/metaLine/详情图直指源内最高档：旧案例 960、新发案例 2000；`images960` 为 960 档供缩略图）；
  - `site/public/data/essais.json`：7 篇手账（id/date/topic/title/summary/thumb/body/related）。
- 样式：`tools/build_frontend.py` 已把 Tailwind Play CDN 换成编译产物 `site/public/assets/app.css`（`npm run build:css`，约 20 KB，含定稿配色 tokens）。字体仍为 Google Fonts 外链（见第 7 节留项：正式部署前做自托管子集评估，国内访问优先）。
- 构建命令（在 `site/`）：`npm install` → `npm run build`（= build:data + build:frontend + build:css）。本地预览：`npm run dev`（wrangler dev）或任意静态服务器指向 `site/public/`。
- `site/wrangler.toml`：`name = "landarch"`，顶层为 production 配置；`[env.preview]` 的 Worker 名 `landarch-preview`（workers_dev）；两环境同用 `[assets] directory="./public"`。**已彻底移除 IMAGES 在线切图绑定**（避免免费版每月 5,000 次变图上限报错），图片改走 R2 自定义域名直出（见 2.2）。`account_id` 写在 wrangler.toml（非密钥）。
- `site/public/_headers`：`/data/*` → `Cache-Control: public, max-age=300`；`/assets/*` → `max-age=31536000, immutable`；全局 `X-Content-Type-Options: nosniff`。

### 2.2 Cloudflare 资源

| 资源 | 对象 | 说明 |
|---|---|---|
| Workers（正式） | `landarch` | 正式站。2026-12-23 已部署新版（version `ea9c865d-48e7-49b2-8db4-93dea9600bb1`，custom domain `landarch.top`，1861 assets；图册 1636 条按 11 类分布（其他 89）、设计图 7758 张、R2 占用 5,892,285,674 字节（约 5.89 GB，未触 9.2 GB 熔断线），经预览站 `49e8f0fd` 验收后上线）；回退锚点保留 `8a896f90-333a-4627-bb0f-acf1de5d2ceb`（2026-12-22 十一分类版）、`2db571e1-0349-4671-b5fd-b9a6b5e4bad1`（2026-12-22 扩容版）与 `83f3cbeb-f755-4b20-b487-58f8db91f06e`（2026-12-20 版），均在 Deployments 历史中。回退：`npx wrangler rollback --env production --config site\wrangler.toml` 或控制台 Deployments 切回上一版本（旧正式锚点见第 6 节） |
| Workers（预览） | `landarch-preview` | 验收环境，`npx wrangler deploy --env preview`。2026-12-20 已多次部署，最新 version `6b0f41d4-8af5-42da-98f5-36e48af858f9`（https://landarch-preview.landarch-zw.workers.dev） |
| R2 | 桶 `landarch-cas-img` | 全部案例图片对象。2026-12-20 API 实测：**23,230 个对象、1,650,134,750 字节（1,650 MB / 1.537 GiB）**，距 10 GB 免费存储约剩 8.4 GB；其中当前站点引用对象 8,855 个（400/960），其余为桶内既有变体/原图等，**只增不删、禁止整桶清空/覆盖**。手账图片已迁至 `img/cas/handbooks/<slug>/`（48 文件，960+1600，immutable 缓存） |
| R2 自定义域名 | `img.landarch.top` | 图片直通 R2 CDN、不消耗 Worker 请求。绑定命令：`npx wrangler r2 bucket domain add landarch-cas-img --domain img.landarch.top`，随后验证域名 Active 且任一老图 `https://img.landarch.top/img/cas/<slug>/01-960.webp` 可开（Step 0 状态见 git 提交记录/控制台实测） |
| Pages / D1 / KV | 未使用 | 数据走静态分片 JSON；扩到数万仍不够快时再评估 D1 检索，不要预设已接入 |
| DNS / 注册商 | `landarch.top` | DNS 托管 Cloudflare（zone active）；注册商 **Spaceship**，用户名 `henian`，2027 年 11 月续费（站长 2026-12-20 提供） |

图片 URL 规则（前端实际使用，2026-12-20 切图策略）：**普通图册案例默认单档 1400px WebP q84（`method=6`，只降不升）**；深度手账或 `publish_case.py --hd` 时额外生成 **2000px WebP q90** 详情档。上传一律带 `Cache-Control: public, max-age=31536000, immutable`。前端直指已存在档位、不先撞 404：列表首图/缩略图用该案例已存最佳档（旧图 960、新图 1400、HD 新图取 1400 缩略），详情主图/灯箱用源内最高档直连（旧 960 / 新 1400 / HD 2000），缺失时 onerror 按 2000→1400→960→400 回退→内联 SVG 占位。**老图源最高只有 960（实测 400/960 存在，1600/2000/jpg 不存在），旧案例上限即 960px。** 手账图片已全部迁入 R2 `img/cas/handbooks/<slug>/`（960 显示＋1600 灯箱）。

### 2.3 凭据

- 优先 `npx wrangler login`（OAuth，浏览器一键授权），不要手动去后台建 Token。
- 仅当批量操作确实超出 OAuth 时，用 `.env` 的 `<CLOUDFLARE_API_TOKEN>` / `<R2_ACCESS_KEY_ID>` / `<R2_SECRET_ACCESS_KEY>`（键结构见 `.env.example`，值只存本机 `.env`，不进 Git、不进聊天）。

## 3. UI 标准（定稿，不许改丑、不许加角标）

以仓库根 `landarch.html` 为最终视觉标准：纯白底 `#FFFFFF`、hairline `#EAEAEA`、墨色 `#111111`；Noto Serif SC 显示字体 + Inter/Noto Sans SC 正文 + JetBrains Mono 数字；sticky 导航（图册/手账/图谱与简历）；图册含分类胶囊、下拉、检索（`/` 快捷键）、排序、画廊网格/目录索引双视图、悬停阻尼预览、详情全屏层与灯箱；手账含主题/年份筛选与阅读层；图谱为 16 节点四轨 DAG。改版只许在数据层和性能层动手，版式、文案和微动效（入场 stagger ≤360ms、卡图 hover scale 1.035、胶囊滑动、DAG 流动虚线、`prefers-reduced-motion` 分支）不许改形。界面上不加任何技术角标、画幅标签、版本徽标或给开发者看的说明文字。

## 4. 目录地图（当前机器）

| 路径 | 用途 |
|---|---|
| `site/` | **正式新工程源码**（wrangler.toml、package.json、public/） |
| `landarch.html` | 定稿 UI 设计源（build_frontend 的输入，改 UI 先改这里再重建） |
| `tools/` | `scrape_legacy.py`（抓旧站原始资源）、`extract_legacy.py`（抽 656+7）、`build_site_data.py`、`build_frontend.py`、`publish_case.py`、`backfill_webp.py` |
| `data/backup-legacy/` | 旧正式站只读底稿（raw HTML/JS/CSS、656 条 json、手账 json、引用对象清单 `r2-referenced-manifest.json`）。**被 .gitignore 排除，不进 GitHub**，可由两个抓取脚本重现 |
| `data/new-cases/` | `publish_case.py` 产出的新案例记录（进 Git，由 build_site_data 合并） |
| `D:\景观思想库\案例资料\` | 原始素材冷备份（仓库外，禁止整夹直发；公开页不展示来源/授权归档说明） |
| `LANDARCH_HANDOFF.md` | 2026-12-19 历史审计（盒子时代结论已被本文取代部分以本文为准） |

## 5. 发布与传图命令（全部本机执行）

```powershell
# 构建（在仓库根）
npm --prefix site run build
# 预览部署（必经，验收后才发正式）
npx --prefix site wrangler deploy --env preview
# 正式部署（仅站长明确同意后）
npx --prefix site wrangler deploy --env production

# 新案例发布：案例目录放源图 + meta.json{"title","designer","location","year","type","region","description","tags"?}
python tools\publish_case.py <case_dir> [--slug <slug>] [--dry-run]
# 默认单档 1400px(q84，只降不升)；深度手账/--hd 额外加 2000px(q90)。wrangler 传 R2（img/cas/<slug>/NN-*.webp）
# Cache-Control: public, max-age=31536000, immutable；再 npm run build 并部署预览

# 老图双档回填（只增不删、断点续传，状态 tools/.backfill-state.json）
python tools\backfill_webp.py --dry-run --limit 3     # 先验
python tools\backfill_webp.py --confirm-write          # 正式补齐（分批执行）
```

## 6. 回退基线与历史锚点

- 新工程回退：`git revert <bad-commit>`（或 checkout 上一良好提交）→ `npm --prefix site run build` → 重新部署对应环境。Workers 侧亦可 `npx wrangler rollback` 或控制台切回上一 deployment。
- 数据回退：R2 只增不删的回填对象可保留（前端优先链不受影响）；误删风险靠「禁止 delete」纪律 + 桶外底稿（`data/backup-legacy/` 本机与对象清单）兜底。
- 历史锚点（旧正式站，仅作记录）：缓存版本 `20261116bf`，version_id `ae5059d4-532a-4334-8b60-ab8635ef4522`；旧预览至 `20261122sd`。首次新正式部署后，线上版本以 Cloudflare 控制台 Deployments 为准，旧 deployment 保留在列表中供必要时切回（切回前必须人工确认）。
- 2026-12-22 图册扩容上线记录：正式站新版 `2db571e1-0349-4671-b5fd-b9a6b5e4bad1`（main 合并提交 `9c46d8e`，功能分支 `feat/drawings-and-webp`）；图册 1636 条（老 656 + 新增 980）、设计图 5279 张（人工复审下架 20）、R2 占用约 5.51 GB；回退锚点 `83f3cbeb-f755-4b20-b487-58f8db91f06e` 保留在 Deployments 历史中，切回前须人工确认。
- 2026-12-22 十一分类体系上线记录：正式站新版 `8a896f90-333a-4627-bb0f-acf1de5d2ceb`（main 合并提交 `f26c20b`，功能分支 `feat/atlas-reclassify`）；图册 1636 条按 11 类分布（公园 304 / 驿站 227 / 庭园 442 / 街道 84 / 滨水 104 / 广场 43 / 生态 20 / 住区 85 / 公共与校园 108 / 装置与艺术 130 / 其他 89），设计图 5279 张；回退锚点 `2db571e1…` 与 `83f3cbeb…` 均保留在 Deployments 历史中，切回前须人工确认。
- 2026-12-23 设计图批2上线记录：正式站新版 `ea9c865d-48e7-49b2-8db4-93dea9600bb1`（main 合并提交 `c39247d`，功能分支 `feat/drawings-batch2-p04`）；图册 1636 条不变、设计图 7758 张（6 分类：总平 1491=S302/A1189、剖面 687=S136/A551、轴测 1097=S235/A862、分析图 2442=S278/A2164、效果图 1837=S415/A1422、节点 204=S43/A161；人工复审 20 条保持下架、1 例同哈希去重）、R2 占用 5,892,285,674 字节（未触 9.2 GB 熔断线）；回退锚点 `8a896f90…`、`2db571e1…`、`83f3cbeb…` 均保留在 Deployments 历史中，切回前须人工确认。

## 7. 已知留项（不得当作已完成宣传）

1. `img.landarch.top` 已于 2026-12-20 绑定并验证 Active（ownership/ssl 均 active；HTTPS 老图 200 `image/webp`，字节数与桶内对象一致）。注：经本机 Bot 代理（10808）的 HTTPS 对新子域握手失败而 HTTP 正常，属本地代理环节问题，浏览器/运行时直连正常；上线验收以浏览器实测为准。纯静态 Assets 部署不带 `binding`（wrangler 4.176 assets-only 限制），`wrangler.toml` 已按此配置。存量老图浏览器缓存仍为源站默认 4 小时（`max-age=14400`）：1 年浏览器/边缘缓存需在控制台为 `img.landarch.top` 建 Cache Rule（现令牌缺 Cache Rules 权限，API 返回未授权）；新上传对象已自带 immutable 1 年头，不依赖该规则。
2. 全量回填：新双档逻辑已实跑首页前 6 条＋N001 共 47 图（960 既有不重编码、2000 因源宽 ≤960 全部跳过不拉伸，零上传零删除）；全量执行仍用 `--confirm-write` 分批并核对 `tools/.backfill-state.json`，旧案例无更高源可补，2000 档只对未来新发且源宽 ≥2000 的图生效。
3. Google Fonts 外链仍在定稿源中（国内首屏风险）：正式部署前评估自托管子集，替换只许换字体加载方式，不许改字体栈与版式。
4. 手账配图已迁 R2 并在阅读层按原文顺序渲染全部正文插图（960 显示、1600 灯箱，图注已剥离来源/许可字样）；手账日期字段在旧站无结构化来源，当前为空、界面不展示伪造日期。手账共 11 篇（2026-12-20）：N01–N07 由旧站迁移，N08–N11（沃勒维孔特、岐江与群力、高线、雪铁龙公园·动态花园）由本地深度档案摄取（`tools/ingest_local_handbooks.py`，剥离资料来源/许可段与图注来源、引用标记）并迁图入 R2 后合入；本地原档案仍在 `D:\景观思想库\案例资料\` 只读保留。
5. 来源与库存（2026-12-20 盘点）：656 条公开数据**不含来源网站字段**（公开页按规则剥离，全库检索 gooood/Landezine/ArchDaily 仅命中首页奖项/访谈外链，非案例来源），无法按域名回溯分布；49 个深度档案的 `sources-and-images.json` 来源以设计方/官方站为主（tclf.org 21、historicengland 10…）、照片以 Wikimedia Commons 为主。本机**未发现独立的「1000+ 推荐库」目录**；可清洗扩容的现成池为 GitHub 归档分支 `henian0528/henian:cursor/landscape-cases-archive-20261110-5814`（220 项目/2,130 媒体，zip 制式，未合 main），另有 `D:\bot-base\outputs\case-digest`（约两打日期案例，index.html+images 制式）与 gooood.py 小样输出（4 例）。扩容路径：克隆归档分支→按 slug/标题与 656 去重→补 meta.json→`publish_case.py` 入库。
6. `cases-index.json` 当前约 270 KB（656 条）；扩到数万时需改为分片检索（page JSON 已生成，前端可切换）。
