/* Crucible site. Every number comes from data.js (written by `make site` from the pipeline's own files).
   The mind map is driven by the pipeline's real log lines, one step at a time:
     Replay: the recorded logs in data.js (output/runs/*.log), "All" shows task B's full story first, then the run that shipped for A, C, D and E.
     Live:   `make serve` streams a real rerun (REPLAY=1: answers from the cache, 0 model calls) into output/live/.
   Every step is kept in the list under the map; "Details" shows what really happened, from the log and the
   shipped package. */
(() => {
'use strict';
const D = window.CRUCIBLE_DATA;
const $ = id => document.getElementById(id);
if (!D) { document.body.insertAdjacentHTML('afterbegin', '<p style="padding:40px">data.js is missing: run make site.</p>'); return; }

/* ------------------------------------------------------------------ data + plain words */
const AXES = D.axes, LETTERS = AXES.map(a => a.axis), AX = Object.fromEntries(AXES.map(a => [a.axis, a]));
const DET = D.tasks;
const TITLE = {}, SEED = {};
AXES.forEach(a => a.attempts.forEach(t => { TITLE[t.task_id] = t.title; SEED[t.task_id] = t.seed; }));
const title = tid => TITLE[tid] || tid;

const CHECKS = [
  {n:'Static checks',      tip:'Is the task folder complete and safe? Fixed versions, no internet during tests, no secrets, and the test writer never saw the solution.'},
  {n:'Novelty',            tip:'The feature must not already exist in the real click library, not even in its newest code.'},
  {n:'Traceability',       tip:'Each rule in the task has tests, and each test says which rule it checks.'},
  {n:'Technique coverage', tip:'Each rule is tested in the planned ways: edge values, combinations, error cases and so on.'},
  {n:'Sufficiency',        tip:'An AI judge reads the rules and each test. A test is fair only if the rules really ask for what it checks.'},
  {n:'Decoys',             tip:'Three almost-right fake solutions are tried. The tests must catch every one, for the right reason.'},
  {n:'Mutation testing',   tip:'Small bugs are planted in the solution on purpose. The tests must catch at least 85% of them.'},
  {n:'Harbor nop',         tip:'nop = no changes. Harbor, the official runner, tests the original code. It must score 0.'},
  {n:'Harbor oracle ×3',   tip:'oracle = the hidden solution applied. Harbor runs it 3 times. It must score 1 every time.'},
  {n:'Diversity',          tip:'The task must be clearly different from the other four tasks.'},
];
const CHECK_AT = {'static':0, 'novelty':1, 'traceability':2, 'technique coverage':3, 'sufficiency':4, 'decoys':5, 'mutation':6};
const GATE_NAME = {static:0, novelty:1, traceability:2, technique_coverage:3, sufficiency:4, decoys:5, mutation:6, matrix:7, flakiness:8, diversity:9};
const HELP = {
  root:'The starting point: the real open-source click library, version ' + D.repo.tag + '.\nIt is never changed.',
  map:'A program reads the library\'s code to learn what is in it.\nNo AI here.',
  plan:'Picks 5 different new features to build.\nEach has a backup idea in case the first one fails.',
  spec:'An AI writes the task: what the new feature must do, as a numbered list of rules.',
  solution:'A second AI writes working code for the feature.\nIt is hidden: it is the answer key.',
  tests:'A third AI writes hidden tests from the rules only.\nIt never sees the answer key, so the tests can\'t be rigged.',
  verify:'Runs the tests: they must fail on the original code and pass with the solution.\nThe library\'s 2,434 old tests must still pass.',
  gauntlet:'10 automatic quality checks.\nA task is ready only if it passes all of them.',
  ship:'Passed everything. Packed as a finished task.',
  final:'The finished tasks, ready to hand in.'
};
function simple(p) {
  const s = p.toLowerCase();
  if (s.includes('already pass')) return 'some tests passed even without the new feature, so they prove nothing';
  if (s.includes('fail with the solution') || s.includes('fails with the reference solution')) return 'a test failed even with the correct solution';
  if (s.includes('no longer imports')) return 'the code change broke the library';
  if (s.includes('matched 0 times')) return 'the code change did not fit the file';
  if (s.includes('wrong implementation passed')) return 'an almost-right fake solution passed the tests';
  if (s.includes('went undetected') || s.includes('survived')) return 'a planted bug was not caught';
  return 'a check found a problem';
}
const uniq = a => [...new Set(a)];
const join = a => a.length < 2 ? (a[0] || '') : a.slice(0, -1).join(', ') + ' and ' + a[a.length - 1];
const cap = s => s.charAt(0).toUpperCase() + s.slice(1);
const WHO = {spec:'requirements', solution:'solution', tests:'tests'};
const STEPNAME = {spec:'Requirements', solution:'Solution', tests:'Tests'};
const sentences = (s, n = 2) => String(s || '').trim().split(/(?<=[.!?])\s+(?=[A-Z(`])/).slice(0, n).join(' ');

/* ------------------------------------------------------------------ html helpers for the step details */
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const H = (t, body) => `<h5>${t}</h5>${body}`;
const KV = (rows, cls = '') => `<div class="kv ${cls}">${rows.filter(Boolean).map(([k, v]) => `<span>${k}</span><div>${v}</div>`).join('')}</div>`;
const UL = items => `<ul>${items.map(i => `<li>${i}</li>`).join('')}</ul>`;
const PRE = s => `<pre>${esc(s)}</pre>`;
const CHIPS = items => `<div class="chips">${items.map(i => `<span class="chip">${esc(i)}</span>`).join('')}</div>`;
const TICK = ok => ok ? '<span class="ok">✓</span>' : '<span class="no">✗</span>';
const table = (head, rows) => `<table class="t2"><tr>${head.map(h => `<th>${h}</th>`).join('')}</tr>${rows.map(r => `<tr>${r.map(c => `<td>${c}</td>`).join('')}</tr>`).join('')}</table>`;
function patchHtml(p) {
  const lines = String(p || '').split('\n'), cut = lines.length > 80;
  return `<pre>${lines.slice(0, 80).map(l => { const e = esc(l); return l.startsWith('+') ? `<span class="add">${e}</span>` : l.startsWith('-') ? `<span class="del">${e}</span>` : e; }).join('\n')}${cut ? `\n… ${lines.length - 80} more lines` : ''}</pre>`;
}
const testNames = d => Object.entries((d.files || {}).tests || {}).map(([f, c]) => [f, (c.match(/^\s*def (test_\w+)/gm) || []).map(x => x.trim().slice(4))]);
const NOT_SHIPPED = 'This idea was not shipped, so only its log lines are kept here.';

/* ------------------------------------------------------------------ svg nodes */
const NS = 'http://www.w3.org/2000/svg';
const svg = $('tree'), gE = $('gE'), gL = $('gL'), gN = $('gN'), gP = $('gP');
const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
function el(tag, attrs, parent) { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (parent) parent.appendChild(e); return e; }
const nodes = {}, E = [], loops = [];
const ICON = {run:'…', done:'✓', fail:'✗', repair:'↻'};
const short = (s, max) => s.length > max ? s.slice(0, max - 1).trimEnd() + '…' : s;

function mk(id, w, h, rx = 10) {
  const g = el('g', {class:'n', 'data-id':id, 'data-s':'wait'}, gN);
  el('rect', {class:'halo', x:0, y:0, width:w, height:h, rx}, g);
  el('rect', {class:'box', x:0, y:0, width:w, height:h, rx}, g);
  return nodes[id] = {id, g, w, h, x:0, y:0, tx:0, ty:0, vis:true, state:'wait'};
}
function txt(n, cls, x, y, s, anchor = 'middle') { const t = el('text', {class:'t ' + cls, x, y, 'text-anchor':anchor, 'dominant-baseline':'central'}, n.g); t.textContent = s; return t; }
function badge(n) { const s = el('g', {class:'st'}, n.g); el('circle', {cx:n.w - 2, cy:2, r:8.5}, s); n.ico = el('text', {x:n.w - 2, y:2.5, 'text-anchor':'middle', 'dominant-baseline':'central'}, s); }
function help(n, tip, cy = n.h / 2) {
  const q = el('g', {class:'q'}, n.g); q.dataset.tip = tip;
  el('rect', {class:'hit', x:n.w - 22, y:cy - 11, width:22, height:22}, q);
  el('circle', {cx:n.w - 11, cy, r:7}, q);
  const t = el('text', {x:n.w - 11, y:cy + .5, 'text-anchor':'middle', 'dominant-baseline':'central'}, q); t.textContent = '?';
  n.q = q; return q;
}
function step(id, w, h, label, tip, cls = '') { const n = mk(id, w, h); txt(n, cls, (w - 16) / 2, h / 2, label); help(n, tip); badge(n); return n; }

/* the 10 checks open as a panel of two columns (1-5, 6-10) right of the "10 checks" node */
const CW = 164, CG = 10, CH = 30, PNL = {w:CW * 2 + CG + 20, h:5 * CH - 5 + 20};
const COL = {root:16, map:156, plan:284, task:420, spec:670, sub:822, verify:956, gate:1088, chk:1250, ship:1630, final:1746};
const W = 1880, ROW = 92, ROW_S = 80, EXP = PNL.h + 40, PAD = 30;

{ const r = mk('root', 104, 56); txt(r, '', 44, 20, 'click'); txt(r, 'sub', 44, 38, 'version ' + D.repo.tag); help(r, HELP.root); badge(r); }
step('map', 92, 40, 'Read code', HELP.map);
step('plan', 98, 40, 'Pick ideas', HELP.plan);
LETTERS.forEach(T => {
  const a = AX[T];
  const t = mk(T + '.task', 212, 52);
  el('circle', {class:'bc', cx:22, cy:26, r:13}, t.g);
  const b = el('text', {class:'bl', x:22, y:26.5, 'text-anchor':'middle', 'dominant-baseline':'central'}, t.g); b.textContent = T;
  t.title = txt(t, 's', 42, 19, short(a.attempts[0].title, 22), 'start'); t.title.style.fontWeight = 700;
  t.sub = txt(t, 'sub', 42, 35, a.kind, 'start');
  help(t, ''); badge(t);
  step(T + '.spec', 116, 38, 'Requirements', HELP.spec);
  step(T + '.solution', 96, 30, 'Solution', HELP.solution, 's');
  step(T + '.tests', 96, 30, 'Tests', HELP.tests, 's');
  step(T + '.verify', 94, 38, 'Test run', HELP.verify);
  const g = mk(T + '.gauntlet', 132, 58);
  g.label = txt(g, '', 58, 19, '10 checks'); help(g, HELP.gauntlet, 19); badge(g);
  g.sq = CHECKS.map((c, i) => el('rect', {class:'chk', x:8 + i * 11.8, y:36, width:9, height:9, rx:2}, g.g));
  const pn = mk(T + '.panel', PNL.w, PNL.h, 12); pn.g.classList.add('panel');
  for (let i = 0; i < 10; i++) {
    const c = mk(`${T}.c${i}`, CW, 25, 8); c.g.classList.add('ck');
    el('circle', {class:'nb', cx:13, cy:12.5, r:9}, c.g);
    c.nl = el('text', {class:'nl', x:13, y:13, 'text-anchor':'middle', 'dominant-baseline':'central'}, c.g); c.nl.textContent = i + 1;
    txt(c, 's', 28, 12.5, CHECKS[i].n, 'start'); help(c, CHECKS[i].tip);
  }
  step(T + '.ship', 80, 38, 'Ready', HELP.ship);
});
{ const f = mk('final', 118, 84, 14); txt(f, '', 52, 27, 'Hand in'); f.count = txt(f, 'big', 59, 57, '0 / 5'); help(f, HELP.final, 27); badge(f); }

function edge(a, b, cond) { E.push({a, b, el:el('path', {class:'e'}, gE), cond}); }
edge('root', 'map'); edge('map', 'plan');
LETTERS.forEach(T => {
  edge('plan', T + '.task'); edge(T + '.task', T + '.spec');
  edge(T + '.spec', T + '.solution'); edge(T + '.spec', T + '.tests');
  edge(T + '.solution', T + '.verify'); edge(T + '.tests', T + '.verify'); edge(T + '.verify', T + '.gauntlet');
  edge(T + '.gauntlet', T + '.ship', () => !S[T].expanded);
  edge(T + '.gauntlet', T + '.panel', () => S[T].expanded); edge(T + '.panel', T + '.ship', () => S[T].expanded);
  edge(T + '.ship', 'final');
});

/* the arrow that sits after the current step: click it for the next step */
const arrow = el('g', {class:'nextArr', role:'button', 'aria-label':'Next step'}, gP);
el('circle', {class:'ring', cx:0, cy:0, r:12}, arrow); el('circle', {class:'dot', cx:0, cy:0, r:12}, arrow);
{ const t = el('text', {x:0, y:1, 'text-anchor':'middle', 'dominant-baseline':'central'}, arrow); t.textContent = '→'; }
arrow.dataset.tip = 'Next step';
let arrowAt = null;

/* ------------------------------------------------------------------ layout + tween */
let sel = 'all', curH = 500, targetH = 500, anim = 0, instant = false;
const S = {};
const freshTask = () => ({expanded:false, begun:false, tid:null, flag:null, flagged:[], pending:null, shipped:false, rounds:0});
LETTERS.forEach(T => S[T] = freshTask());

function place(id, x, cy, vis = true) { const n = nodes[id]; n.tx = x; n.ty = cy - n.h / 2; n.vis = vis; }
function layout() {
  const vis = sel === 'all' ? LETTERS : [sel];
  let y = PAD; const cen = {}, any = vis.some(T => S[T].expanded);
  vis.forEach(T => { const h = S[T].expanded ? EXP : any ? ROW_S : ROW; cen[T] = y + h / 2; y += h; });
  const mid = (PAD + y) / 2;
  targetH = y + PAD;
  place('root', COL.root, mid); place('map', COL.map, mid); place('plan', COL.plan, mid); place('final', COL.final, mid);
  LETTERS.forEach(T => {
    const on = vis.includes(T), cy = on ? cen[T] : mid;
    place(T + '.task', COL.task, cy, on); place(T + '.spec', COL.spec, cy, on);
    place(T + '.solution', COL.sub, cy - 22, on); place(T + '.tests', COL.sub, cy + 22, on);
    place(T + '.verify', COL.verify, cy, on); place(T + '.gauntlet', COL.gate, cy, on); place(T + '.ship', COL.ship, cy, on);
    const open = on && S[T].expanded;
    place(T + '.panel', open ? COL.chk : COL.gate + 20, cy, open);
    for (let i = 0; i < 10; i++) {
      if (open) place(`${T}.c${i}`, COL.chk + 10 + (i < 5 ? 0 : CW + CG), cy - PNL.h / 2 + 10 + 12.5 + (i % 5) * CH, true);
      else place(`${T}.c${i}`, COL.gate + 20, cy, false);
    }
  });
}
function relayout(now) {
  layout();
  Object.values(nodes).forEach(n => n.g.classList.toggle('hid', !n.vis));
  cancelAnimationFrame(anim);
  if (now || instant || reduce) { Object.values(nodes).forEach(n => { n.x = n.tx; n.y = n.ty; }); curH = targetH; draw(); return; }
  const from = {}; Object.values(nodes).forEach(n => from[n.id] = [n.x, n.y]);
  const h0 = curH, t0 = performance.now(), dur = 600;
  const tick = t => {
    const k = Math.min(1, (t - t0) / dur), e = k < .5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
    Object.values(nodes).forEach(n => { const [x0, y0] = from[n.id]; n.x = x0 + (n.tx - x0) * e; n.y = y0 + (n.ty - y0) * e; });
    curH = h0 + (targetH - h0) * e; draw();
    if (k < 1) anim = requestAnimationFrame(tick);
  };
  anim = requestAnimationFrame(tick);
}
const edgeVis = e => nodes[e.a].vis && nodes[e.b].vis && (!e.cond || e.cond());
function edgePath(e) {
  const A = nodes[e.a], B = nodes[e.b];
  const x1 = A.x + A.w, y1 = A.y + A.h / 2, x2 = B.x, y2 = B.y + B.h / 2, dx = (x2 - x1) * .5;
  return `M${x1.toFixed(1)} ${y1.toFixed(1)} C${(x1 + dx).toFixed(1)} ${y1.toFixed(1)}, ${(x2 - dx).toFixed(1)} ${y2.toFixed(1)}, ${x2.toFixed(1)} ${y2.toFixed(1)}`;
}
function loopPath(L) {
  const F = nodes[L.from], T = nodes[L.to];
  const ex = T.x + T.w / 2, ey = T.y - 2;
  if (L.from.includes('.c')) {
    const sx = F.x, sy = F.y + F.h / 2;
    if (L.to.endsWith('.tests')) { const by = T.y + T.h + 2, bot = Math.max(sy, by) + 30; return [`M${sx} ${sy} C${sx - 70} ${sy}, ${ex + 40} ${bot}, ${ex} ${by}`, (sx + ex) / 2, bot - 4]; }
    const top = Math.min(sy, ey) - 46; return [`M${sx} ${sy} C${sx - 70} ${sy}, ${ex + 40} ${top}, ${ex} ${ey}`, (sx + ex) / 2, Math.min(sy, top) + 8];
  }
  if (L.to.endsWith('.tests')) {
    const by = T.y + T.h + 2, sx = F.x + F.w / 2, sy = F.y + F.h, bot = Math.max(sy, by) + 24 + (L.lift || 0);
    return [`M${sx} ${sy} C${sx} ${bot}, ${ex + 30} ${bot}, ${ex} ${by}`, (sx + ex) / 2 + 10, bot + 2];
  }
  const sx = F.x + F.w / 2, sy = F.y, top = Math.min(sy, ey) - 30 - (L.lift || 0);
  return [`M${sx} ${sy} C${sx} ${top}, ${ex + 30} ${top}, ${ex} ${ey}`, (sx + ex) / 2 + 10, top + 6];
}
function draw() {
  Object.values(nodes).forEach(n => n.g.setAttribute('transform', `translate(${n.x.toFixed(1)},${n.y.toFixed(1)})`));
  E.forEach(e => { e.el.setAttribute('d', edgePath(e)); e.el.classList.toggle('hid', !edgeVis(e)); });
  loops.forEach(L => {
    const [d, lx, ly] = loopPath(L), on = nodes[L.from].vis && nodes[L.to].vis;
    L.p.setAttribute('d', d); L.t.setAttribute('x', lx); L.t.setAttribute('y', ly);
    L.p.style.display = L.t.style.display = on ? '' : 'none';
  });
  const a = arrowAt && nodes[arrowAt];
  if (a && a.vis) { arrow.setAttribute('transform', `translate(${(a.x + a.w + 18).toFixed(1)},${(a.y + a.h / 2).toFixed(1)})`); arrow.style.opacity = 1; arrow.style.pointerEvents = ''; }
  else { arrow.style.opacity = 0; arrow.style.pointerEvents = 'none'; }
  svg.setAttribute('viewBox', `0 0 ${W} ${curH.toFixed(1)}`);
}

/* ------------------------------------------------------------------ states */
function setState(id, s, icon) {
  const n = nodes[id]; if (!n) return;
  if (n.state === 'wait' && s !== 'wait') E.filter(e => e.b === id).forEach(lightEdge);
  n.state = s; n.g.dataset.s = s; if (n.ico) n.ico.textContent = icon || ICON[s] || '';
}
function lightEdge(e) {
  if (e.el.classList.contains('on')) return;
  e.el.classList.add('on');
  if (reduce || instant || !edgeVis(e)) return;
  const p = e.el, dur = 450, c = el('circle', {r:4.5, class:'particle'}, gP), t0 = performance.now();
  (function f(now) {
    const k = Math.min(1, (now - t0) / dur), pt = p.getPointAtLength(p.getTotalLength() * k);
    c.setAttribute('cx', pt.x); c.setAttribute('cy', pt.y);
    if (k < 1) requestAnimationFrame(f); else c.remove();
  })(t0);
}
function sq(T, i, cls) { const r = nodes[T + '.gauntlet'].sq[i]; r.classList.remove('run', 'pass', 'fail', 'flag'); if (cls) r.classList.add(cls); }
function checkState(T, i, s) {  // wait | run | pass | fail | flag (passed, but the finding sends the tests to repair)
  const id = `${T}.c${i}`;
  setState(id, s === 'pass' ? 'done' : s === 'flag' ? 'repair' : s);
  nodes[id].nl.textContent = {pass:'✓', fail:'✗', flag:'!'}[s] || i + 1;
  sq(T, i, s === 'wait' ? '' : s);
}
const TASK_NODES = T => ['task', 'spec', 'solution', 'tests', 'verify', 'gauntlet', 'ship'].map(k => T + '.' + k).concat([...Array(10)].map((_, i) => `${T}.c${i}`));
function resetTask(T) {
  TASK_NODES(T).forEach(id => setState(id, 'wait'));
  E.filter(e => TASK_NODES(T).includes(e.b) || e.a === T + '.ship').forEach(e => e.el.classList.remove('on'));
  for (let i = loops.length - 1; i >= 0; i--) if (loops[i].T === T) { loops[i].p.remove(); loops[i].t.remove(); loops.splice(i, 1); }
  for (let i = 0; i < 10; i++) checkState(T, i, 'wait');
  nodes[T + '.gauntlet'].label.textContent = '10 checks';
  const keep = S[T].shipped; S[T] = freshTask(); S[T].shipped = keep;
}
function addLoop(T, from, to, round) {
  loops.filter(L => L.T === T).forEach(L => { L.p.classList.add('past'); L.t.classList.add('past'); });
  const p = el('path', {class:'loop', 'marker-end':'url(#mArrow)'}, gL);
  const t = el('text', {class:'lbl', 'text-anchor':'middle'}, gL); t.textContent = 'fix ' + round;
  loops.push({T, from, to, round, p, t, lift:(loops.filter(L => L.T === T && L.to === to).length % 3) * 12});
  draw();
}
function expand(T) {
  let changed = false;
  LETTERS.forEach(X => { const want = X === T; if (S[X].expanded !== want) { S[X].expanded = want; changed = true; } });
  if (changed) relayout();
}
function taskTip(T, tid) { return `${title(tid)}\nThe one-line idea: “${SEED[tid] || AX[T].attempts[0].seed}”`; }

/* ------------------------------------------------------------------ the step list */
const slist = $('slist'), stepNo = $('stepNo');
let stepCount = 0, said = null, logBuf = [];
function say(big, small, tone, det) { said = {big, small, tone, det, T:cur}; }
function cardHtml(n, c, working) {
  const log = !working && logBuf.length ? H('The real log lines', PRE(logBuf.join('\n'))) : '';
  const body = (c.det || '') + log;
  return `<div class="num">${working ? '…' : n}</div><div class="cb">
    <div class="ch">${esc(c.big)}${c.T && sel === 'all' ? `<span class="tk">${c.T}</span>` : ''}</div>
    <div class="cs">${esc(c.small || '')}</div>
    ${body ? `<details class="cd"><summary>Details</summary><div class="det">${body}</div></details>` : ''}</div>`;
}
function addCard(c, working) {
  let w = slist.querySelector('.card.working'); if (w) w.remove();
  slist.querySelectorAll('.card.last').forEach(x => x.classList.remove('last'));
  const empty = slist.querySelector('.empty'); if (empty) empty.remove();
  const d = document.createElement('div');
  d.className = 'card ' + (working ? 'working last' : (c.tone || 'info') + ' last');
  d.innerHTML = cardHtml(stepCount, c, working);
  if (!working) slist.querySelectorAll('details.cd[open]').forEach(x => x.open = false);
  slist.appendChild(d);
  const dd = d.querySelector('details.cd'); if (dd && c.open) dd.open = true;
  if (!instant) showCard(d);
}
/* one step's details open at a time */
slist.addEventListener('toggle', e => {
  const d = e.target;
  if (!d.open || !d.classList || !d.classList.contains('cd')) return;
  slist.querySelectorAll('details.cd[open]').forEach(x => { if (x !== d) x.open = false; });
  setTimeout(() => showCard(d.closest('.card')), 0);
}, true);
function showCard(card, now) { slist.scrollTo({top:Math.max(0, card.offsetTop - 10), behavior:now ? 'instant' : 'smooth'}); }
function toBottom(now) { slist.scrollTo({top:slist.scrollHeight, behavior:now ? 'instant' : 'smooth'}); }
function emptyList(big, small) { slist.innerHTML = `<div class="empty"><b>${esc(big)}</b><br>${esc(small)}</div>`; }
const ST = {ship:0, rep:0, fb:0};
const scope = () => sel === 'all' ? LETTERS : [sel];
function count() { nodes.final.count.textContent = `${ST.ship} / ${scope().length}`; }

/* ------------------------------------------------------------------ the parser: one real log line -> the map */
const KINDS = [[/trying backup seed/, 'fallback'], [/SHIPPED/, 'shipped'], [/REJECTED|: build failed|gauntlet rejected|: error: /, 'rejected'],
  [/^=== axis/, 'axis'], [/: spec$/, 'spec'], [/requirements, \d+ technique/, 'spec_done'], [/(spec|solution|tests) attempt \d+ rejected/, 'retry'],
  [/: solution \(/, 'solution'], [/patch: \d+ lines/, 'solution_done'], [/: tests \(/, 'tests'], [/feature test modules/, 'tests_done'],
  [/: docker verify/, 'verify'], [/verify ok=True/, 'verify_ok'], [/verify ok=False/, 'verify_fail'], [/verify repair round|repair round \d/, 'repair'],
  [/blame ->/, 'blame'], [/gauntlet round/, 'gauntlet'], [/^\s*(static|novelty|traceability|technique coverage|sufficiency|decoys|mutation):/, 'check'],
  [/: harbor/, 'harbor'], [/(nop|oracle):? rewards=|cross-check:/, 'harbor_result'], [/: package$/, 'package']];
const classify = t => (KINDS.find(([rx]) => rx.test(t)) || [0, 'info'])[1];
const nums = s => (s || '').split(',').map(x => parseFloat(x)).filter(x => !isNaN(x));
const rawProblems = text => { const m = text.match(/problems=\[(.*)\]/); return m ? (m[1].match(/'([^']+)'/g) || []).map(x => x.slice(1, -1)) : []; };
function evalCheck(name, t) {
  if (name === 'static' || name === 'novelty') return /: PASS/.test(t) ? 'pass' : 'fail';
  if (name === 'traceability') { const m = t.match(/(\d+)\/(\d+) REQs, (\d+)\/(\d+) tests/); return m && m[1] === m[2] && m[3] === m[4] ? 'pass' : 'fail'; }
  if (name === 'technique coverage') return /missing=\[\]/.test(t) ? 'pass' : 'fail';
  if (name === 'sufficiency') { const m = t.match(/(\d+)\/(\d+) fair/); return m && m[1] === m[2] ? 'pass' : 'fail'; }
  if (name === 'decoys') return (t.match(/->(\w+)/g) || []).every(x => x === '->rejected_right_reason') ? 'pass' : 'fail';
  if (name === 'mutation') { const m = t.match(/kill rate ([\d.]+) \(threshold ([\d.]+)\)/); if (m && +m[1] < +m[2]) return 'fail'; return /real gap|spec ambiguity|weak/.test(t) ? 'flag' : 'pass'; }
  return 'pass';
}
function checkWords(name, t, res) {
  let m;
  if (name === 'static') return res === 'pass' ? 'Files complete, versions fixed, no internet, no secrets.' : 'Something in the task folder is not right.';
  if (name === 'novelty') return res === 'pass' ? 'This feature does not exist in the real library yet.' : 'This feature already exists in the real library.';
  if (name === 'traceability' && (m = t.match(/(\d+)\/(\d+) REQs, (\d+)\/(\d+) tests/))) return `${m[1]} of ${m[2]} rules have tests · ${m[3]} of ${m[4]} tests name their rule.`;
  if (name === 'technique coverage') return res === 'pass' ? 'Every rule is tested in all the planned ways.' : 'Some rules are not tested in every planned way.';
  if (name === 'sufficiency' && (m = t.match(/(\d+)\/(\d+) fair/))) return `The judge found ${m[1]} of ${m[2]} tests fair.`;
  if (name === 'decoys') { const ok = (t.match(/->rejected_right_reason/g) || []).length, n = (t.match(/->/g) || []).length; return `${ok} of ${n} almost-right fake solutions were caught.`; }
  if (name === 'mutation' && (m = t.match(/(\d+)\/(\d+) killed/))) {
    const s = `${m[1]} of ${m[2]} planted bugs caught (need 85%).`;
    return res === 'flag' ? s + ' Some real gaps slipped through, so the tests will be improved.' : res === 'fail' ? `Only ${m[1]} of ${m[2]} planted bugs caught. Not enough.` : s;
  }
  return '';
}

/* details for each of the 10 checks: what it is, what this run found, why it matters */
function checkDetail(name, t, res, d) {
  let m, out = '';
  if (name === 'static') {
    out = d ? H('What was checked (shipped package)', UL(d.static.map(x => `${TICK(x.ok)} ${esc(x.check)}`))) : H('Result', PRE(t.trim()));
  } else if (name === 'novelty') {
    const syms = (t.match(/'([^']+)': True/g) || []).map(x => x.split("'")[1]);
    out = H('New names this feature adds', CHIPS(syms)) + `<div>None of them exist in click ${esc(D.repo.tag)}${d ? `, nor on the newest upstream code (commit ${esc(String(d.novelty.upstream_sha).slice(0, 7))})` : ''}.</div>`;
  } else if (name === 'traceability') {
    out = d ? H('Rules and their tests', table(['Rule', 'What it says', 'Tests'], d.reqs.map(r => [esc(r.id), esc(r.title), r.cases]))) : '';
  } else if (name === 'technique coverage') {
    m = t.match(/(\d+)\/(\d+)/);
    out = (m ? `<div>${m[1]} of ${m[2]} planned rule × technique pairs have a test.</div>` : '') +
      (d ? H('Techniques per rule', table(['Rule', 'Tested with'], d.reqs.map(r => [esc(r.id), esc(r.techniques.join(', '))]))) : '');
  } else if (name === 'sufficiency') {
    m = t.match(/(\d+)\/(\d+) fair/);
    out = m ? KV([['Tests judged', m[2]], ['Fair', `${m[1]} ${TICK(m[1] === m[2])}`], ['Unfair', String(m[2] - m[1])], ['Judge saw', 'the rules and the tests only, never the solution']]) : PRE(t.trim());
  } else if (name === 'decoys') {
    const pairs = (t.match(/([a-z ]+)->(\w+)/g) || []).map(x => x.trim().split('->'));
    out = H('The fake solutions', table(['Fake solution', 'What is wrong with it', 'Result'], pairs.map(([k, s]) => {
      const dd = d && d.decoys.find(x => x.kind === k);
      return [esc(k), dd ? esc(sentences(dd.description, 1)) : '', s === 'rejected_right_reason' ? '<span class="ok">✓ caught</span>' : '<span class="no">✗ passed the tests</span>'];
    })));
  } else if (name === 'mutation') {
    m = t.match(/(\d+)\/(\d+) killed, (\d+) equivalent, kill rate ([\d.]+)/);
    const surv = (t.match(/\('m\d+', '([a-z ]+)'\)/g) || []).map(x => x.split("'")[3]);
    const c = k => surv.filter(x => x === k).length;
    out = (m ? KV([['Planted bugs', m[2]], ['Caught', `${m[1]} (${(+m[4] * 100).toFixed(1)}%, need 85%)`], ['Equivalent', `${m[3]} (they don't change behaviour, so no test can catch them; not counted)`]]) : '') +
      (surv.length ? H('Bugs that slipped through', UL([
        c('real gap') && `<b>${c('real gap')} real gap${c('real gap') > 1 ? 's' : ''}</b>: the tests should have caught these → the tests go back to be improved`,
        c('unspecified') && `<b>${c('unspecified')} unspecified</b>: the rules don't say what should happen, so no test may demand it`,
        c('equivalent') && `<b>${c('equivalent')} equivalent</b>: same behaviour as the solution`].filter(Boolean))) : '') +
      (d && res === 'pass' ? H('Kinds of bugs planted (shipped version)', table(['Kind', 'Caught'], Object.entries(d.mutation.by_operator).map(([k, v]) => [esc(k), `${v.killed} / ${v.total}`]))) : '');
  }
  return out;
}

let cur = null;
function begin(T, tid) {
  resetTask(T);
  S[T].begun = true; S[T].tid = tid;
  const t = nodes[T + '.task'];
  t.title.textContent = short(title(tid), 22);
  t.sub.textContent = AX[T].attempts.length > 1 && tid !== AX[T].attempts[0].task_id ? 'backup idea' : AX[T].kind;
  t.q.dataset.tip = taskTip(T, tid);
  ['root', 'map', 'plan'].forEach(id => nodes[id].state === 'wait' && setState(id, 'done'));
  setState(T + '.task', 'run');
}
const ensure = (T, tid) => { if (!S[T].begun || (tid && S[T].tid !== tid)) begin(T, tid || AX[T].task_id); };

/* apply() returns 'stop' when this line is a step worth pausing on, 'start' when it starts work */
function apply(L, force) {
  const text = L.text, kind = force || classify(text);
  const ax = (text.match(/^=== axis ([A-E])/) || [])[1] || ((text.match(/\bclick-([a-e])-/) || [])[1] || '').toUpperCase() || L.axis || cur;
  const tid = (text.match(/\b(click-[a-e]-[a-z0-9-]+?)(?=[:\s),']|$)/) || [])[1];
  const T = ax && S[ax] ? ax : null;
  if (!T || (sel !== 'all' && T !== sel)) return null;
  cur = T;
  const st = S[T], P = T + '.', name = () => title(tid || st.tid), d = DET[tid || st.tid];
  const at = id => { arrowAt = id; };
  switch (kind) {
    case 'axis': if (/^=== axis [A-E]: \S+$/.test(text)) {
      begin(T, tid); at(P + 'task');
      const backup = AX[T].attempts.length > 1 && tid !== AX[T].attempts[0].task_id;
      say(`Task ${T}: ${name()}`, `The one-line idea: “${SEED[tid] || ''}”`, 'info',
        KV([['Task', `${T} · ${esc(AX[T].kind)}`], ['The idea', esc(SEED[tid] || '')], ['Which idea', backup ? 'The backup idea (the first one was dropped)' : 'The first idea']]) +
        H('What happens next', '<div>Requirements → Solution and Tests (written separately) → Test run → 10 checks → Ready.</div>'));
      return 'stop'; } return null;
    case 'fallback': {
      const prev = st.tid; ST.fb++; begin(T, tid); setState(P + 'task', 'repair', '↪'); at(P + 'task');
      say('Trying the backup idea', `The first idea for task ${T} was dropped. Now building: “${title(tid)}”.`, 'fix',
        KV([['Dropped', esc(title(prev))], ['Now building', esc(title(tid))], ['Its one-line idea', esc(SEED[tid] || '')]]) +
        H('Why there is a backup', '<div>Every task was planned with two ideas. If the first cannot pass, the factory builds the second on its own, with no human help.</div>'));
      return 'stop'; }
    case 'rejected': {
      if (nodes[P + 'task'].state === 'fail') return null;  // already shown
      setState(P + 'task', 'fail'); setState(P + 'ship', 'fail');
      if (/build failed/.test(text)) {
        setState(P + 'verify', 'fail'); at(P + 'verify');
        const raw = (text.split('build failed at verify: ')[1] || '').split('; ').filter(Boolean), why = uniq(raw.map(simple));
        say('This idea is dropped', cap(join(why.length ? why : ['the tests and the solution never agreed'])) + '.', 'bad',
          KV([['Where it failed', 'Test run'], ['Why', esc(cap(join(why)) + '.')], ['Exact reason', esc(raw.join('; '))], ['What happens now', 'The idea is set aside with its reason. The backup idea is built instead.']], 'fault bad') +
          H('Note', '<div>At this point the test run had no automatic repair, so one failure dropped the idea. The factory later got one (fix-4), which you will see in the later runs.</div>'));
      } else {
        setState(P + 'gauntlet', 'fail'); at(P + 'gauntlet');
        for (let i = 0; i < 10; i++) { const s = nodes[`${T}.c${i}`].state; if (s === 'run' || s === 'repair') checkState(T, i, 'fail'); }
        const g = ((text.match(/failed gates: \[([^\]]*)\]/) || text.match(/gauntlet rejected: (.*)$/) || [])[1] || '').replace(/'/g, '').split(/,\s*/).filter(Boolean);
        const names = g.map(x => CHECKS[GATE_NAME[x]] && CHECKS[GATE_NAME[x]].n).filter(Boolean);
        say('This idea is dropped', names.length && names.length < 4 ? `It still failed ${join(names)} after ${st.rounds} rounds of automatic fixes.` : `It did not pass the 10 checks after ${st.rounds} rounds of automatic fixes.`, 'bad',
          KV([['Where it failed', '10 checks'], ['Checks that failed', esc(names.join(', ') || '—')], ['Fix rounds tried', String(st.rounds)], ['What happens now', /moved to/.test(text) ? 'Set aside in output/rejected/ with its reason.' : 'Set aside with its reason.']], 'fault bad'));
      }
      return 'stop'; }
    case 'spec': ensure(T, tid); if (nodes[P + 'spec'].state !== 'wait') begin(T, tid); setState(P + 'spec', 'run'); at(null);
      say('Writing the requirements', 'An AI turns the one-line idea into clear, numbered rules.'); return 'start';
    case 'spec_done': { setState(P + 'spec', 'done'); at(P + 'spec'); const n = +(text.match(/(\d+) requirements/) || [])[1];
      say('Requirements written', `${n} numbered rules say exactly what the new feature must do.`, 'good',
        (d ? H(d.reqs.length === n ? 'The rules' : `The rules (from the shipped version, which has ${d.reqs.length})`, table(['Rule', 'What it says'], d.reqs.map(r => [esc(r.id), esc(r.title)]))) +
          H('The full text', `<details><summary>instruction.md</summary>${PRE(d.files.instruction)}</details>`) : `<div>${NOT_SHIPPED}</div>`));
      return 'stop'; }
    case 'retry': {
      const w = text.match(/(spec|solution|tests) attempt (\d+)/); setState(P + w[1], 'repair'); at(P + w[1]);
      const err = (text.match(/rejected: \[['"](.*)/) || [])[1] || '';
      say(`The ${WHO[w[1]]} needs another try`, `${cap(simple(text))}. The AI writes it again, shown the error.`, 'fix',
        KV([['Where it failed', `${STEPNAME[w[1]]} (checked right after it was written)`], ['What went wrong', esc(cap(simple(text)) + '.')], ['Whose fault', w[1] === 'solution' ? 'The solution: the feature code itself' : `The ${WHO[w[1]]}`],
            ['Goes back to', STEPNAME[w[1]]], ['How it is fixed', 'The same AI writes it again, this time shown the exact error.']], 'fault') +
        H('The exact error', PRE(err.split('\\n')[0].replace(/['"\]]+$/, ''))));
      return 'stop'; }
    case 'solution': ensure(T, tid); setState(P + 'solution', 'run'); at(null);
      say('Writing the solution', 'A second AI writes code for the feature. It only sees the rules.'); return 'start';
    case 'solution_done': { setState(P + 'solution', 'done'); at(P + 'solution'); const n = (text.match(/(\d+) lines/) || [])[1];
      const files = d ? (d.files.patch.match(/^\+\+\+ b\/(.+)$/gm) || []).map(x => x.slice(6)) : [];
      say('Solution written', `${n} lines of code. It is kept hidden: it is the answer key.`, 'good',
        (d ? H('Files it changes', CHIPS(files)) + H('The code change (shipped version)', patchHtml(d.files.patch)) : `<div>${NOT_SHIPPED}</div>`));
      return 'stop'; }
    case 'tests': ensure(T, tid); setState(P + 'tests', 'run'); at(null);
      say('Writing hidden tests', 'A third AI writes tests from the rules only. It never sees the solution.'); return 'start';
    case 'tests_done': { setState(P + 'tests', 'done'); at(P + 'tests');
      const tn = d ? testNames(d) : [], total = tn.reduce((s, [, x]) => s + x.length, 0);
      say('Tests written', 'They will decide if someone\'s solution really works.', 'good',
        (d ? H(`The tests (shipped version: ${total})`, tn.map(([f, x]) => `<div style="margin:4px 0"><b>${esc(f)}</b></div>${CHIPS(x)}`).join('')) : `<div>${NOT_SHIPPED}</div>`));
      return 'stop'; }
    case 'verify': ensure(T, tid); setState(P + 'verify', 'run'); at(null);
      say('Running the tests', 'First on the original code, then with the solution added.'); return 'start';
    case 'verify_ok': { setState(P + 'verify', 'done'); at(P + 'verify');
      const m = text.match(/'fail_to_pass': (\d+), 'pass_to_pass': (\d+), 'existing_at_base': (\d+)/);
      say('The tests work', m ? `${m[1]} new tests fail on the original code and pass with the solution. All ${(+m[2]).toLocaleString()} old tests still pass.` : '', 'good',
        (m ? KV([['New tests', `${m[1]}: ${TICK(1)} fail on the original code, ${TICK(1)} pass with the solution`], ['Old tests', `${(+m[2]).toLocaleString()} still pass with the solution ${TICK(1)}`], ['Where', 'In Docker, on click ' + esc(D.repo.tag)]]) : ''));
      return 'stop'; }
    case 'verify_fail': { setState(P + 'verify', 'fail'); at(P + 'verify');
      const raw = rawProblems(text), why = uniq(raw.map(simple));
      say('Something doesn\'t add up', cap(join(why)) + '.', 'bad',
        KV([['Where it failed', 'Test run'], ['What went wrong', esc(cap(join(why)) + '.')], ['What happens now', 'The factory works out who is at fault (next step).']], 'fault bad') +
        H('Exact problems', UL(raw.map(x => esc(x.length > 260 ? x.slice(0, 260) + '…' : x)))));
      return 'stop'; }
    case 'repair': {
      const r = +(text.match(/round (\d+)/) || [0, 1])[1]; ST.rep++;
      if (/verify repair round/.test(text)) {
        const b = text.match(/blame -> (\w+): ?(.*)$/), who = b ? b[1] : 'tests';
        if (nodes[P + who]) { addLoop(T, P + 'verify', P + who, r); setState(P + who, 'repair'); at(P + who); }
        say(`Fixing it automatically (fix ${r})`, `A judge decided the ${WHO[who] || who} were at fault, so they go back to be rewritten.`, 'fix',
          KV([['Where it failed', 'Test run'], ['Whose fault', `The ${WHO[who] || who} (decided by the blame judge)`], ['Judge\'s reason', esc(sentences(b && b[2], 2))],
              ['Goes back to', STEPNAME[who] || who], ['Then', `The ${WHO[who] || who} are rewritten with this reason, and the test run happens again.`]], 'fault') +
          H('How the judge decides', '<div>It reads the failure and can blame the requirements, the solution or the tests. Only that step is redone.</div>'));
        return 'stop';
      }
      st.rounds = r;
      const why = uniq(((text.match(/"([^"]{20,})/g) || []).map(x => simple(x))).filter(x => x !== 'a check found a problem'));
      st.pending = {round:r, from:st.flag || P + 'gauntlet', why, checks:uniq(st.flagged)};
      setState(P + 'gauntlet', 'repair');
      return null; }
    case 'blame': {
      const b = text.match(/blame -> (\w+): ?(.*)$/), pd = st.pending || {round:1, from:P + 'gauntlet', why:[], checks:[]}, who = b ? b[1] : 'tests';
      if (nodes[P + who]) { addLoop(T, nodes[pd.from].vis ? pd.from : P + 'gauntlet', P + who, pd.round); setState(P + who, 'repair'); at(P + who); }
      say(`Fixing it automatically (round ${pd.round})`, `${pd.why.length ? cap(join(pd.why)) + '. ' : ''}The ${WHO[who] || who} go back to be improved, then the 10 checks run again.`, 'fix',
        KV([['Where it failed', `10 checks${pd.checks.length ? ': ' + esc(pd.checks.join(', ')) : ''}`], ['What was wrong', esc(cap(join(pd.why.length ? pd.why : ['a check found a problem'])) + '.')],
            ['Whose fault', `The ${WHO[who] || who} (decided by the blame judge)`], ['Judge\'s reason', esc(sentences(b && b[2], 2))],
            ['Goes back to', STEPNAME[who] || who], ['Then', 'The 10 checks run again from the start.']], 'fault') +
        H('How the judge decides', '<div>It reads what the checks found and can blame the requirements, the solution or the tests. Only that step is redone.</div>'));
      st.flagged = [];
      return 'stop'; }
    case 'gauntlet': {
      ensure(T, tid);
      const r = +(text.match(/round (\d+)/) || [0, 0])[1];
      for (let i = 0; i < 10; i++) checkState(T, i, 'wait');
      st.flag = null; st.flagged = [];
      nodes[P + 'gauntlet'].label.textContent = r ? `10 checks · try ${r + 1}` : '10 checks';
      setState(P + 'gauntlet', 'run');
      expand(T); checkState(T, 0, 'run'); at(P + 'gauntlet');
      say(r ? `The 10 checks, again (try ${r + 1})` : 'The 10 quality checks', 'They run one by one. The task is ready only if all 10 pass.', 'info',
        H('The checks, in order', `<ol class="ol">${CHECKS.map(c => `<li>${esc(c.n)}</li>`).join('')}</ol>`));
      return 'stop'; }
    case 'check': {
      const nm = text.trim().split(':')[0], i = CHECK_AT[nm]; if (i === undefined) return null;
      const res = evalCheck(nm, text);
      checkState(T, i, res); at(P + 'panel');
      if (res !== 'pass') { st.flag = P + 'panel'; st.flagged.push(CHECKS[i].n); }
      if (i < 6) checkState(T, i + 1, 'run');
      say(`${res === 'pass' ? '✓' : res === 'flag' ? '!' : '✗'} Check ${i + 1} of 10: ${CHECKS[i].n}`, checkWords(nm, text, res), res === 'pass' ? 'good' : res === 'flag' ? 'fix' : 'bad',
        checkDetail(nm, text, res, d)); said.open = true;
      return 'stop'; }
    case 'harbor':
      if (!st.expanded || nodes[P + 'gauntlet'].state !== 'run') return null;
      if (/harbor nop/.test(text)) { checkState(T, 7, 'run'); at(null); say('Check 8 of 10: Harbor nop', 'Harbor, the official test runner, tries the original code. It must score 0.'); return 'start'; }
      if (/harbor oracle x/.test(text)) { checkState(T, 8, 'run'); at(null); say('Check 9 of 10: Harbor oracle ×3', 'Harbor runs the hidden solution 3 times. It must score 1 every time.'); return 'start'; }
      return null;
    case 'harbor_result': {
      let m;
      const rule = H('How Harbor scores', '<div>If any old test fails: 0. If all new tests pass: 1. Otherwise: the share of new tests that pass.</div>');
      if ((m = text.match(/nop:? rewards=\[([^\]]*)\]/)) && nodes[`${T}.c7`].state === 'run') {
        const ok = nums(m[1]).every(x => x === 0); checkState(T, 7, ok ? 'pass' : 'fail'); at(P + 'panel');
        say(`${ok ? '✓' : '✗'} Check 8 of 10: Harbor nop`, ok ? 'The original code scores 0: the task really needs new work.' : 'The original code already scores points.', ok ? 'good' : 'bad',
          KV([['Score', esc(m[1])], ['Expected', '0.0'], ['Command', '<code>harbor run -a nop</code>']]) + rule); said.open = true;
        return 'stop';
      }
      if ((m = text.match(/oracle:? rewards=\[([^\]]*)\]/)) && nodes[`${T}.c8`].state === 'run') {
        const o = nums(m[1]), ok = o.length && o.every(x => x === 1); checkState(T, 8, ok ? 'pass' : 'fail'); at(P + 'panel');
        say(`${ok ? '✓' : '✗'} Check 9 of 10: Harbor oracle ×3`, `The solution scored ${o.join(' · ')}.${ok ? ' No flaky tests.' : ''}`, ok ? 'good' : 'bad',
          KV([['Scores', esc(o.join(', '))], ['Expected', '1.0 every time'], ['Command', '<code>harbor run -a oracle</code>, 3 times']]) + rule); said.open = true;
        return 'stop';
      }
      if (/cross-check:/.test(text) && /False/.test(text)) { checkState(T, 6, 'fail'); at(P + 'panel'); say('✗ Check 7 of 10: Mutation testing', 'Harbor did not agree that the planted bugs fail.', 'bad'); return 'stop'; }
      return null; }
    case 'diversity': {  // synthetic: the 10th check is decided at the end, before shipping
      checkState(T, 9, 'pass'); at(P + 'panel');
      const dv = D.diversity || {}, mine = (dv.pairs || []).filter(p => p.a === (tid || st.tid) || p.b === (tid || st.tid)).sort((a, b) => b.overall - a.overall)[0];
      say('✓ Check 10 of 10: Diversity', 'Different files, functions and rules from the other tasks.', 'good',
        KV([['Closest other task', mine ? `${esc(title(mine.a === (tid || st.tid) ? mine.b : mine.a))}: ${Math.round(mine.overall * 100)}% similar` : '—'],
          ['Highest between any two tasks', `${Math.round((dv.max_overall_similarity || 0) * 100)}%`], ['Measured on', 'files changed, new names, words in the rules']])); said.open = true;
      return 'stop'; }
    case 'shipped': {
      checkState(T, 9, 'pass');
      TASK_NODES(T).forEach(id => nodes[id].state === 'repair' && setState(id, 'done'));
      loops.filter(L => L.T === T).forEach(L => { L.p.classList.add('past'); L.t.classList.add('past'); });
      setState(P + 'gauntlet', 'done'); setState(P + 'ship', 'done'); setState(P + 'task', 'done'); at(P + 'ship');
      if (nodes.final.state === 'wait') setState('final', 'run');
      if (!st.shipped) { st.shipped = true; ST.ship++; count(); }
      if (ST.ship === scope().length) setState('final', 'done');
      const dm = d && d.demo, k = dm ? 0 : -1;
      say(`Task ${T} is ready ✓`, d ? `${name()}: ${d.verify.fail_to_pass} hidden tests · ${d.mutation.killed} of ${d.mutation.generated - d.mutation.equivalent} planted bugs caught · ${d.decoys.length} of ${d.decoys.length} fake solutions caught.` : name(), 'good',
        d ? KV([['Task folder', `<code>${esc(d.evidence.package)}</code>`], ['Proof of all 10 checks', `<code>${esc(d.evidence.certificate)}</code>`], ['Harbor', `nop ${esc(d.matrix.nop.join(', '))} · oracle ${esc(d.matrix.oracle.join(', '))}`]]) +
          (k === 0 ? H('See the feature work', `<div><b>${esc(dm.before[0].title)}</b></div>` +
            `<div style="margin-top:4px">Original click ${esc(D.repo.tag)} ${TICK(0)}</div>${PRE('$ ' + dm.before[0].argv.join(' ') + '\n' + ((dm.before[0].stdout || '') + (dm.before[0].stderr || '')).trim().split('\n').slice(-6).join('\n'))}` +
            `<div>With the new feature ${TICK(1)}</div>${PRE('$ ' + dm.after[0].argv.join(' ') + '\n' + ((dm.after[0].stdout || '') + (dm.after[0].stderr || '')).trim())}`) : '') : '');
      return 'stop'; }
  }
  return null;
}

/* ------------------------------------------------------------------ the step player */
let queue = [], token = 0, busy = false, auto = false, mode = 'replay', es = null, streaming = false, waiter = null, started = false, ended = false;
const nextBtn = $('nextBtn'), autoBtn = $('autoBtn'), backBtn = $('backBtn');
const sleep = ms => new Promise(r => setTimeout(r, instant ? 0 : ms));
const FIX_OF = label => { const m = label.match(/fix(?:es)? (\d)(?: to (\d))?/); if (!m) return []; const a = +m[1], b = +(m[2] || m[1]); return (D.pipeline_changes || []).filter(f => { const n = +f.id.split('-')[1]; return n >= a && n <= b; }); };
function push(L) {
  if (classify(L.text) === 'shipped') queue.push({line:{...L, text:L.text.replace(/: SHIPPED.*/, ': diversity')}, kind:'diversity'});
  queue.push({line:L});
}
function attempts(lines) {
  const out = []; let cur = null;
  lines.forEach(l => {
    const id = (l.text.match(/\bclick-[a-e]-[\w-]+/) || [])[0];
    if (!cur || (id && id !== cur.id)) { cur = {id, lines:[], end:null}; out.push(cur); }
    if (!cur.id && id) cur.id = id;
    cur.lines.push(l);
    const m = l.text.match(/^=== axis [A-E]: (click-[\w-]+): (.*)$/);
    if (m && m[1] === cur.id) cur.end = m[1] + '|' + m[2];
  });
  return out;
}
/* "All": task B first, with its whole real story (it fails, the factory fixes itself, it passes); then
   A, C, D and E quickly, each with only the run that shipped. One task: its whole story. */
const FIRST = 'B';
function script() {
  queue = [];
  const seen = new Set();
  const order = sel === 'all' ? [FIRST, ...LETTERS.filter(T => T !== FIRST)] : [sel];
  order.forEach(T => {
    const quick = sel === 'all' && T !== FIRST;
    D.replay.segments.forEach(sg => {
      const ls = sg.lines.filter(l => l.axis === T);
      // early single-task logs (task B) have no "=== axis" outcome lines: each of those segments is one attempt
      const old = !ls.some(l => /^=== axis /.test(l.text));
      const keep = attempts(ls).map(a => old ? {...a, end:sg.label + '|' + a.id} : a)
        .filter(a => a.end && !seen.has(a.end) && (!quick || /\|shipped$/.test(a.end)));
      if (!keep.length) return;
      keep.forEach(a => seen.add(a.end));
      if (!quick) queue.push({seg:sg});
      keep.forEach(a => a.lines.map(l => { const b = quick && l.text.match(/trying backup seed (click-[\w-]+)/); return b ? {...l, text:`=== axis ${T}: ${b[1]}`} : l; }).forEach(push));
    });
  });
}
function applyItem(it) {
  if (it.seg) {
    const fx = FIX_OF(it.seg.label);
    if (!fx.length) return null;
    arrowAt = null; cur = null;
    say('The factory improved itself, then runs again', fx.map(f => f.title).join(' · ') + '.', 'fix',
      fx.map(f => H(`${esc(f.id)}: ${esc(f.title)}`, KV([['Found by', esc(f.trigger)], ['Problem', esc(f.problem)], ['Fix', esc(f.fix)], ['Result', esc(f.effect)]]))).join(''));
    return 'stop';
  }
  if (it.kind === 'diversity') {
    const L = it.line, T = ((L.text.match(/\bclick-([a-e])-/) || [])[1] || '').toUpperCase() || L.axis;
    if (!S[T] || (sel !== 'all' && T !== sel) || !S[T].expanded) return null;
    return apply(L, 'diversity');
  }
  return apply(it.line);
}
async function nextItem(my) {
  while (!queue.length) {
    if (!streaming) return null;
    await new Promise(r => waiter = r); waiter = null;
    if (my !== token) return null;
  }
  return queue.shift();
}
async function advance() {
  if (busy || ended) return;
  if (!started) { started = true; slist.innerHTML = ''; if (mode === 'live') startLive(); }
  busy = true; const my = token; nextBtn.disabled = true; arrowAt = null; draw(); logBuf = [];
  for (;;) {
    const it = await nextItem(my);
    if (my !== token) return;
    if (!it) { finishAll(); break; }
    said = null;
    if (it.line && it.kind !== 'diversity') logBuf.push((it.line.ts ? it.line.ts + '  ' : '') + it.line.text);
    const r = applyItem(it);
    if (r === 'start') { if (!instant) { addCard(said, true); draw(); } await sleep(700); if (my !== token) return; }
    if (r === 'stop') { stepCount++; stepNo.textContent = `Step ${stepCount}`; addCard(said); break; }
  }
  busy = false; nextBtn.disabled = false; backBtn.disabled = mode === 'live' || stepCount === 0; draw();
  if (auto && !ended) { await sleep(1600); if (my === token && auto) advance(); }
}
function finishAll() {
  ended = true; auto = false; autoBtn.textContent = '▶ Auto'; arrowAt = null;
  nextBtn.textContent = 'Start again'; nextBtn.disabled = false; nextBtn.onclick = () => resetAll();
  const n = scope().length; logBuf = []; cur = null;
  stepCount++; stepNo.textContent = 'Finished';
  addCard({big:`${ST.ship} of ${n} task${n > 1 ? 's' : ''} ready ✓`, small:`${ST.rep} automatic fix${ST.rep === 1 ? '' : 'es'} along the way${ST.fb ? ` · ${ST.fb} backup idea${ST.fb > 1 ? 's' : ''} used` : ''}. Every number comes from the real run.`, tone:'good'});
}
function resetAll() {
  token++; busy = false; auto = false; started = false; ended = false; queue = []; arrowAt = null;
  if (es) { es.close(); es = null; } streaming = false; if (waiter) waiter();
  cur = null; stepCount = 0; Object.keys(ST).forEach(k => ST[k] = 0);
  Object.keys(nodes).forEach(id => setState(id, 'wait'));
  LETTERS.forEach(T => { resetTask(T); S[T] = freshTask(); const a = AX[T], t = nodes[T + '.task']; t.title.textContent = short(a.attempts[0].title, 22); t.sub.textContent = a.kind; t.q.dataset.tip = taskTip(T, a.attempts[0].task_id); });
  E.forEach(e => e.el.classList.remove('on')); [...gP.querySelectorAll('.particle')].forEach(p => p.remove());
  count(); relayout(true);
  if (mode === 'replay') script();
  nextBtn.textContent = 'Next →'; nextBtn.disabled = false; nextBtn.onclick = advance; autoBtn.textContent = '▶ Auto'; backBtn.disabled = true;
  stepNo.textContent = 'Steps';
  const what = sel === 'all' ? 'all 5 tasks' : `task ${sel}`;
  emptyList(mode === 'live' ? `Build ${what} live` : fd ? 'Failure demo: how the factory fixes itself' : `Watch how ${what === 'all 5 tasks' ? 'the 5 tasks were' : what + ' was'} built`,
    mode === 'live' ? 'Runs the factory again now, from saved AI answers (no new AI calls). About 10 minutes per task.'
      : fd ? 'Task E failed in both ways: its code failed (the solution was redone), then its tests failed (the tests were redone). Press Next → to follow it.'
      : 'Press Next → to go one step at a time, or Auto to let it play.');
  arrowAt = 'root'; draw();
}
async function jumpTo(n) {
  resetAll(); if (!n) return;
  instant = true;
  for (let i = 0; i < n && !ended; i++) await advance();
  instant = false; relayout(true); const lc = slist.querySelector('.card.last'); if (lc) showCard(lc, true); else toBottom(true);
}
function goBack() { if (mode === 'live' || busy || stepCount < 1) return; jumpTo(ended ? stepCount - 1 : stepCount - 1); }

/* ------------------------------------------------------------------ live */
let LIVE = false;
fetch('api/ping', {cache:'no-store'}).then(r => r.ok ? r.json() : null).then(j => { if (j && j.live) { LIVE = true; $('modeSeg').hidden = false; } }).catch(() => {});
function startLive() {
  const which = sel === 'all' ? 'all' : sel;
  streaming = true; queue = [];
  addCard({big:'Starting the factory…', small:'Getting the test machine ready. This can take a minute.'}, true);
  es = new EventSource(`api/run?action=pipeline&task=${encodeURIComponent(which)}`);
  es.onmessage = ev => {
    const m = JSON.parse(ev.data);
    if (m.line !== undefined) { const r = m.line.match(/^\[(\d\d:\d\d:\d\d)\] (.*)$/); if (r) { push({ts:r[1], text:r[2]}); if (waiter) waiter(); } }
    if (m.done) { es.close(); es = null; streaming = false; if (waiter) waiter(); }
  };
  es.onerror = () => { if (es) { es.close(); es = null; } streaming = false; if (waiter) waiter(); };
}

/* ------------------------------------------------------------------ controls */
let fd = false;
$('taskSeg').innerHTML = `<button data-t="all" class="on">All</button>` + LETTERS.map(T => `<button data-t="${T}" data-tip="${esc(AX[T].title)}">${T}</button>`).join('') +
  `<button data-t="E" data-fd="1" class="fd" data-tip="Follow task E: its code failed, then its tests failed, and the factory fixed both on its own.">⚠ Failure demo</button>`;
$('taskSeg').addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return;
  sel = b.dataset.t; fd = !!b.dataset.fd; document.querySelectorAll('#taskSeg button').forEach(x => x.classList.toggle('on', x === b));
  resetAll();
});
autoBtn.onclick = () => { if (ended) return; auto = !auto; autoBtn.textContent = auto ? '❚❚ Pause' : '▶ Auto'; if (auto) advance(); };
$('resetBtn').onclick = resetAll;
backBtn.onclick = goBack;
arrow.addEventListener('click', () => advance());
const mR = $('mReplay'), mL = $('mLive');
function setMode(m) { mode = m; mR.classList.toggle('on', m === 'replay'); mL.classList.toggle('on', m === 'live'); resetAll(); }
mR.onclick = () => setMode('replay'); mL.onclick = () => setMode('live');
const tip = $('tip');
document.addEventListener('mousemove', e => {
  const t = e.target.closest && e.target.closest('[data-tip]'), s = t && t.dataset.tip;
  if (!s) { tip.style.opacity = 0; return; }
  tip.textContent = s;
  const x = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 10), y = e.clientY + 18 + tip.offsetHeight > innerHeight ? e.clientY - tip.offsetHeight - 12 : e.clientY + 18;
  tip.style.left = x + 'px'; tip.style.top = y + 'px'; tip.style.opacity = 1;
});
document.addEventListener('keydown', e => {
  if (['INPUT', 'TEXTAREA'].includes(e.target.tagName)) return;
  if (e.code === 'Space' && e.target.tagName === 'SUMMARY') return;
  if (e.code === 'ArrowRight' || e.code === 'Space') { e.preventDefault(); if (ended) resetAll(); else advance(); }
  if (e.code === 'ArrowLeft') { e.preventDefault(); goBack(); }
});

resetAll();
/* URL options (for screenshots): ?task=B  ?fail  ?steps=12 (jump ahead that many steps)  ?end  ?open (open the last details)  ?live */
const Q = new URLSearchParams(location.search);
if (Q.has('live')) setMode('live');
if (Q.has('fail')) document.querySelector('#taskSeg [data-fd]').click();
else if (Q.get('task') && AX[Q.get('task')]) document.querySelector(`#taskSeg [data-t="${Q.get('task')}"]`).click();
(async () => {
  const n = Q.has('end') ? 1e6 : +Q.get('steps') || 0;
  if (n) await jumpTo(n);
  if (Q.has('open')) { const dd = [...slist.querySelectorAll('details.cd')].pop(); if (dd) { dd.open = true; toBottom(true); } }
})();
})();
