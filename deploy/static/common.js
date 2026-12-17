/* Crucible Live: shared helpers for the Story and Engineer views.
   - loadData(): /api/data, falling back to the bundled snapshot (works offline / from file://)
   - glossary tooltips for any element with data-g="<term>"
   - md() / diff() / py() renderers (ported from the Engineer view)
   - LiveRun: runs one official Harbor job via /api/run; falls back to a recorded real run */
"use strict";
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const pct = x => (x === null || x === undefined) ? "–" : `${Math.round(x * 100)}%`;
const MODEL_NAMES = { "claude-sonnet-5-5": "Claude Sonnet 5.5", "claude-haiku-5-5": "Claude Haiku 5.5", "claude-opus-5-5": "Claude Opus 5.5" };
const modelName = m => MODEL_NAMES[m] || m;

function loadScript(src) {
  return new Promise((ok, bad) => { const s = document.createElement("script"); s.src = src; s.onload = ok; s.onerror = bad; document.head.appendChild(s); });
}
function staticBase() { return location.protocol === "file:" ? "" : "/static/"; }

async function loadData() {
  if (location.protocol !== "file:") {
    try {
      const r = await fetch("/api/data", { cache: "no-cache" });
      if (r.ok) { const d = await r.json(); d._source = "live"; return d; }
    } catch (e) { /* fall through to snapshot */ }
  }
  if (!window.CRUCIBLE_SNAPSHOT) await loadScript(staticBase() + "data.snapshot.js");
  const d = window.CRUCIBLE_SNAPSHOT; d._source = "snapshot"; return d;
}

/* ---------- renderers ---------- */
function md(src) {
  const lines = String(src || "").replace(/\r/g, "").split("\n"); let out = "", inCode = false, list = null, buf = [];
  const inline = s => esc(s).replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>");
  const flush = () => { if (list) { out += `</${list}>`; list = null } };
  for (const l of lines) {
    if (l.startsWith("```")) { if (inCode) { out += `<pre><code>${esc(buf.join("\n"))}</code></pre>`; buf = []; inCode = false } else { flush(); inCode = true } continue }
    if (inCode) { buf.push(l); continue }
    let m;
    if (m = l.match(/^(#{1,3})\s+(.*)/)) { flush(); const h = Math.min(6, m[1].length + 2); out += `<h${h}>${inline(m[2])}</h${h}>` }
    else if (m = l.match(/^\s*[-*]\s+(.*)/)) { if (list !== "ul") { flush(); out += "<ul>"; list = "ul" } out += `<li>${inline(m[1])}</li>` }
    else if (m = l.match(/^\s*\d+\.\s+(.*)/)) { if (list !== "ol") { flush(); out += "<ol>"; list = "ol" } out += `<li>${inline(m[1])}</li>` }
    else if (l.trim() === "") { flush() }
    else { flush(); out += `<p>${inline(l)}</p>` }
  }
  flush(); return `<div class="md">${out}</div>`;
}
function diff(src) {
  return `<pre class="code">${String(src || "").replace(/\r/g, "").split("\n").map(l => {
    const c = l.startsWith("+++") || l.startsWith("---") || l.startsWith("diff ") ? "file" : l.startsWith("@@") ? "hunk" : l.startsWith("+") ? "add" : l.startsWith("-") ? "del" : "";
    return `<span class="l ${c}">${esc(l) || " "}</span>`
  }).join("")}</pre>`;
}
function py(src) {
  const kw = /\b(def|class|import|from|return|assert|with|as|for|in|if|else|elif|raise|try|except|lambda|None|True|False|not|and|or|is|pass|yield)\b/g;
  return `<pre class="code">${String(src || "").replace(/\r/g, "").split("\n").map(l => {
    let h = esc(l);
    if (/^\s*#/.test(l)) h = `<span class="com">${h}</span>`;
    else h = h.replace(/(&quot;.*?&quot;|'[^']*')/g, '<span class="str">$1</span>').replace(kw, '<span class="kw">$1</span>').replace(/\b(test_req\d+\w*)/g, '<span class="fn">$1</span>');
    return `<span class="l">${h || " "}</span>`
  }).join("")}</pre>`;
}
function patchFiles(patch) {
  return [...new Set((String(patch || "").match(/^\+\+\+ b\/(.+)$/gm) || []).map(x => x.slice(6)))];
}
function reqChips(testName) {
  return (testName.match(/req(\d+)/g) || []).map(r => `<span class="req">REQ-${r.slice(3)}</span>`).join("");
}

/* ---------- glossary tooltips ---------- */
function initGlossary(glossary) {
  const tip = document.createElement("div"); tip.className = "gtip"; tip.setAttribute("role", "tooltip"); tip.id = "gtip";
  document.body.appendChild(tip);
  let cur = null;
  const show = el => {
    const term = el.dataset.g, text = glossary[term]; if (!text) return;
    cur = el; tip.innerHTML = `<b>${esc(term)}</b>${esc(text)}`; tip.classList.add("on");
    const r = el.getBoundingClientRect(), w = Math.min(340, window.innerWidth - 24);
    tip.style.width = w + "px";
    let x = r.left + r.width / 2 - w / 2; x = Math.max(12, Math.min(x, window.innerWidth - w - 12));
    const below = r.bottom + 10, h = tip.offsetHeight;
    const y = (below + h > window.innerHeight - 8) ? r.top - h - 10 : below;
    tip.style.left = x + "px"; tip.style.top = y + "px"; el.setAttribute("aria-describedby", "gtip");
  };
  const hide = () => { tip.classList.remove("on"); if (cur) cur.removeAttribute("aria-describedby"); cur = null };
  const prep = el => { if (!el.hasAttribute("tabindex")) el.setAttribute("tabindex", "0"); el.classList.add("g") };
  $$("[data-g]").forEach(prep);
  document.addEventListener("mouseover", e => { const el = e.target.closest("[data-g]"); if (el) { prep(el); show(el) } });
  document.addEventListener("mouseout", e => { if (e.target.closest("[data-g]")) hide() });
  document.addEventListener("focusin", e => { const el = e.target.closest("[data-g]"); if (el) show(el) });
  document.addEventListener("focusout", e => { if (e.target.closest("[data-g]")) hide() });
  document.addEventListener("click", e => { const el = e.target.closest("[data-g]"); if (el) { cur === el ? hide() : show(el) } else hide() });
  window.addEventListener("scroll", hide, { passive: true });
}

/* ---------- live runner client ---------- */
class LiveRun {
  /* kind: nop|oracle|decoy ; task: id ; ref: decoy index ; hooks: {onLine, onStatus, onDone} */
  constructor(kind, task, ref, hooks) { Object.assign(this, { kind, task, ref, hooks, next: 0, timer: null, stopped: false }) }
  key() { return `${this.kind}|${this.task}|${this.ref ?? ""}` }
  async start() {
    if (location.protocol !== "file:") {
      try {
        const r = await fetch("/api/run", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ kind: this.kind, task: this.task, ref: this.ref === null || this.ref === undefined ? null : String(this.ref) }) });
        const j = await r.json().catch(() => ({}));
        if (r.ok) { this.id = j.id; this.mode = "live"; this.poll(); return }
        if (r.status === 429) { this.hooks.onStatus?.({ status: "busy", message: j.detail || "The live marker is busy" }) }
      } catch (e) { /* fall back */ }
    }
    return this.replay();
  }
  async poll() {
    const tick = async () => {
      if (this.stopped) return;
      try {
        const r = await fetch(`/api/jobs/${this.id}?since=${this.next}`); if (!r.ok) throw new Error(r.status);
        const j = await r.json(); this.next = j.next;
        j.lines.forEach(l => this.hooks.onLine?.(l));
        this.hooks.onStatus?.({ status: j.status, elapsed: j.elapsed, position: j.position, mode: "live" });
        if (j.status === "done" || j.status === "error") {
          const rw = (j.result || {}).reward;
          if (j.status === "error" || rw === null || rw === undefined) {   // marker crashed: show a recorded real run instead
            this.hooks.onStatus?.({ status: "fallback", message: (j.result || {}).exception || "the live marker hit an error" });
            return this.replay();
          }
          this.hooks.onDone?.({ ...(j.result || {}), status: j.status, elapsed: j.elapsed, mode: "live" }); return
        }
      } catch (e) { /* transient: keep polling */ }
      this.timer = setTimeout(tick, 1000);
    };
    tick();
  }
  async replay() {
    if (!window.CRUCIBLE_RECORDED) { try { await loadScript(staticBase() + "recorded.js") } catch (e) { window.CRUCIBLE_RECORDED = {} } }
    const rec = (window.CRUCIBLE_RECORDED || {})[this.key()];
    if (!rec) { this.hooks.onDone?.({ status: "unavailable", mode: "none" }); return }
    this.mode = "recorded";
    const lines = rec.lines || [], total = lines.length, dur = 9000; let i = 0; const t0 = Date.now();
    const step = () => {
      if (this.stopped) return;
      const target = Math.min(total, Math.ceil(total * (Date.now() - t0) / dur));
      while (i < target) this.hooks.onLine?.(lines[i++]);
      const shown = Math.round((rec.elapsed || 60) * Math.min(1, (Date.now() - t0) / dur));
      this.hooks.onStatus?.({ status: "running", elapsed: shown, mode: "recorded" });
      if (i >= total) { this.hooks.onDone?.({ ...(rec.result || {}), status: "done", elapsed: rec.elapsed, mode: "recorded", recorded_at: rec.recorded_at }); return }
      this.timer = setTimeout(step, 120);
    };
    step();
  }
  stop() { this.stopped = true; clearTimeout(this.timer) }
}

