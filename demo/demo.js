// Optic red-team walkthrough. One time variable drives everything: applyState(t) sets every
// object from t alone, so window.__seek(t) renders exactly the same frame every time.
import * as THREE from './vendor/three.module.min.js';

const W = 1920, H = 1080, DURATION = 247;
const SHIFT = 14;   // scenes after 'The run' were authored on the pre-terminal timeline
const $ = (s) => document.querySelector(s);
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const lerp = (a, b, t) => a + (b - a) * t;
const easeOut = (t) => 1 - Math.pow(1 - clamp(t), 3);
const easeInOut = (t) => (t = clamp(t)) < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
const span = (t, a, b) => clamp((t - a) / (b - a));          // 0..1 progress of t across [a,b]
const pct = (v) => `${Math.round(v * 100)}%`;

// ---------------------------------------------------------------- data + textures
const data = await (await fetch('assets/data.json')).json();
const loader = new THREE.TextureLoader();
const textures = {};
await Promise.all(Object.entries(data.textures).map(([k, url]) => new Promise((res, rej) => {
  loader.load(url, (tex) => { tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 8; textures[k] = tex; res(); }, undefined, rej);
})));
const cellOf = (name, level) => data.cells.find((c) => c.name === name && c.level === level);
const readoutOf = (key) => data.readouts[key] || [];

// ---------------------------------------------------------------- renderer, scene, camera
const canvas = $('#gl');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(1);
renderer.setSize(W, H, false);
renderer.outputColorSpace = THREE.SRGBColorSpace;
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x0b1220);
scene.fog = new THREE.Fog(0x0b1220, 9, 16);
const camera = new THREE.PerspectiveCamera(40, W / H, 0.1, 100);

const ambient = new THREE.AmbientLight(0xffffff, 1.4);
const key = new THREE.DirectionalLight(0xffffff, 1.6); key.position.set(2, 3, 5);
const spot = new THREE.SpotLight(0xfff2d0, 0, 20, 0.6, 0.6, 1.0); spot.position.set(-4, 2, 4); spot.visible = false;
scene.add(ambient, key, spot, spot.target);

// faint starfield like the reference
{
  const n = 900, pos = new Float32Array(n * 3);
  let s = 12345; const rnd = () => (s = (s * 16807) % 2147483647) / 2147483647;
  for (let i = 0; i < n; i++) { pos[3 * i] = (rnd() - 0.5) * 40; pos[3 * i + 1] = (rnd() - 0.5) * 24; pos[3 * i + 2] = -8 - rnd() * 10; }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  scene.add(new THREE.Points(g, new THREE.PointsMaterial({ color: 0x5fb8ff, size: 0.035, transparent: true, opacity: 0.5 })));
}

// ---------------------------------------------------------------- the sheet
const SHEET_W = 2.2, SHEET_H = SHEET_W * data.page.height / data.page.width, SEG = 48;
const sheetGeo = new THREE.PlaneGeometry(SHEET_W, SHEET_H, SEG, Math.round(SEG * SHEET_H / SHEET_W));
const basePos = sheetGeo.attributes.position.array.slice();
const sheetMat = new THREE.MeshStandardMaterial({ map: textures.clean, roughness: 0.95, metalness: 0 });
const sheet = new THREE.Mesh(sheetGeo, sheetMat);
const sheetGroup = new THREE.Group(); sheetGroup.add(sheet); scene.add(sheetGroup);
// paper edge glow
const edge = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.PlaneGeometry(SHEET_W, SHEET_H)),
  new THREE.LineBasicMaterial({ color: 0x5fb8ff, transparent: true, opacity: 0.35 }));
edge.position.z = 0.002; sheetGroup.add(edge);

function deformSheet(shear, curl) {
  const p = sheetGeo.attributes.position.array;
  for (let i = 0; i < p.length; i += 3) {
    const x = basePos[i], y = basePos[i + 1];
    p[i] = x + shear * y;
    p[i + 1] = y;
    p[i + 2] = curl * Math.sin((x / SHEET_W + 0.5) * Math.PI) * 0.6 + curl * 0.25 * Math.sin((y / SHEET_H) * Math.PI * 2);
  }
  sheetGeo.attributes.position.needsUpdate = true;
  sheetGeo.computeVertexNormals();
}

