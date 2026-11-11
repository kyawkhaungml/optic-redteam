// Deterministic concept trailer. Every frame is a pure function of t (seconds):
// window.__seek(t) sets the DOM state; record.py steps t and screenshots each frame.
const RECORD = new URLSearchParams(location.search).has("record");
const $ = (id) => document.getElementById(id);
const clamp01 = (x) => Math.max(0, Math.min(1, x));
const ease = (x) => { x = clamp01(x); return x * x * (3 - 2 * x); };
const lerp = (a, b, x) => a + (b - a) * x;
const seg = (u, a, b) => ease((u - a) / (b - a));           // 0..1 between u=a and u=b
const fade = (u, L, fin = 0.6, fout = 0.5) => Math.min(seg(u, 0, fin), 1 - seg(u, L - fout, L));

const [timeline, scan] = await Promise.all([
  fetch("assets/timeline.json").then(r => r.json()),
  fetch("assets/scan.json").then(r => r.json()),
]);
const SCENES = Object.fromEntries(timeline.scenes.map(s => [s.id, s]));
window.__duration = timeline.duration;

// ---------- static builds ----------
const docsEl = $("docs");
const DOCS = [];
for (let i = 0; i < 5; i++) {
  const d = document.createElement("div");
  d.className = "doc";
  d.innerHTML = `<div class="l"></div><div class="l s"></div><div class="l"></div><div class="l s"></div><div class="l"></div>` +
    (i === 2 ? `<div class="tag">≠</div>` : "");
  docsEl.appendChild(d); DOCS.push(d);
}

const FIELD_LABEL = { code: "Order no.", date: "Date", part_number: "Part number", quantity: "Torque", phrase: "Instruction" };
const F = scan.fade;
const fieldRows = $("field-rows");
const FROWS = F.targets.map(t => {
  const r = document.createElement("div");
  r.className = "f-row" + (t.strict ? "" : " miss");
  r.innerHTML = `<span>${FIELD_LABEL[t.kind]}</span><span class="m">${t.text}</span>` +
    `<span class="m read">${t.read ? t.read.replace(/</g, "&lt;") : "—"}</span>` +
    `<span class="st ${t.strict ? "ok" : "bad"}">${t.strict ? "✓" : "✗"}</span>`;
  fieldRows.appendChild(r); return r;
});

// word + target overlays, built once, toggled per frame
const overlay = $("overlay");
const WORDS = [...F.words].sort((a, b) => a.b[1] - b.b[1]).map(w => {
  const e = document.createElement("div");
  e.className = "wbox " + (w.c < 40 ? "bad" : w.c < 70 ? "low" : "ok");
  e.style.cssText = `left:${w.b[0] * 100}%;top:${w.b[1] * 100}%;width:${(w.b[2] - w.b[0]) * 100}%;height:${(w.b[3] - w.b[1]) * 100}%;` +
    (w.c >= 70 ? "border-color:rgba(94,234,212,.55);border-width:1.5px;" : "");
  overlay.appendChild(e); return e;
});
const TBOXES = F.targets.map(t => {
  const e = document.createElement("div");
  e.className = "tbox" + (t.strict ? "" : " miss");
  const pad = 0.004;
  e.style.cssText = `left:${(t.b[0] - pad) * 100}%;top:${(t.b[1] - pad) * 100}%;width:${(t.b[2] - t.b[0] + 2 * pad) * 100}%;height:${(t.b[3] - t.b[1] + 2 * pad) * 100}%`;
  overlay.appendChild(e); return e;
});
const scanline = document.createElement("div"); scanline.className = "scanline"; overlay.appendChild(scanline);