/* ---------- presenter mode ---------- */
function initPresenter() {
  const slides = () => $$("[data-slide]");
  const ind = document.createElement("div"); ind.className = "pind"; document.body.appendChild(ind);
  const curIdx = () => { const ys = slides().map(s => Math.abs(s.getBoundingClientRect().top - 70)); return ys.indexOf(Math.min(...ys)) };
  const go = d => { const s = slides(); const i = Math.max(0, Math.min(s.length - 1, curIdx() + d)); s[i].scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" }); setTimeout(upd, 450) };
  const upd = () => { if (document.body.classList.contains("present")) ind.textContent = `${curIdx() + 1} / ${slides().length} · ← → to move · P to exit` };
  const toggle = on => { document.body.classList.toggle("present", on); upd(); const u = new URL(location); on ? u.searchParams.set("present", "1") : u.searchParams.delete("present"); history.replaceState(null, "", u) };
  if (new URLSearchParams(location.search).get("present") === "1") toggle(true);
  document.addEventListener("keydown", e => {
    if (e.target.closest("input,select,textarea") || e.metaKey || e.ctrlKey || e.altKey) return;
    if (e.key === "p" || e.key === "P") { toggle(!document.body.classList.contains("present")); return }
    if (!document.body.classList.contains("present")) return;
    if (["ArrowRight", "PageDown", " "].includes(e.key)) { e.preventDefault(); go(1) }
    if (["ArrowLeft", "PageUp"].includes(e.key)) { e.preventDefault(); go(-1) }
  });
  window.addEventListener("scroll", () => requestAnimationFrame(upd), { passive: true });
  return { toggle };
}