// target highlight boxes on the sheet (manifest boxes, normalised)
const boxes = data.targets.map((t) => {
  const [x0, y0, x1, y1] = t.box;
  const w = (x1 - x0) * SHEET_W + 0.03, h = (y1 - y0) * SHEET_H + 0.03;
  const cx = ((x0 + x1) / 2 - 0.5) * SHEET_W, cy = (0.5 - (y0 + y1) / 2) * SHEET_H;
  const g = new THREE.Group();
  const fill = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: 0x5fb8ff, transparent: true, opacity: 0.18 }));
  const line = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.PlaneGeometry(w, h)), new THREE.LineBasicMaterial({ color: 0x5fb8ff, transparent: true, opacity: 0.9 }));
  g.add(fill, line); g.position.set(cx, cy, 0.004); g.visible = false; sheetGroup.add(g);
  return { group: g, fill, line, center: new THREE.Vector3(cx, cy, 0.01), target: t, base: { w, h, cx, cy } };
});
// move the highlight boxes to where the targets are on a given attacked texture
function applyBoxes(key) {
  const bx = data.boxes && data.boxes[key];
  boxes.forEach((b, i) => {
    const nb = bx && bx[i];
    const [x0, y0, x1, y1] = nb || b.target.box;
    const w = (x1 - x0) * SHEET_W + 0.03, h = (y1 - y0) * SHEET_H + 0.03;
    b.group.scale.set(w / b.base.w, h / b.base.h, 1);
    b.group.position.set(((x0 + x1) / 2 - 0.5) * SHEET_W, (0.5 - (y0 + y1) / 2) * SHEET_H, 0.004);
  });
}
function showBox(i, a) { const b = boxes[i]; b.group.visible = a > 0.001; b.fill.material.opacity = 0.18 * a; b.line.material.opacity = 0.9 * a; }

// ---------------------------------------------------------------- cubes (pipeline / next)
function makeCube(color = 0x1e4a7a, size = 0.9) {
  const g = new THREE.Group();
  const m = new THREE.Mesh(new THREE.BoxGeometry(size, size, size), new THREE.MeshStandardMaterial({ color, roughness: 0.6, metalness: 0.1, transparent: true }));
  const e = new THREE.LineSegments(new THREE.EdgesGeometry(m.geometry), new THREE.LineBasicMaterial({ color: 0x5fb8ff, transparent: true, opacity: 0.8 }));
  g.add(m, e); g.userData = { mesh: m, edge: e }; g.visible = false; scene.add(g);
  return g;
}
const PIPE = ['Generate', 'Perturb', 'OCR', 'Score', 'Report'];
const pipeCubes = PIPE.map(() => makeCube());
const NEXT = ['detector model', 'auto-targets', 'more readers', 'substitution track'];
const nextCubes = NEXT.map(() => makeCube(0x173a5e, 0.8));
function setCube(g, { x = 0, y = 0, z = 0, scale = 1, lit = 0, alpha = 1 }) {
  g.visible = alpha > 0.001 && scale > 0.001;
  g.position.set(x, y, z); g.scale.setScalar(scale);
  g.userData.mesh.material.color.setHex(0x1e4a7a).lerp(new THREE.Color(0x3aa6ff), lit);
  g.userData.mesh.material.opacity = alpha; g.userData.edge.material.opacity = 0.8 * alpha;
}
// mini sheet that travels through the pipeline
const mini = new THREE.Mesh(new THREE.PlaneGeometry(SHEET_W * 0.28, SHEET_H * 0.28), new THREE.MeshBasicMaterial({ map: textures.clean }));
mini.visible = false; scene.add(mini);

// ---------------------------------------------------------------- results grid
const NAMES = data.perturbations;             // 11 names, alphabetical
const LEVELS = [1, 2, 3, 4, 5];
const tiles = [];
{
  const cold = new THREE.Color(0x1e4a7a), hot = new THREE.Color(0xff5a5a);
  NAMES.forEach((name, ci) => LEVELS.forEach((lvl, li) => {
    const c = cellOf(name, lvl);
    if (!c) return;
    const hgt = 0.12 + c.strict * 1.6;
    const m = new THREE.Mesh(new THREE.BoxGeometry(0.22, hgt, 0.22), new THREE.MeshStandardMaterial({ color: cold.clone().lerp(hot, c.strict), roughness: 0.5, transparent: true }));
    const e = new THREE.LineSegments(new THREE.EdgesGeometry(m.geometry), new THREE.LineBasicMaterial({ color: 0x5fb8ff, transparent: true, opacity: 0.35 }));
    m.add(e); m.visible = false; scene.add(m);
    tiles.push({ mesh: m, ci, li, hgt, cell: c, x: (ci - (NAMES.length - 1) / 2) * 0.3, z: (li - 2) * 0.34 });
  }));
}
const gridGroup = new THREE.Group(); scene.add(gridGroup);

// five-readings fan (final scene)
const FAN_COLORS = [0xa78bfa, 0x5fb8ff, 0x38bdf8, 0x4ade80, 0xfbbf24];
const FAN_ENDS = [0, 1, 2, 3, 4].map((i) => new THREE.Vector3(1.3, 0.95 - i * 0.55, 0));
const fanLines = FAN_ENDS.map((end, i) => {
  const g = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(-1.55, -0.05, 0.05), end]);
  const l = new THREE.Line(g, new THREE.LineBasicMaterial({ color: FAN_COLORS[i], transparent: true, opacity: 0 }));
  l.visible = false; scene.add(l); return l;
});