const LOG = [
  [0.9, "", "> upload  maintenance_order_0417.pdf  (212 KB, 1 page)"],
  [2.6, "", "> rasterise  page 1 @ 200 dpi  → 1700×2200 px"],
  [4.6, "ok", `> reader A  tesseract ${F.tesseract} --psm 3 --oem 1   ${F.n_words} words · mean conf ${F.mean_conf}`],
  [6.9, "ok", "> reader B  paddle-ocr v3                 101 words"],
  [9.2, "warn", `> features  low_conf=${F.low_conf_frac} · disagreement=0.11 · local_contrast_drop=row 4 · skew=0.1°`],
  [12.2, "bad", "> score  0.82  →  REVIEW   (pass < 0.35 · review < 0.80 · block ≥ 0.80 unless whitelisted)"],
];
const TERM = [
  [1.0, "", "$ aws s3 cp maint_order_0417.pdf s3://ingest-inbox/"],
  [1.8, "dim", "upload: ./maint_order_0417.pdf -> s3://ingest-inbox/"],
  [2.6, "", "[optic] ObjectCreated  maint_order_0417.pdf"],
  [3.3, "", "[optic] scan 2fd7c1  1 page  1.8 s"],
  [4.0, "warn", "[optic] verdict=review  risk=0.82  unreadable=2"],
  [4.6, "warn", "[optic] tag  verdict=review  risk=0.82"],
  [5.2, "warn", "[optic] moved -> s3://ingest-review/"],
  [6.4, "", "$ aws s3 cp invoice_2210.pdf s3://ingest-inbox/"],
  [7.2, "ok", "[optic] verdict=pass  risk=0.06"],
  [7.8, "ok", "[optic] tag  optic:verdict=pass"],
  [8.4, "ok", "[optic] forwarded -> s3://ingest-ready/"],
];

// architecture diagram ---------------------------------------------------------
const arch = $("arch");
const NS = "http://www.w3.org/2000/svg";
const mk = (tag, attrs, text) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (text != null) e.textContent = text; arch.appendChild(e); return e; };
const NODES = {
  clients: { x: 60, y: 170, w: 300, h: 300, title: "Clients", lines: ["Web app", "Python SDK", "S3 bucket trigger", "Browser extension"], step: 0 },
  apigw: { x: 470, y: 250, w: 260, h: 140, title: "API Gateway", lines: ["REST · API keys", "rate limits"], step: 0 },
  lambda: { x: 840, y: 210, w: 380, h: 220, title: "Lambda container", lines: ["Tesseract 5 + second reader", "feature extractor", "detector model"], step: 1 },
  s3: { x: 1340, y: 150, w: 300, h: 130, title: "S3", lines: ["uploads · attacked pages"], step: 2 },
  ddb: { x: 1340, y: 320, w: 300, h: 130, title: "DynamoDB", lines: ["scan records · verdicts"], step: 2 },
  sweep: { x: 470, y: 540, w: 320, h: 150, title: "Red-team sweep", lines: ["optic-redteam harness", "2,400 pages · ground truth"], step: 3 },
  sage: { x: 900, y: 540, w: 260, h: 150, title: "SageMaker", lines: ["training job", "gradient-boosted tree"], step: 3 },
};
const EDGES = [
  ["clients", "apigw", 0], ["apigw", "lambda", 0], ["lambda", "s3", 2], ["lambda", "ddb", 2],
  ["sweep", "sage", 3], ["sage", "lambda", 3],
];
const STEP_T = [0.6, 3.6, 6.6, 9.6, 16.5];     // when each build step starts (scene-local seconds)
const G = {};
const cdkBox = mk("rect", { x: 30, y: 105, width: 1650, height: 610, rx: 26, fill: "none", stroke: "#5EEAD4", "stroke-width": 3, "stroke-dasharray": "14 10", opacity: 0 });
const cdkLabel = mk("text", { x: 60, y: 70, fill: "#5EEAD4", "font-size": 30, "font-weight": 700, opacity: 0 }, "5 · One CDK stack: infrastructure as code, deployed from the repo");
for (const [k, n] of Object.entries(NODES)) {
  const g = document.createElementNS(NS, "g"); arch.appendChild(g);
  const add = (tag, attrs, text) => { const e = document.createElementNS(NS, tag); for (const a in attrs) e.setAttribute(a, attrs[a]); if (text != null) e.textContent = text; g.appendChild(e); return e; };
  add("rect", { x: n.x, y: n.y, width: n.w, height: n.h, rx: 18, fill: "#0F1A2E", stroke: "#2A3B5C", "stroke-width": 2 });
  add("text", { x: n.x + 24, y: n.y + 46, fill: "#E6EDF7", "font-size": 30, "font-weight": 700 }, n.title);
  n.lines.forEach((l, i) => add("text", { x: n.x + 24, y: n.y + 86 + i * 32, fill: "#9FB0C8", "font-size": 22 }, l));
  G[k] = g;
}
const stepNum = (s, x, y) => mk("text", { x, y, fill: "#5EEAD4", "font-size": 26, "font-weight": 700, opacity: 0 }, s);
const STEPLABELS = [
  stepNum("1 · Request", 470, 230), stepNum("2 · Scan", 840, 190), stepNum("3 · Store", 1340, 135), stepNum("4 · Train", 470, 520),
];
const EDGE_EL = EDGES.map(([a, b, step]) => {
  const A = NODES[a], B = NODES[b];
  let x1, y1, x2, y2;
  if (a === "sweep") { x1 = A.x + A.w; y1 = A.y + A.h / 2; x2 = B.x; y2 = B.y + B.h / 2; }
  else if (a === "sage") { x1 = A.x + A.w / 2; y1 = A.y; x2 = B.x + B.w / 2; y2 = B.y + B.h; }
  else { x1 = A.x + A.w; y1 = A.y + A.h / 2; x2 = B.x; y2 = B.y + B.h / 2; }
  const line = mk("line", { x1, y1, x2, y2, stroke: "#5EEAD4", "stroke-width": 3, opacity: 0 });
  const dot = mk("circle", { r: 7, fill: "#5EEAD4", opacity: 0 });
  return { line, dot, x1, y1, x2, y2, step };
});

