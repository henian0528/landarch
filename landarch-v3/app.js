(() => {
const SECTORS = [
  { zh:'论文', fr:'THÈSES', word:'Recherche', char:'研', charFr:'Lire · la terre', resFr:'thèses & articles', type:'期刊论文',
    items:[
      ['城市绿道使用者感知与空间特征的耦合研究','中国园林 · 示例','2025','10.12','以街景图像与问卷数据对照，识别影响绿道体验的六类空间要素，并给出可操作的设计阈值。'],
      ['基于街景语义分割的绿视率测度与优化','风景园林 · 示例','2025','06.03','提出一套从街景采样到语义分割的绿视率测度流程，在两个片区验证其与主观评价的一致性。'],
      ['雨水花园植物群落的生态效益评价','景观设计学 · 示例','2024','12.20','对比三种植物配置在径流削减与生境营造上的表现，讨论低维护群落的设计策略。'],
      ['乡村景观韧性评估框架初探','学位论文 · 示例','2024','05.18','从格局、过程、社会三个维度建立评估指标，以一处山地村落为例进行应用。'],
      ['公园可达性与健康公平的空间错配','会议论文 · 示例','2023','11.02','基于步行网络计算公园服务覆盖，揭示老龄人口聚集区的服务缺口。']
    ]},
  { zh:'竞赛', fr:'CONCOURS', word:'Concours', char:'竞', charFr:'Jouer · le site', resFr:'concours & prix', type:'设计竞赛',
    items:[
      ['潮汐之间 · 滨海湿地修复设计','IFLA 学生竞赛 · 示例','2025','08.30','以潮汐节律为设计时钟，把退化滩涂转译为可随潮位变化的生境与步道系统。'],
      ['铁轨的第二次生命 · 废弃线路更新','艾景奖 · 示例','2025','04.11','保留铁轨肌理，植入雨水花园与社区菜园，让线性遗存成为日常的公共空间。'],
      ['屋顶上的田野','中日韩风景园林竞赛 · 示例','2024','09.07','以模块化种植床组织屋顶农业，兼顾隔热、雨水收集与邻里交往。'],
      ['一条会呼吸的河','LA 先锋奖 · 示例','2024','03.22','拆除硬质驳岸，以分级台地回应洪水位，重建河流与城市的边界。'],
      ['校园里的微森林','校内竞赛 · 示例','2023','06.15','用宫胁造林法在边角地营造多层次群落，三年内形成可观察的小型生态系统。']
    ]},
  { zh:'设计', fr:'PROJETS', word:'Projets', char:'造', charFr:'Dessiner · le lieu', resFr:'projets & dessins', type:'设计作品',
    items:[
      ['月洞门后的口袋公园','社区更新 · 示例','2025','07.09','在 600㎡ 的老旧院落里，以一道月洞门组织视线与动线，留出可被居民改写的空地。'],
      ['等高线花园','课程设计 · 示例','2025','01.16','把场地 0.5m 等高线直接转译为种植带和座凳，让地形成为可以坐下来的东西。'],
      ['山地步道与观景亭','风景区规划 · 示例','2024','10.28','沿山脊布置三处轻质观景亭，以最小扰动建立游线与视廊。'],
      ['校园雨水花园','建成项目 · 示例','2024','04.02','改造教学楼前草坪为下凹绿地，雨天成池，晴天成园。'],
      ['花窗研究 · 冰裂纹的几何','研究性设计 · 示例','2023','12.01','对传统花窗图案进行参数化重绘，探索其在当代景观构筑物中的应用。']
    ]},
  { zh:'随笔', fr:'ESSAIS', word:'Essais', char:'记', charFr:'Écrire · la saison', resFr:'notes & essais', type:'随笔',
    items:[
      ['在园林里数花窗','园记 · 示例','2025','11.01','一个下午，四十二扇花窗，每一扇都是一次取景。'],
      ['等高线是土地的指纹','杂记 · 示例','2025','09.14','第一次在地形图上看懂一座山，是在暴雨后的现场。'],
      ['一棵银杏的四季','观察笔记 · 示例','2025','05.20','每月同一时间给同一棵树拍一张照，记录它怎样改变一条街。'],
      ['重读《设计结合自然》','读书笔记 · 示例','2024','08.08','麦克哈格的叠图法放在今天的数据环境里，还剩下什么？'],
      ['写给雨的园子','随想 · 示例','2024','06.21','雨不是需要排走的东西，而是园子的一部分。']
    ]}
];
const $ = s => document.querySelector(s);
const stage = $('#stage');
let cur = 0, sel = 0, rot = 0, query = '';

/* scale stage to window */
/* v3: stage is fluid (100vw × 100vh grid). Only the compass is sized to its slot — no page-level scale. */
const slot = document.getElementById('compassSlot');
function fitCompass(){
  const r = slot.getBoundingClientRect();
  // ring is 400px; leave room for side buttons (±56px) and pager
  const k = Math.max(.55, Math.min((r.width-150)/400, (r.height-10)/400, 1.45));
  stage.style.setProperty('--k', k.toFixed(3));
}
new ResizeObserver(fitCompass).observe(slot); addEventListener('resize', fitCompass); fitCompass();

/* compass ring: ticks + labels on arcs */
const NS='http://www.w3.org/2000/svg';
const ticks = $('#ticks');
for(let i=0;i<120;i++){
  const a=i*3*Math.PI/180, long=i%10===0, r1=200, r2=long?188:195;
  const l=document.createElementNS(NS,'line');
  l.setAttribute('x1',220+r1*Math.sin(a)); l.setAttribute('y1',220-r1*Math.cos(a));
  l.setAttribute('x2',220+r2*Math.sin(a)); l.setAttribute('y2',220-r2*Math.cos(a));
  l.setAttribute('stroke','#1b2a48'); l.setAttribute('stroke-width', long?1:.5); ticks.appendChild(l);
}
const labels = $('#sectorLabels'), defs = $('#ring defs');
SECTORS.forEach((s,i)=>{
  // arc centered at angle i*90 (clockwise from top), radius 172, span 80deg
  const c=i*90, a0=(c-40)*Math.PI/180, a1=(c+40)*Math.PI/180, R=172;
  const p=document.createElementNS(NS,'path');
  p.setAttribute('id','sa'+i);
  p.setAttribute('d',`M${220+R*Math.sin(a0)} ${220-R*Math.cos(a0)} A${R} ${R} 0 0 1 ${220+R*Math.sin(a1)} ${220-R*Math.cos(a1)}`);
  defs.appendChild(p);
  const t=document.createElementNS(NS,'text'); const tp=document.createElementNS(NS,'textPath');
  tp.setAttribute('href','#sa'+i); tp.setAttribute('startOffset','50%'); tp.setAttribute('text-anchor','middle');
  tp.textContent=`0${i+1} ${s.fr} · ${s.zh}`; t.appendChild(tp); t.dataset.i=i;
  t.addEventListener('click',()=>go(i)); labels.appendChild(t);
});

/* list + detail */
function filtered(i){
  const s=SECTORS[i]; if(!query) return s.items.map((it,k)=>[it,k]);
  return s.items.map((it,k)=>[it,k]).filter(([it])=>(it[0]+it[1]+it[4]).includes(query));
}
function renderList(){
  const s=SECTORS[cur], rows=filtered(cur), ol=$('#list');
  ol.innerHTML='';
  if(!rows.length){ ol.innerHTML='<li class="empty" style="display:block">没有找到「'+query+'」· rien trouvé</li>'; }
  rows.forEach(([it],k)=>{
    const li=document.createElement('li'); li.style.animationDelay=(k*60)+'ms';
    li.innerHTML=`<span class="n">0${k+1}</span><div><h4>${it[0]}</h4><small>${it[1]} · landarch.top</small></div><time>${it[3]}<em>${it[2]}</em></time>`;
    li.onmouseenter=()=>{sel=k;markSel(false)}; li.onclick=()=>{sel=k;markSel();open()};
    ol.appendChild(li);
  });
  $('#resCount').textContent=rows.length; $('#resZh').textContent=s.zh; $('#resFr').textContent=s.resFr;
  sel=Math.min(sel,Math.max(rows.length-1,0)); markSel();
}
function markSel(anim=true){
  [...document.querySelectorAll('#list li')].forEach((li,k)=>li.classList.toggle('on',k===sel));
  const rows=filtered(cur); if(!rows.length) return;
  const it=rows[sel][0], s=SECTORS[cur];
  $('#dNo').textContent='N° '+String(sel+1).padStart(2,'0');
  $('#dType').textContent=s.type; $('#dWhere').textContent=it[1]+' · '+it[2];
  $('#dTitle').textContent=it[0]; $('#dText').textContent=it[4];
  $('#recentTitle').textContent=it[0]; $('#recentDate').textContent=it[3];
  const d=$('#detail'); if(anim){d.classList.remove('swap'); void d.offsetWidth; d.classList.add('swap');}
}

/* switch sector */
function go(i, dir){
  if(i<0){ toast('首页 · Accueil — 你已经在这里了'); return; }
  const n=SECTORS.length; const prev=cur; i=((i%n)+n)%n;
  // shortest rotation
  let delta=i-prev; if(delta>2) delta-=4; if(delta<-2) delta+=4; if(dir) delta=dir;
  rot-=delta*90; cur=i; sel=0;
  $('#ringRot').style.transform=`rotate(${rot}deg)`;
  $('#diamond').style.transform=`rotate(${45+rot/2}deg)`;
  const s=SECTORS[i];
  swap(['#diaWord','#bigNum','#recent','#scriptHead'],()=>{
    $('#diaWord').textContent=s.word; $('#bigNum').textContent='0'+(i+1);
    $('#scriptHead').textContent=['Flâner dans le paysage','Jouer avec le site','Dessiner le lieu','Écrire la saison'][i];
  });
  const hc=$('#hugeChar'); hc.classList.add('out');
  setTimeout(()=>{hc.textContent=s.char; hc.classList.remove('out')},300);
  $('#charFr').textContent=s.charFr;
  $('#diaChip').textContent=`N° 0${i+1} · ${s.items.length} ITEMS`;
  $('#pager').textContent=`0${i+1} / 04`; $('#sideLab').textContent=s.fr; $('#footSec').textContent=s.fr;
  $('#chipIdx').textContent='0'+(i+1);
  document.querySelectorAll('#tabs button').forEach(b=>b.classList.toggle('on',+b.dataset.i===i));
  document.querySelectorAll('.tag').forEach(t=>t.classList.toggle('on',t.dataset.go==String(i)));
  document.querySelectorAll('#sectorLabels text').forEach(t=>t.classList.toggle('on',+t.dataset.i===i));
  renderList();
}
function swap(sels,fn){
  sels.forEach(s=>$(s).classList.add('fade'));
  setTimeout(()=>{fn(); sels.forEach(s=>$(s).classList.remove('fade'))},320);
}
function open(){
  const rows=filtered(cur); if(!rows.length) return;
  toast(`「${rows[sel][0][0]}」详情页建设中 · bientôt`);
}
let tt; function toast(m){const t=$('#toast'); t.textContent=m; t.classList.add('show'); clearTimeout(tt); tt=setTimeout(()=>t.classList.remove('show'),2200);}

/* events */
document.querySelectorAll('#tabs button').forEach(b=>b.onclick=()=>go(+b.dataset.i));
document.querySelectorAll('.tag').forEach(t=>t.onclick=()=>{ if(t.dataset.go!==undefined) go(+t.dataset.go); else toast(t.title+' · 建设中'); });
$('#prev').onclick=()=>go(cur-1,-1); $('#next').onclick=()=>go(cur+1,1);
let wheelLock=0;
$('#compass').addEventListener('wheel',e=>{e.preventDefault(); const now=Date.now(); if(now-wheelLock<650) return; wheelLock=now; e.deltaY>0?go(cur+1,1):go(cur-1,-1);},{passive:false});
const q=$('#q');
q.addEventListener('input',()=>{query=q.value.trim(); $('#qPill').textContent=query?'筛选':'全部';
  if(query){ const hit=SECTORS.findIndex((_,i)=>filtered(i).length); if(hit>=0&&!filtered(cur).length){go(hit);return;} }
  renderList();});
addEventListener('keydown',e=>{
  if(document.activeElement===q){ if(e.key==='Escape'){q.value='';query='';q.blur();renderList();} if(e.key==='Enter') open(); return; }
  if(e.key==='ArrowRight') go(cur+1,1);
  else if(e.key==='ArrowLeft') go(cur-1,-1);
  else if(e.key==='ArrowDown'){e.preventDefault(); sel=Math.min(sel+1,filtered(cur).length-1); markSel();}
  else if(e.key==='ArrowUp'){e.preventDefault(); sel=Math.max(sel-1,0); markSel();}
  else if(/^[1-4]$/.test(e.key)) go(+e.key-1);
  else if(e.key==='Enter') open();
  else if(e.key==='/'){e.preventDefault(); q.focus();}
});

/* parallax collage */
const layers=[...document.querySelectorAll('[data-depth]')].map(el=>({el,d:+el.dataset.depth,base:getComputedStyle(el).transform}));
stage.addEventListener('mousemove',e=>{
  const r=stage.getBoundingClientRect(), x=(e.clientX-r.left)/r.width-.5, y=(e.clientY-r.top)/r.height-.5;
  layers.forEach(({el,d})=>el.style.translate=`${-x*d}px ${-y*d}px`);
});

/* date + clock */
const DOW=['SUN','MON','TUE','WED','THU','FRI','SAT'];
function tick(){
  const d=new Date(), p=n=>String(n).padStart(2,'0');
  $('#bigDate').textContent=`${d.getFullYear()}/${p(d.getMonth()+1)}/${p(d.getDate())}`;
  $('#dow').textContent=DOW[d.getDay()];
  $('#dateDot').textContent=`${d.getFullYear()}.${p(d.getMonth()+1)}.${p(d.getDate())} ${DOW[d.getDay()]}.`;
  $('#clock').textContent=`${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
  $('#footClock').textContent=`${p(d.getHours())}:${p(d.getMinutes())}`;
  $('#pmDay').textContent=p(d.getDate());
  document.querySelector('.postmark text[font-style]').textContent=['Jan.','Fév.','Mars','Avr.','Mai','Juin','Juil.','Août','Sept.','Oct.','Nov.','Déc.'][d.getMonth()];
}
tick(); setInterval(tick,1000);
$('#totalCnt').textContent=SECTORS.reduce((a,s)=>a+s.items.length,0);

/* petals */
const pc=$('#petals');
for(let i=0;i<14;i++){const p=document.createElement('i'); p.className='petal'+(i%3===0?' b':'');
  p.style.left=(Math.random()*110)+'vw'; p.style.animationDuration=(14+Math.random()*14)+'s';
  p.style.animationDelay=(-Math.random()*28)+'s'; p.style.scale=(.6+Math.random()*.8); pc.appendChild(p);}

/* initial */
go(0); setTimeout(()=>{$('#hugeChar').textContent='境'; $('#charFr').textContent='Habiter · le paysage';},340); $('#ghostNum').textContent='04';
document.body.classList.add('intro');
requestAnimationFrame(()=>requestAnimationFrame(()=>{
  [...document.querySelectorAll('.collage>*')].forEach((el,k)=>el.style.transitionDelay=(k*90)+'ms');
  document.body.classList.remove('intro');
}));
})();

/* v3 fluid */ (()=>{const b=document.createElement('div');b.textContent='v3 · fluid';b.style.cssText='position:fixed;right:10px;bottom:48px;z-index:99;font:11px/1 ui-monospace,monospace;padding:6px 8px;background:#1b2a48;color:#fff;opacity:.75';document.body.appendChild(b);})();