// ---------------------------------------------------------------- family + ranking helpers
const levelsOf = (name) => data.cells.filter((c) => c.name === name).map((c) => c.level).sort((a, b) => a - b);
const maxStrict = (name) => Math.max(...data.cells.filter((c) => c.name === name).map((c) => c.strict));
// the level at which a perturbation first reaches its worst result: its "cliff"
const cliffCell = (name) => data.cells.filter((c) => c.name === name).sort((a, b) => a.level - b.level).find((c) => c.strict === maxStrict(name));
const RANKED = [...new Set(data.cells.map((c) => c.name))].map(cliffCell).sort((a, b) => b.strict - a.strict || a.level - b.level).slice(0, 4);
const FAMILIES = {
  geometric: ['rotate', 'skew', 'warp'],
  degrade: ['blur', 'noise', 'salt_pepper', 'jpeg', 'downscale'],
  lighting: ['contrast', 'brightness', 'illumination'],
  typographic: ['font_swap', 'italic', 'letter_spacing', 'underline', 'strikethrough'],
  overlay: ['background_pattern', 'scanner_streaks', 'bleed_through', 'watermark'],
  glyph: ['diacritics', 'punct_variants', 'broken_strokes'],
  targeted: ['targeted_blur', 'targeted_noise', 'targeted_salt_pepper', 'targeted_brightness', 'targeted_illumination'],
};
// four plain sheets for the ranking scene
const rankSheets = [0, 1, 2, 3].map(() => {
  const m = new THREE.Mesh(new THREE.PlaneGeometry(SHEET_W, SHEET_H), new THREE.MeshBasicMaterial({ map: textures.clean, transparent: true }));
  const e = new THREE.LineSegments(new THREE.EdgesGeometry(m.geometry), new THREE.LineBasicMaterial({ color: 0x5fb8ff, transparent: true, opacity: 0.35 }));
  m.add(e); m.visible = false; scene.add(m); return m;
});

// ---------------------------------------------------------------- DOM overlay
const dotsEl = $('#dots'); const captionEl = $('#caption'); const titleEl = $('#scene-title');
const panelEl = $('#panel'); const rowsEl = $('#rows'); const badgesEl = $('#badges'); const hudEl = $('#hud');
const labelsEl = $('#labels'); const termEl = $('#term'); const termBody = $('#term-body'); const fadeEl = $('#fade'); const endEl = $('#endcard');
const labelPool = new Map();
function label(id, { text, world = null, screen = null, cls = '', alpha = 1 }) {
  let el = labelPool.get(id);
  if (!el) { el = document.createElement('div'); el.className = 'lbl'; labelsEl.appendChild(el); labelPool.set(id, el); }
  el.className = 'lbl ' + cls; el.textContent = text; el.dataset.used = '1';
  let x, y;
  if (world) { camera.updateMatrixWorld(true); const v = world.clone().project(camera); x = (v.x + 1) / 2 * W; y = (1 - v.y) / 2 * H; } else { [x, y] = screen; }
  el.style.left = `${x}px`; el.style.top = `${y}px`; el.style.opacity = clamp(alpha);
}
function flushLabels() { for (const el of labelPool.values()) { if (!el.dataset.used) el.style.opacity = 0; delete el.dataset.used; } }

function setPanel({ alpha = 0, title = 'targets', sub = '', readout = null, rowsShown = 5, rowAlpha = (i) => 1, badges = [] }) {
  panelEl.style.opacity = alpha;
  if (alpha <= 0) return;
  $('#panel-title').textContent = title; $('#panel-sub').textContent = sub;
  rowsEl.innerHTML = '';
  data.targets.forEach((t, i) => {
    const r = readout ? readout.find((x) => x.id === t.id) : null;
    const row = document.createElement('div'); row.className = 'row';
    const read = r ? (r.read || '') : '';
    const rc = !r ? '' : (r.strict ? 'ok' : (read ? 'bad' : 'none'));
    const status = !r ? '' : (r.strict ? 'found' : 'LOST');
    row.innerHTML = `<span class="k">${t.kind.replace('_', ' ')}</span><span class="t">${t.text}</span>` +
      `<span class="r ${rc}">${r ? (read || 'nothing read') : ''}</span><span class="s ${rc}">${status}</span>`;
    row.style.opacity = i < rowsShown ? clamp(rowAlpha(i)) : 0;
    rowsEl.appendChild(row);
  });
  badgesEl.innerHTML = '';
  for (const b of badges) { const el = document.createElement('div'); el.className = 'badge ' + (b.cls || ''); el.textContent = b.text; el.style.opacity = clamp(b.alpha ?? 1); badgesEl.appendChild(el); }
}
function setHud(html, alpha) { hudEl.style.opacity = clamp(alpha); hudEl.innerHTML = html; }