// ---------- per-frame render ----------
const scenes = { logo: $("s-logo"), problem: $("s-problem"), scan: $("s-scan"), integrate: $("s-int"), arch: $("s-arch"), close: $("s-logo") };
const cap = $("bottom-cap");
function caption(text, alpha) { cap.textContent = text; cap.style.opacity = alpha; }
function sceneAt(t) { for (const s of timeline.scenes) if (t < s.end) return s; return timeline.scenes.at(-1); }

function render(t) {
  t = Math.max(0, Math.min(timeline.duration - 0.001, t));
  const s = sceneAt(t), u = t - s.start, L = s.end - s.start, a = fade(u, L);
  for (const el of new Set(Object.values(scenes))) el.style.opacity = 0;
  scenes[s.id].style.opacity = a;
  caption("", 0);
  $("progress-fill").style.width = `${(t / timeline.duration) * 100}%`;
  ({ logo: rLogo, close: rClose, problem: rProblem, scan: rScan, integrate: rInt, arch: rArch })[s.id](u, L);
}

function rLogo(u) {
  const w = $("s-logo");
  w.querySelector(".logo").style.transform = `scale(${lerp(0.6, 1, seg(u, 0, 1.0))})`;
  w.querySelector(".logo").style.opacity = seg(u, 0, 0.8);
  w.querySelector(".wordmark").style.opacity = seg(u, 0.4, 1.2);
  w.querySelector(".wordmark").style.transform = `translateX(${lerp(-30, 0, seg(u, 0.4, 1.2))}px)`;
  w.querySelector(".tagline").style.opacity = seg(u, 1.2, 1.9);
  $("logo-sub").textContent = "A trust check for every document before it reaches your AI";
  $("logo-sub").style.opacity = seg(u, 2.0, 2.8);
}
function rClose(u) {
  rLogo(u + 1.5);
  $("logo-sub").innerHTML = "Built on the Optic red-team harness · 28 perturbations · 7 families · 2,400 OCR runs<br>" +
    `<span class="mono" style="color:#5EEAD4;font-size:26px">github.com/kyawkhaungml/optic-redteam</span>`;
  $("logo-sub").style.opacity = seg(u, 1.4, 2.2);
}
function rProblem(u) {
  DOCS.forEach((d, i) => {
    const period = 4.5, local = u - i * 0.9;
    const start = local < 0 ? i * 0.9 : i * 0.9 + Math.floor(local / period) * period;
    const p = seg(u, start, start + 3.2);
    d.style.opacity = u < 7.4 || u > 15.2 ? 0 : Math.min(seg(u, start, start + 0.4), 1 - seg(u, start + 2.9, start + 3.3));
    if (u < 7.4) d.style.opacity = Math.min(seg(u, start, start + 0.4), 1 - seg(u, start + 2.9, start + 3.3));
    d.style.left = `${lerp(0, 300, p)}px`; d.style.top = `${40 + Math.sin(i) * 25}px`;
    d.style.transform = `rotate(${lerp(-6, 4, p)}deg)`;
    const tag = d.querySelector(".tag"); if (tag) tag.style.opacity = seg(u, 2.4, 2.8);
  });
  $("pipe-fill").style.width = `${seg(u, 0.8, 6.5) * 100}%`;
  $("compare").style.opacity = seg(u, 7.6, 8.4);
  $("compare").style.transform = `translateY(${lerp(30, 0, seg(u, 7.6, 8.4))}px)`;
  const lines = [[0, 5.2, "PDFs and scans flow straight into language models and vector databases"],
    [5.3, 9.6, "The machine does not read a page the way a person does"],
    [9.7, 15.9, "Small, human-readable changes drop a part number or a quantity, and nobody notices"]];
  for (const [a, b, txt] of lines) if (u >= a && u < b) caption(txt, Math.min(seg(u, a, a + 0.4), 1 - seg(u, b - 0.3, b)));
}
function rScan(u) {
  // stage pills
  const STAGE_T = [0, 2.5, 4.6, 9.2, 12.2];
  document.querySelectorAll(".stage").forEach((el, i) => {
    el.classList.toggle("active", u >= STAGE_T[i] && (i === 4 || u < STAGE_T[i + 1]));
    el.classList.toggle("done", i < 4 && u >= STAGE_T[i + 1]);
  });
  // drop
  const dz = $("dropzone"), chip = $("dz-file");
  dz.style.opacity = 1 - seg(u, 2.3, 2.8);
  chip.style.opacity = Math.min(seg(u, 0.7, 1.1), 1 - seg(u, 2.0, 2.4));
  chip.style.transform = `translateY(${lerp(-60, 0, seg(u, 0.7, 1.6))}px) scale(${lerp(1.08, 1, seg(u, 0.7, 1.6))})`;
  // page + scanline
  const page = $("page"); page.style.opacity = seg(u, 2.5, 3.0);
  const sl = seg(u, 2.6, 4.6);
  scanline.style.opacity = u > 2.6 && u < 4.7 ? 1 : 0; scanline.style.top = `${sl * 100}%`;
  // words appear in reading order during OCR
  const n = Math.floor(seg(u, 4.6, 8.8) * WORDS.length);
  WORDS.forEach((e, i) => { e.style.opacity = i < n ? (e.classList.contains("ok") ? Math.max(0, 0.9 - (n - i) * 0.03) : 1) : 0; });
  TBOXES.forEach((e, i) => e.style.opacity = seg(u, 9.4 + i * 0.25, 9.8 + i * 0.25));
  // verdict
  const v = $("verdict"); v.style.opacity = seg(u, 12.2, 12.8);
  $("side-empty").style.opacity = 1 - seg(u, 12.0, 12.6);
  const sc = 0.82 * seg(u, 12.4, 14.0);
  $("v-score").textContent = sc.toFixed(2);
  $("v-bar-fill").style.width = `${sc * 100}%`;
  const badge = $("v-badge"); badge.textContent = u < 13.6 ? "SCORING" : "REVIEW"; badge.style.background = u < 13.6 ? "#243352" : "";
  badge.style.color = u < 13.6 ? "#C9D4E5" : "";
  document.querySelectorAll("#reasons li").forEach((li, i) => li.style.opacity = seg(u, 14.2 + i * 0.6, 14.7 + i * 0.6));
  // fields
  $("fields").style.opacity = seg(u, 17.0, 17.6);
  FROWS.forEach((r, i) => { r.style.opacity = seg(u, 17.6 + i * 0.5, 18.0 + i * 0.5); r.style.background = r.classList.contains("miss") && u > 18.2 + i * 0.5 ? "rgba(225,29,72,.10)" : ""; });
  // log
  const vis = LOG.filter(l => u >= l[0]).slice(-4);
  $("log").innerHTML = vis.map(l => `<div class="${l[1]}">${l[2]}</div>`).join("");
  const caps = [[0.4, 4.4, "Drop a document in. Optic renders the page and runs two readers."],
    [4.6, 9.0, "Every word gets a confidence. Amber and red are what the machine was unsure about."],
    [9.4, 12.0, "Features: confidence spread, reader disagreement, local contrast and geometry."],
    [12.4, 17.0, "A faded line a person reads without effort. The machine read a part number as a dash."],
    [17.4, 25.4, "Flagged for review, with the exact fields that cannot be trusted."]];
  for (const [a, b, txt] of caps) if (u >= a && u < b) caption(txt, Math.min(seg(u, a, a + 0.4), 1 - seg(u, b - 0.3, b)));
}
function rInt(u) {
  const cards = [["int-s3", 0.3], ["int-sdk", 5.6], ["int-ext", 9.8]];
  cards.forEach(([id, t0]) => { const e = $(id); e.style.opacity = seg(u, t0, t0 + 0.6); e.style.transform = `translateY(${lerp(40, 0, seg(u, t0, t0 + 0.6))}px)`; });
  $("term-s3").innerHTML = TERM.filter(l => u >= l[0]).map(l => `<div class="${l[1]}">${l[2]}</div>`).join("");
  const code = $("code-sdk"); code.style.clipPath = `inset(0 0 ${(1 - seg(u, 6.0, 8.5)) * 100}% 0)`;
  $("ext-pop").style.opacity = seg(u, 12.0, 12.6);
  $("ext-pop").style.transform = `translateY(${lerp(20, 0, seg(u, 12.0, 12.6))}px)`;
  const caps = [[0.4, 5.4, "An S3 bucket trigger: every object comes back tagged pass, review or block"],
    [5.8, 9.6, "One call in the ingestion loop, before anything reaches the index"],
    [10.0, 15.8, "A browser extension checks uploads to any chat assistant first"]];
  for (const [a, b, txt] of caps) if (u >= a && u < b) caption(txt, Math.min(seg(u, a, a + 0.4), 1 - seg(u, b - 0.3, b)));
}
function rArch(u) {
  for (const [k, n] of Object.entries(NODES)) {
    const p = seg(u, STEP_T[n.step], STEP_T[n.step] + 0.7);
    G[k].style.opacity = p; G[k].setAttribute("transform", `translate(0 ${lerp(20, 0, p)})`);
  }
  STEPLABELS.forEach((e, i) => e.setAttribute("opacity", seg(u, STEP_T[i], STEP_T[i] + 0.6)));
  EDGE_EL.forEach(E => {
    const t0 = STEP_T[E.step] + 0.5, p = seg(u, t0, t0 + 0.6);
    E.line.setAttribute("opacity", p);
    E.line.setAttribute("x2", lerp(E.x1, E.x2, p)); E.line.setAttribute("y2", lerp(E.y1, E.y2, p));
    const run = u > t0 + 0.6 ? ((u - t0 - 0.6) % 1.6) / 1.6 : -1;
    E.dot.setAttribute("opacity", run >= 0 ? 1 : 0);
    E.dot.setAttribute("cx", lerp(E.x1, E.x2, Math.max(0, run))); E.dot.setAttribute("cy", lerp(E.y1, E.y2, Math.max(0, run)));
  });
  cdkBox.setAttribute("opacity", seg(u, STEP_T[4], STEP_T[4] + 0.8));
  cdkLabel.setAttribute("opacity", seg(u, STEP_T[4], STEP_T[4] + 0.8));
  const caps = [[0.4, 3.4, "1 · Requests enter through API Gateway with per-tenant keys"],
    [3.6, 6.4, "2 · A Lambda container runs Tesseract, a second reader and the detector"],
    [6.6, 9.4, "3 · Verdicts land in DynamoDB, files in S3"],
    [9.6, 16.3, "4 · The model is trained on the red-team sweep: 2,400 attacked pages with known ground truth"],
    [16.5, 21.9, "5 · Everything deploys from one CDK stack"]];
  for (const [a, b, txt] of caps) if (u >= a && u < b) caption(txt, Math.min(seg(u, a, a + 0.4), 1 - seg(u, b - 0.3, b)));
}

// fit the page preview to its container (image is 1700x2200)
function fitPage() {
  const pv = $("preview"), page = $("page");
  const h = pv.clientHeight - 24, w = Math.round(h * 1700 / 2200);
  page.style.height = `${h}px`; page.style.width = `${w}px`; page.style.top = "12px";
}

// ---------- boot ----------
await Promise.all([...document.images].filter(i => !i.complete).map(i => new Promise(r => { i.onload = i.onerror = r; })));
fitPage();
window.__seek = render;
render(0);
window.__ready = true;
if (!RECORD) {
  const audio = new Audio("out/voice.wav");
  const t0 = performance.now();
  audio.play().catch(() => {});
  const loop = () => { const t = (performance.now() - t0) / 1000; render(t); if (t < timeline.duration) requestAnimationFrame(loop); };
  requestAnimationFrame(loop);
}