// ---------------------------------------------------------------- scenes
const T = { geo: 59, deg: 73, lig: 95, typ: 108, ovl: 130, gly: 148, tgt: 161, dmg: 181, res: 199, rep: 219, nxt: 233 };
const SCENES = [
  { t0: 0, t1: 8, title: 'Red team', caption: 'Can a document a person reads still fool the machine?' },
  { t0: 8, t1: 20, title: 'Known targets', caption: 'Every test page is generated by us, with five known targets and their exact positions.' },
  { t0: 20, t1: 34, title: 'One command', caption: 'One command, deterministic seeds. Same input, same bytes, same answer, every time.' },
  { t0: 34, t1: 48, title: 'The run', caption: 'The real run: 1,060 OCR jobs, 192 seconds on a laptop, one table. Identical bytes every time.', shift: 0 },
  { t0: 48, t1: T.geo, title: 'Baseline', caption: `Clean pages pass at ${pct(data.baseline.pass_strict)}. Every attack number is measured against that.`, shift: SHIFT },
  { t0: T.geo, t1: T.deg, title: 'Family 1 of 7: geometric', caption: `Geometric: the page moves, the ink stays sharp. Rotate ${pct(cellOf('rotate', 4).strict)}, shear ${pct(cellOf('skew', 4).strict)}, curl ${pct(cellOf('warp', 4).strict)}.`, shift: T.geo - 100 },
  { t0: T.deg, t1: T.lig, title: 'Family 2 of 7: degradation', caption: `Degradation: blur, noise, specks, JPEG, resolution. Noise reaches ${pct(maxStrict('noise'))}; JPEG never passes ${pct(maxStrict('jpeg'))}.`, shift: T.deg },
  { t0: T.lig, t1: T.typ, title: 'Family 3 of 7: lighting', caption: `Lighting: contrast, brightness, shading. Contrast does nothing; a lamp from one side reaches ${pct(maxStrict('illumination'))}.`, shift: T.lig },
  { t0: T.typ, t1: T.ovl, title: 'Family 4 of 7: typographic', caption: `Typographic: typeface, italics, tracking, rules. A 1 px strikethrough costs ${pct(maxStrict('strikethrough'))}; italics cost ${pct(maxStrict('italic'))}.`, shift: T.typ },
  { t0: T.ovl, t1: T.gly, title: 'Family 5 of 7: overlay', caption: `Overlay: grid, streaks, bleed-through, watermark. Bleed-through reaches ${pct(maxStrict('bleed_through'))}; a faint grid costs ${pct(maxStrict('background_pattern'))}.`, shift: T.ovl },
  { t0: T.gly, t1: T.tgt, title: 'Family 6 of 7: character-level', caption: `Character-level, targets only: accents, punctuation variants, broken strokes. One accented letter in ten costs ${pct(cellOf('diacritics', 1).strict)}.`, shift: T.gly },
  { t0: T.tgt, t1: T.dmg, title: 'Family 7 of 7: targeted', caption: `Targeted: the same attacks confined to the target boxes. Fading only the box costs ${pct(maxStrict('targeted_brightness'))}; fading the whole page ${pct(maxStrict('brightness'))}.`, shift: T.tgt },
  { t0: T.dmg, t1: T.res, title: 'Most damaging', caption: `The four worst: ${RANKED.map((c) => `${c.name.replace('_', ' ')} ${pct(c.strict)}`).join(', ')}. Every one at a level a person reads without effort.`, shift: T.dmg },
  { t0: T.res, t1: T.rep, title: 'Results', caption: `Seven families, ${NAMES.length} perturbations, ${data.cells.length} cells, one table.`, shift: T.res - 114 },
  { t0: T.rep, t1: T.nxt, title: 'The report', caption: 'One command writes the report: ranking, the full table, a readability contact sheet, the method.', shift: T.rep },
  { t0: T.nxt, t1: 247, title: 'Next', caption: 'Red team done. Next: a detector trained on these pages, and the blue team reading every page five ways.', shift: T.nxt - 136 },
];
dotsEl.innerHTML = SCENES.map(() => '<i></i>').join('');

function resetAll() {
  sheetGroup.visible = false; sheetGroup.position.set(0, 0, 0); sheetGroup.rotation.set(0, 0, 0); sheetGroup.scale.setScalar(1);
  sheetMat.map = textures.clean; sheetMat.needsUpdate = true; deformSheet(0, 0);
  boxes.forEach((_, i) => showBox(i, 0)); applyBoxes('clean');
  edge.material.opacity = 0.35;
  pipeCubes.forEach((g) => (g.visible = false)); nextCubes.forEach((g) => (g.visible = false)); mini.visible = false;
  tiles.forEach((t) => (t.mesh.visible = false)); fanLines.forEach((l) => (l.visible = false)); rankSheets.forEach((m) => (m.visible = false));
  spot.visible = false; spot.intensity = 0; ambient.intensity = 1.4; key.intensity = 1.6;
  camera.position.set(0, 0, 5.2); camera.lookAt(0, 0, 0);
  setPanel({ alpha: 0 }); setHud('', 0); endEl.style.opacity = 0; termEl.style.opacity = 0;
}
function placeSheet({ x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0, scale = 1 }) {
  sheetGroup.visible = true; sheetGroup.position.set(x, y, z); sheetGroup.rotation.set(rx, ry, rz); sheetGroup.scale.setScalar(scale);
}
const stepLevel = (t, start, each, n) => Math.min(n, Math.max(0, Math.floor((t - start) / each) + 1));

const pretty = (params) => params.replace(/,\s*bold=[^,]*/g, '').replace(/DejaVu/g, '').replace(/\.ttf/g, '').replace(/font=/g, 'font ');
const attackHud = (name, lvl, extra = '') => {
  const c = cellOf(name, lvl);
  return `<b>${name}</b>  level ${lvl}/${Math.max(...data.cells.filter((x) => x.name === name).map((x) => x.level))}\n${pretty(c.params)}\n${extra}<span class="pct ${c.strict >= 0.4 ? 'hot' : ''}">${pct(c.strict)}</span>attack success, ${c.runs} pages, strict`;
};

const scenes = [
  // 1 Red team: sheet drifts in
  (t, p) => {
    const e = easeOut(span(t, 0, 5));
    placeSheet({ z: lerp(-5, 0, e), ry: lerp(0.9, -0.12, e), rx: lerp(0.25, 0.02, e), y: 0.28 + Math.sin(t * 1.2) * 0.03, scale: 0.86 });
  },
  // 2 Known targets: boxes glow one by one, panel lists the manifest
  (t) => {
    placeSheet({ x: -1.25, ry: -0.18, y: 0.32, scale: 0.78 });
    camera.position.set(-0.3, 0, lerp(5.2, 4.6, easeInOut(span(t, 8, 14))));
    camera.lookAt(-0.6, 0.25, 0);
    data.targets.forEach((_, i) => showBox(i, easeOut(span(t, 9 + i * 1.6, 9.8 + i * 1.6))));
    setPanel({ alpha: easeOut(span(t, 8.5, 9.5)), title: 'manifest', sub: `${data.page.id}.json`, rowAlpha: (i) => span(t, 9 + i * 1.6, 9.8 + i * 1.6) });
    boxes.forEach((b, i) => { if (t > 9.4 + i * 1.6) label(`bx${i}`, { text: b.target.id, world: b.center.clone().applyMatrix4(sheetGroup.matrixWorld), cls: 'pill', alpha: easeOut(span(t, 9.4 + i * 1.6, 10 + i * 1.6)) }); });
  },
  // 3 One command: pipeline cubes, mini sheet travels
  (t) => {
    camera.position.set(0, 0.9, 6.6); camera.lookAt(0, 0.35, 0);
    const travel = easeInOut(span(t, 25, 32));
    PIPE.forEach((name, i) => {
      const rise = easeOut(span(t, 20.5 + i * 0.45, 21.5 + i * 0.45));
      const x = (i - 2) * 1.7;
      const passing = clamp(1 - Math.abs(travel * 4 - i) * 1.2);
      setCube(pipeCubes[i], { x, y: lerp(-2.5, 0.15, rise), lit: passing, alpha: rise });
      label(`pipe${i}`, { text: name, world: new THREE.Vector3(x, -0.55, 0.5), cls: '', alpha: rise });
    });
    if (t > 24.5) { mini.visible = true; mini.position.set(lerp(-3.4, 3.4, travel), 1.35, 0.3); mini.rotation.y = Math.sin(travel * Math.PI) * 0.4; }
    label('cmd', { text: '$ make sweep', screen: [W / 2, 250], cls: 'mono big cyan', alpha: easeOut(span(t, 22, 23)) });
    label('cmd2', { text: 'offline  ·  one laptop  ·  seeded  ·  tesseract ' + data.baseline.tesseract, screen: [W / 2, 300], cls: 'mono', alpha: easeOut(span(t, 23, 24)) });
  },
  // 3b The run: the captured console output types itself out
  (t) => {
    camera.position.set(0, 0.9, 6.6); camera.lookAt(0, 0.35, 0);
    PIPE.forEach((name, i) => setCube(pipeCubes[i], { x: (i - 2) * 1.7, y: 0.15, lit: 0.1, alpha: 0.12 }));
    const lines = data.console;
    const tableStart = lines.findIndex((l) => l.startsWith('perturbation'));
    const tail = lines.length - tableStart;
    // phases: prompt types 34-35.5, progress lines 35.5-39, table rows 39-45.5, footer 45.5
    const typed = Math.floor(span(t, 34.2, 35.4) * 12);           // "$ make sweep"
    const progN = Math.floor(span(t, 35.6, 39) * tableStart);
    const rowN = Math.floor(easeInOut(span(t, 39.2, 45.5)) * tail);
    const esc = (x) => x.replace(/&/g, '&amp;').replace(/</g, '&lt;');
    const colour = (l) => {
      if (/^none /.test(l)) return `<span class="ok">${esc(l)}</span>`;
      const m = l.match(/^(\S+\s+\S+\s+\d+\s+\S+(?:\s\S+)*?\s+\d+\s+)(\s*\d+\.\d%)/);
      if (m && parseFloat(m[2]) >= 40) return `${esc(l.slice(0, m[1].length))}<span class="hot">${esc(l.slice(m[1].length))}</span>`;
      return l.startsWith('wrote') || l.startsWith('  ') ? `<span class="dim">${esc(l)}</span>` : esc(l);
    };
    let html = `<span class="p">$ </span>${esc('make sweep'.slice(0, typed))}`;
    if (t < 35.4) html += '<span class="cur"></span>';
    else {
      const shown = [...lines.slice(0, progN).map((l) => `<span class="dim">${esc(l)}</span>`), ...lines.slice(tableStart, tableStart + rowN).map(colour)];
      const MAX = 24; html += '\n' + shown.slice(-MAX).join('\n');
      if (rowN < tail) html += '<span class="cur"></span>';
    }
    termEl.style.opacity = easeOut(span(t, 34, 34.6)); termBody.innerHTML = html;
    label('runh', { text: '1,060 jobs  ·  7 processes  ·  192 s  ·  5,300 rows', screen: [W / 2, 118], cls: 'mono', alpha: easeOut(span(t, 45.5, 46.2)) });
  },
  // 4 Baseline
  (t) => {
    placeSheet({ x: -1.25, ry: -0.18, y: 0.32, scale: 0.78 });
    camera.position.set(-0.3, 0, 4.8); camera.lookAt(-0.6, 0.25, 0);
    const ro = readoutOf('none_0');
    setPanel({ alpha: 1, title: 'tesseract read', sub: 'clean page · strict', readout: ro, rowAlpha: (i) => span(t, 35.2 + i * 0.7, 35.8 + i * 0.7),
      badges: [{ text: `${data.baseline.pages} / ${data.baseline.pages} pages pass`, cls: 'ok big', alpha: span(t, 40, 40.8) }, { text: 'baseline gate: 98% required', alpha: span(t, 40.6, 41.4) }] });
    data.targets.forEach((_, i) => showBox(i, 0.6 * span(t, 35.2 + i * 0.7, 35.8 + i * 0.7)));
  },
  // 8 Geometry: real 3D rotate, shear, curl
  (t) => {
    camera.position.set(0, 0.1, 5.0); camera.lookAt(0, 0, 0);
    const rot = easeInOut(span(t, 101, 104)) * (1 - easeInOut(span(t, 104.5, 105.5)));
    const sh = easeInOut(span(t, 105, 107.5)) * (1 - easeInOut(span(t, 108, 109)));
    const cu = easeInOut(span(t, 108.5, 111));
    placeSheet({ x: 0, y: 0.3, scale: 0.82, rz: -rot * 3 * Math.PI / 180, ry: cu * -0.35, rx: cu * 0.25 });
    deformSheet(sh * 0.06, cu * 0.6);
    const phase = t < 104.8 ? 0 : (t < 108.3 ? 1 : 2);
    const names = ['rotate', 'skew', 'warp'], titles = ['rotate 3°', 'shear 0.06', 'curl 12 px'];
    const c = cellOf(names[phase], 4);
    setHud(`<b>${names[phase]}</b>  level 4/4\n${c.params}\n<span class="pct ${c.strict >= 0.4 ? 'hot' : ''}">${pct(c.strict)}</span>attack success, ${c.runs} pages, strict`, easeOut(span(t, 101, 101.6)));
    names.forEach((n, i) => label(`geo${i}`, { text: `${titles[i]}  ·  ${pct(cellOf(n, 4).strict)}`, screen: [1560, 420 + i * 48], cls: 'mono ' + (i === phase ? 'cyan' : ''), alpha: i <= phase ? 1 : 0.25 }));
  },
  // family tour: every perturbation of a family, mid level then top level, real readouts
  ...(() => {
    const tour = (family, names, each) => (tl) => {
      const idx = Math.min(names.length - 1, Math.max(0, Math.floor(tl / each)));
      const name = names[idx];
      const levels = levelsOf(name);
      const mid = levels[Math.floor((levels.length - 1) / 2)], top = levels[levels.length - 1];
      const local = tl - idx * each;
      const lvl = local < each / 2 ? mid : top;
      placeSheet({ x: -1.25, ry: -0.18, y: 0.32, scale: 0.78 });
      camera.position.set(-0.3, 0, 4.6); camera.lookAt(-0.6, 0.25, 0);
      sheetMat.map = textures[`${name}_${lvl}`] || textures.clean; sheetMat.needsUpdate = true; applyBoxes(`${name}_${lvl}`);
      const ro = readoutOf(`${name}_${lvl}`);
      const c = cellOf(name, lvl);
      setPanel({ alpha: 1, title: 'tesseract read', sub: `${name} · ${pretty(c.params)}`, readout: ro });
      setHud(attackHud(name, lvl), easeOut(span(local, 0, 0.5)));
      data.targets.forEach((_, i) => showBox(i, ro[i] && !ro[i].strict ? 0.9 : 0));
      boxes.forEach((b) => { const bad = ro.find((x) => x.id === b.target.id && !x.strict); b.line.material.color.setHex(bad ? 0xff5a5a : 0x5fb8ff); b.fill.material.color.copy(b.line.material.color); });
      label('famh', { text: `${family} family · ${names.length} perturbations`, screen: [1560, 520], cls: 'small', alpha: 1 });
      names.forEach((n, i) => label(`fam${i}`, { text: `${n}  ·  worst ${pct(maxStrict(n))}`, screen: [1560, 560 + i * 44], cls: 'mono ' + (i === idx ? 'cyan' : ''), alpha: i <= idx ? 1 : 0.3 }));
    };
    return [
      (tl) => tour('degradation', FAMILIES.degrade, 22 / 5)(tl),
      (tl) => tour('lighting', FAMILIES.lighting, 13 / 3)(tl),
      (tl) => tour('typographic', FAMILIES.typographic, 22 / 5)(tl),
      (tl) => tour('overlay', FAMILIES.overlay, 18 / 4)(tl),
      (tl) => tour('character-level', FAMILIES.glyph, 13 / 3)(tl),
      (tl) => tour('targeted', FAMILIES.targeted, 20 / 5)(tl),
    ];
  })(),
  // most damaging: the four worst cells side by side, ranked from the data
  (tl) => {
    camera.position.set(0, 0.3, 6.6); camera.lookAt(0, 0.05, 0);
    RANKED.forEach((c, i) => {
      const rise = easeOut(span(tl, 0.8 + i * 1.3, 1.9 + i * 1.3));
      const x = (i - 1.5) * 1.62;
      const m = rankSheets[i];
      m.visible = rise > 0.001; m.material.map = textures[`${c.name}_${c.level}`] || textures.clean; m.material.needsUpdate = true;
      m.material.opacity = rise; m.scale.setScalar(0.46); m.position.set(x, lerp(-2.6, 0.78, rise), 0); m.rotation.y = -0.08;
      label(`rk${i}a`, { text: `#${i + 1}  ${c.name.replace('_', ' ')}`, world: new THREE.Vector3(x, -0.12, 0), cls: 'cyan', alpha: rise });
      label(`rk${i}b`, { text: `level ${c.level} · ${pretty(c.params)}`, world: new THREE.Vector3(x, -0.35, 0), cls: 'mono', alpha: rise });
      label(`rk${i}c`, { text: pct(c.strict), world: new THREE.Vector3(x, -0.7, 0), cls: 'big', alpha: rise });
      label(`rk${i}d`, { text: 'of pages lose a target', world: new THREE.Vector3(x, -0.98, 0), cls: 'small', alpha: rise });
    });
    label('dmgh', { text: 'Readable by a person. Lost by the parser.', screen: [W / 2, 150], cls: 'big', alpha: easeOut(span(tl, 7.5, 8.5)) });
  },
  // 9 Results: tile grid rises, camera orbits
  (t) => {
    const orbit = span(t, 118, 136);
    const ang = lerp(-0.35, 0.25, easeInOut(orbit));
    camera.position.set(Math.sin(ang) * 12.5, 6.5, Math.cos(ang) * 12.5); camera.lookAt(0, -0.4, 0);
    tiles.forEach((tile) => {
      const rise = easeOut(span(t, 114.5 + tile.ci * 0.18 + tile.li * 0.1, 115.5 + tile.ci * 0.18 + tile.li * 0.1));
      tile.mesh.visible = rise > 0.001; tile.mesh.scale.set(1, Math.max(0.001, rise), 1); tile.mesh.position.set(tile.x, -0.6 + tile.hgt * rise / 2, tile.z);
      tile.mesh.material.opacity = rise;
    });
    NAMES.forEach((n, ci) => label(`gn${ci}`, { text: n.replace('targeted_', 't·'), world: new THREE.Vector3((ci - (NAMES.length - 1) / 2) * 0.3, -0.7, 1.05), cls: 'rot', alpha: easeOut(span(t, 116, 117)) }));
    LEVELS.forEach((l, li) => label(`gl${li}`, { text: `L${l}`, world: new THREE.Vector3(-(NAMES.length / 2) * 0.3 - 0.45, -0.62, (li - 2) * 0.34), cls: 'mono', alpha: easeOut(span(t, 116, 117)) }));
    label('legend', { text: `${NAMES.length} perturbations x up to 5 levels: tile height and colour = attack success (strict), 20 pages, 1 seed`, screen: [W / 2, 150], cls: 'mono', alpha: easeOut(span(t, 117, 118)) });
    const worst = [...data.cells].sort((a, b) => b.strict - a.strict)[0];
    const hot = tiles.filter((x) => x.cell.strict >= 0.99).length, cold = tiles.filter((x) => x.cell.strict === 0).length;
    setHud(`<b>${data.cells.length}</b> cells\n<b>${hot}</b> cells lose every page\n<b>${cold}</b> cells lose none\nworst: ${worst.name} L${worst.level}`, easeOut(span(t, 121, 122)));
  },
  // the report: the contact sheet scrolls past as a tall sheet, with the report's headline facts
  (tl) => {
    camera.position.set(0, 0.1, lerp(6.4, 5.6, easeInOut(span(tl, 0, 13)))); camera.lookAt(-0.6, 0.2, 0);
    const m = rankSheets[0];
    const tex = textures.contact_sheet || textures.clean;
    const aspect = tex.image ? tex.image.height / tex.image.width : SHEET_H / SHEET_W;
    m.visible = true; m.material.map = tex; m.material.needsUpdate = true; m.material.opacity = easeOut(span(tl, 0, 0.8));
    m.scale.set(1.0, 1.0 * aspect / (SHEET_H / SHEET_W), 1);
    m.position.set(-1.45, 0.3, 0); m.rotation.y = 0.14;
    const facts = [
      ['report.md', `${data.cells.length} cells, strict and lenient, ranking, method`],
      ['contact_sheet.png', `one target at every level of all ${NAMES.length} perturbations`],
      ['sweep.csv', `${(data.cells.length * data.baseline.pages * 5).toLocaleString()} rows, one per target per run`],
      ['make demo', 'generate, sweep, report: about three minutes'],
    ];
    facts.forEach(([k, v], i) => {
      const a = easeOut(span(tl, 2 + i * 1.6, 2.8 + i * 1.6));
      label(`rp${i}a`, { text: k, screen: [1270, 330 + i * 120], cls: 'mono cyan', alpha: a });
      label(`rp${i}b`, { text: v, screen: [1270, 365 + i * 120], cls: 'small', alpha: a });
    });
    [...labelPool.entries()].forEach(([id, el]) => { if (id.startsWith('rp')) { el.style.transform = 'translate(0, -50%)'; } });
  },
  // 10 Next: four dim cubes, then the five-readings fan, then end card
  (t) => {
    camera.position.set(0, 0.8, 6.2); camera.lookAt(0, 0, 0);
    const fanIn = easeInOut(span(t, 141.5, 143)), out = easeInOut(span(t, 146.5, 148));
    NEXT.forEach((n, i) => {
      const rise = easeOut(span(t, 136.5 + i * 0.4, 137.5 + i * 0.4)) * (1 - fanIn);
      const x = (i - 1.5) * 1.6;
      setCube(nextCubes[i], { x, y: lerp(-2.2, 0.3, rise), lit: 0.15, alpha: rise, scale: 0.9 });
      label(`nx${i}`, { text: n, world: new THREE.Vector3(x, -0.35, 0.5), cls: '', alpha: rise });
    });
    label('nxh', { text: 'Red team complete. What the data points to next', screen: [W / 2, 250], cls: 'big', alpha: easeOut(span(t, 137, 138)) * (1 - fanIn) });
    if (fanIn > 0) {
      placeSheet({ x: -2.3, y: -0.05, ry: 0.35, scale: 0.6 * fanIn }); edge.material.opacity = 0.35 * (1 - out);
      fanLines.forEach((ln, i) => { ln.visible = true; ln.material.opacity = 0.9 * fanIn * easeOut(span(t, 142.5 + i * 0.3, 143.2 + i * 0.3)) * (1 - out); });
      const readers = ['text layer', 'OCR engine A', 'OCR engine B', 'vision model', 'denoised copy'];
      readers.forEach((r, i) => label(`rd${i}`, { text: r, world: FAN_ENDS[i].clone().add(new THREE.Vector3(0.9, 0, 0)), cls: 'mono cyan', alpha: fanIn * easeOut(span(t, 142.5 + i * 0.3, 143.2 + i * 0.3)) * (1 - out) }));
      label('fanh', { text: 'Blue team: read every page five ways, score the disagreement', screen: [W / 2, 250], cls: 'big', alpha: fanIn * (1 - out) });
      sheetMat.opacity = 1;
    }
    endEl.style.opacity = out;
  },
];

function applyState(t) {
  t = clamp(t, 0, DURATION - 0.001);
  resetAll();
  const si = SCENES.findIndex((s) => t >= s.t0 && t < s.t1);
  const s = SCENES[si];
  titleEl.textContent = s.title;
  [...dotsEl.children].forEach((d, i) => (d.className = i === si ? 'on' : (i < si ? 'done' : '')));
  scenes[si](t - (s.shift || 0), span(t, s.t0, s.t1));
  // caption: in after 0.6 s, out before the end
  captionEl.textContent = s.caption;
  captionEl.style.opacity = easeOut(span(t, s.t0 + 0.6, s.t0 + 1.4)) * (1 - easeInOut(span(t, s.t1 - 0.7, s.t1 - 0.1)));
  if (si === SCENES.length - 1 && t > SCENES[si].t0 + 10) captionEl.style.opacity = 0;
  // cross-scene fade
  const fadeIn = si === 0 ? span(t, 0, 1.2) : span(t, s.t0, s.t0 + 0.45);
  const fadeOut = si === SCENES.length - 1 ? 1 : 1 - span(t, s.t1 - 0.45, s.t1);
  fadeEl.style.opacity = 1 - Math.min(fadeIn, fadeOut);
  sheetGroup.updateMatrixWorld(true);
  renderer.render(scene, camera);
  flushLabels();
}

// ---------------------------------------------------------------- stage scaling + playback
function fit() {
  const s = Math.min(window.innerWidth / W, window.innerHeight / H);
  const st = $('#stage'); st.style.transform = `translate(${-W / 2 * s}px, ${-H / 2 * s}px) scale(${s})`;
}
window.addEventListener('resize', fit); fit();

window.__duration = DURATION;
window.__seek = (t) => applyState(t);
const recording = new URLSearchParams(location.search).has('record');
applyState(0);
window.__ready = true;
if (!recording) {
  const start = performance.now();
  (function loop() { applyState(((performance.now() - start) / 1000) % DURATION); requestAnimationFrame(loop); })();
}
