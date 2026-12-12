// Static glyph maps of water by land holder per sub-KHG (RE-PEAT pilot).
//   map.html?khg=16.02.01&kind=grid      gridded glyphmap (screengrid, screen-space cells over the 100/200 m holder grid)
//   map.html?khg=16.02.01&kind=unit      one glyph per sub-KHG (screengrid feature-anchors)
//   map.html?khg=16.02.01&kind=necklace  necklace map of the sub-KHG (glyphlens placeNecklace, Speckmann & Verbeek)
// Base layer in every map: sub-KHG in sequential blues by the delivered water balance (mm/month, 2018-2025).
// Glyph: a Nightingale rose with four petals at fixed places (licence NE, forest area SE, other land SW, DMPG NW); petal
// AREA is the share of the land, so radius = R * sqrt(share). DMPG villages overlap the other three, which a rose allows
// (petals are independent, they do not have to add up to a whole). window.__done is set when the drawing is finished.
import { ScreenGridLayerGL } from './lib/screengrid.mjs';
import { placeNecklace, fitNecklaceScale } from './lib/glyphlens.esm.js';

const q = new URLSearchParams(location.search);
const CODE = q.get('khg') || '16.02.01';
const KIND = q.get('kind') || 'grid';
const DATA = `../../../../_exports/water_tenure_pilot/web/${CODE}/`;
const BLUES = ['#eff3ff', '#bdd7e7', '#6baed6', '#3182bd', '#08519c'];
const PET = [
  { key: 'lic', label: 'Licence (oil palm, PBPH, mining)', col: '#d95f02', a0: -90 },
  { key: 'forest', label: 'Forest area without licence', col: '#1b7837', a0: 0 },
  { key: 'apl', label: 'Other land (APL)', col: '#e6ab02', a0: 90 },
  { key: 'dmpg', label: 'DMPG village land (overlaps the three)', col: '#7b3294', a0: 180, overlay: true },
];
const GRID_PX = q.get('slide') === '1' ? 30 : 46;
const FONT_KEY = q.get('slide') === '1' ? 12.5 : 13;
const SLIDE = q.get('slide') === '1';           // slide mode: no title/footer (the slide carries them), landscape frame
if (SLIDE) document.body.classList.add('slide', 'k-' + KIND);
const fmt0 = (v) => Math.round(v).toString();
const pct = (v) => `${Math.round(v * 100)}%`;

function drawRose(ctx, x, y, R, s, { faded = false } = {}) {
  ctx.save();
  ctx.globalAlpha = faded ? 0.45 : 1;
  ctx.beginPath(); ctx.arc(x, y, R, 0, 2 * Math.PI);
  ctx.fillStyle = 'rgba(255,255,255,0.45)'; ctx.fill();
  ctx.lineWidth = 0.8; ctx.strokeStyle = '#8c8c8c'; ctx.stroke();
  if (R >= 12) {                                  // 25% reference ring: radius R*sqrt(0.25)
    ctx.beginPath(); ctx.arc(x, y, R * 0.5, 0, 2 * Math.PI);
    ctx.setLineDash([2, 2]); ctx.lineWidth = 0.6; ctx.strokeStyle = '#b5b5b5'; ctx.stroke(); ctx.setLineDash([]);
  }
  const gap = 0.05;
  for (const p of PET) {
    const v = s[p.key] || 0;
    if (v <= 0.001) continue;
    const r = R * Math.sqrt(Math.min(v, 1));
    const a0 = (p.a0 * Math.PI) / 180 + gap, a1 = ((p.a0 + 90) * Math.PI) / 180 - gap;
    ctx.beginPath(); ctx.moveTo(x, y); ctx.arc(x, y, r, a0, a1); ctx.closePath();
    if (p.overlay) {
      ctx.fillStyle = 'rgba(123,50,148,0.30)'; ctx.fill();
      ctx.lineWidth = 1.1; ctx.strokeStyle = p.col; ctx.stroke();
    } else {
      ctx.fillStyle = p.col; ctx.fill();
    }
  }
  ctx.restore();
}

function sharesOf(items) {                         // items: [lon, lat, holder, dmpg]
  let n = 0, l = 0, f = 0, a = 0, d = 0;
  for (const it of items) {
    const r = it.data || it; n++;
    if (r[2] === 0) l++; else if (r[2] === 1) f++; else a++;
    d += r[3];
  }
  return { n, lic: l / n, forest: f / n, apl: a / n, dmpg: d / n };
}

async function getJSON(f) { const r = await fetch(DATA + f); if (!r.ok) throw new Error(f + ' ' + r.status); return r.json(); }

function bboxOf(gj) {
  let x0 = 180, y0 = 90, x1 = -180, y1 = -90;
  const walk = (c) => { if (typeof c[0] === 'number') { x0 = Math.min(x0, c[0]); x1 = Math.max(x1, c[0]); y0 = Math.min(y0, c[1]); y1 = Math.max(y1, c[1]); } else c.forEach(walk); };
  gj.features.forEach((f) => walk(f.geometry.coordinates));
  return [[x0, y0], [x1, y1]];
}

function outerRings(geom) {
  if (geom.type === 'Polygon') return [geom.coordinates[0]];
  return geom.coordinates.map((p) => p[0]);
}

function overlay() {
  const c = document.getElementById('over');
  const dpr = window.devicePixelRatio || 1;
  const el = document.getElementById('map');
  c.width = el.clientWidth * dpr; c.height = el.clientHeight * dpr;
  const ctx = c.getContext('2d'); ctx.scale(dpr, dpr);
  return ctx;
}

function necklace(map, sub, khg) {
  const ctx = overlay();
  const P = (ll) => map.project(ll);
  const pts = [];
  khg.features.forEach((f) => outerRings(f.geometry).forEach((r) => r.forEach((ll) => pts.push(P(ll)))));
  let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
  pts.forEach((p) => { x0 = Math.min(x0, p.x); x1 = Math.max(x1, p.x); y0 = Math.min(y0, p.y); y1 = Math.max(y1, p.y); });
  const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
  const reach = Math.max(...pts.map((p) => Math.hypot(p.x - cx, p.y - cy)));
  const Rmax = 24, pad = 3;
  const ring0 = reach + 16;
  const ang = (p) => Math.atan2(p.x - cx, -(p.y - cy));          // clockwise from north
  const wrap = (a) => ((a % (2 * Math.PI)) + 3 * Math.PI) % (2 * Math.PI) - Math.PI;
  const items = sub.features.map((f) => {
    const pr = f.properties, lp = P([pr.lab_lon, pr.lab_lat]);
    const th = ang(lp);
    let lo = 0, hi = 0;
    outerRings(f.geometry).forEach((r) => r.forEach((ll) => { const d = wrap(ang(P(ll)) - th); lo = Math.min(lo, d); hi = Math.max(hi, d); }));
    const t = (th / (2 * Math.PI) + 1) % 1;
    const it = { id: pr.unit_id, position: t, pr, lp };
    if (hi - lo < Math.PI) it.interval = [((th + lo) / (2 * Math.PI) + 1) % 1, ((th + hi) / (2 * Math.PI) + 1) % 1];
    return it;
  });
  // glyph radius: as large as fits on a ring just outside the KHG, capped at Rmax
  const ringOf = (R) => ring0 + R;
  const widthOf = (it, R) => (R + pad) / (2 * Math.PI * ringOf(R));
  const R = Math.min(Rmax, fitNecklaceScale(items, widthOf, { targetFill: 0.9, maxScale: Rmax }));
  const ringR = ringOf(R);
  items.forEach((it) => { it.halfWidth = widthOf(it, R); });
  const sol = placeNecklace(items);
  ctx.beginPath(); ctx.arc(cx, cy, ringR, 0, 2 * Math.PI);
  ctx.lineWidth = 1; ctx.strokeStyle = '#c9c9c9'; ctx.stroke();
  const byId = Object.fromEntries(items.map((it) => [it.id, it]));
  const placed = sol.placements.map((pl) => {
    const it = byId[pl.id], phi = pl.position * 2 * Math.PI;
    return { it, x: cx + ringR * Math.sin(phi), y: cy - ringR * Math.cos(phi), phi };
  });
  for (const g of placed) {                                         // leaders first, under the glyphs
    const { lp } = g.it, dx = lp.x - g.x, dy = lp.y - g.y, L = Math.hypot(dx, dy);
    ctx.beginPath(); ctx.moveTo(g.x + (dx / L) * R, g.y + (dy / L) * R); ctx.lineTo(lp.x, lp.y);
    ctx.lineWidth = 0.9; ctx.strokeStyle = 'rgba(40,40,40,0.75)'; ctx.stroke();
    ctx.beginPath(); ctx.arc(lp.x, lp.y, 2.2, 0, 2 * Math.PI); ctx.fillStyle = '#222'; ctx.fill();
  }
  for (const g of placed) {
    drawRose(ctx, g.x, g.y, R, g.it.pr);
    const lx = cx + (ringR + R + 11) * Math.sin(g.phi), ly = cy - (ringR + R + 11) * Math.cos(g.phi);
    ctx.font = '600 12px Segoe UI, Arial'; ctx.fillStyle = '#222'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.fillText(String(g.it.pr.no), lx, ly);
  }
  const moved = sol.placements.map((p) => Math.abs(p.displacement) * 360);
  const order = placed.slice().sort((a, b) => a.phi - b.phi).map((g) => g.it.pr);
  return { order, R, ringR, intervalsMet: sol.intervalsMet, maxShiftDeg: Math.max(...moved), meanShiftDeg: moved.reduce((a, b) => a + b, 0) / moved.length };
}

function side(meta, extra) {
  const br = meta.breaks;
  const s = document.getElementById('side');
  let h = `<h3>Water balance of the sub-KHG (base colour)</h3>`;
  for (let i = br.length - 2; i >= 0; i--) {
    h += `<div class="cls"><div class="sw" style="background:${BLUES[i]}"></div>${fmt0(br[i])} – ${fmt0(br[i + 1])} mm per month</div>`;
  }
  h += `<div class="note">Rain that reaches the peat minus evapotranspiration, mean of 2018–2025, as used in the sub-KHG prioritisation. Darker blue = more water. Classes are fifths of this KHG's sub-KHG.</div>`;
  if (!meta.balance_stable) h += `<div class="warn">This KHG's balance changes order between ET sources and years (not stable); read the blues with care.</div>`;
  h += `<h3>Glyph: who holds the land</h3><canvas id="key"></canvas>`;
  h += `<div class="note">Petal area = share of the land. The dashed ring is 25%, the outer ring 100%. DMPG village land lies on any of the other three, so its petal is drawn open.</div>`;
  h += extra;
  if (SLIDE && KIND === 'necklace') { s.innerHTML = h; drawKey(); return; }
  h += `<h3>The whole KHG</h3><div class="note">${meta.area_km2.toLocaleString('en')} km² in ${meta.n_units} sub-KHG: licence ${pct(meta.share.lic)}, forest area ${pct(meta.share.forest)}, other land ${pct(meta.share.apl)}; DMPG villages ${pct(meta.share.dmpg)}.</div>`;
  s.innerHTML = h;
  drawKey();
}

function drawKey() {
  // key sized from the canvas's CSS box, so labels keep a 13 px font whatever the panel width
  const c = document.getElementById('key');
  const W = c.clientWidth, H = c.clientHeight, S = 4;
  c.width = W * S; c.height = H * S;
  const k = c.getContext('2d'); k.scale(S, S);
  const R = Math.min(62, H / 2 - 8);
  drawRose(k, R + 10, H / 2, R, { lic: 0.5, forest: 0.25, apl: 0.15, dmpg: 0.35 });
  k.font = `${FONT_KEY}px Segoe UI, Arial`; k.textBaseline = 'middle';
  const lab = [['lic', 'NE: licence'], ['forest', 'SE: forest area, no licence'], ['apl', 'SW: other land (APL)'], ['dmpg', 'NW: DMPG village land']];
  const x0 = 2 * R + 30, dy = H / 4.4, y0 = H / 2 - 1.5 * dy;
  lab.forEach(([kk, t], i) => {
    const p = PET.find((x) => x.key === kk), y = y0 + i * dy, b = FONT_KEY;
    k.fillStyle = p.overlay ? 'rgba(123,50,148,0.3)' : p.col; k.fillRect(x0, y - b / 2, b, b);
    if (p.overlay) { k.strokeStyle = p.col; k.lineWidth = 1; k.strokeRect(x0, y - b / 2, b, b); }
    k.fillStyle = '#222'; k.fillText(t, x0 + b + 7, y);
  });
}

const KELAS = (k) => { const s = String(k || '').toLowerCase(); return s.includes('tinggi') ? 'High' : s.includes('sedang') ? 'Medium' : s.includes('rendah') ? 'Low' : (k || '–'); };

function table(rows, meta) {
  // reference table for the necklace: one row per sub-KHG, in ring order (clockwise from north)
  document.getElementById('page').style.width = '2330px';
  document.getElementById('head').style.width = '2270px';
  document.getElementById('foot').style.width = '2270px';
  const t = document.getElementById('tbl');
  t.style.display = 'block';
  const pc = (v) => (v == null ? '–' : `${Math.round(v * 100)}`);
  let h = `<h3>Sub-KHG on the necklace (clockwise from north)</h3><table><thead><tr>
    <th>No.</th><th>Area<br>km²</th><th colspan="2">Water balance<br>mm/month</th><th>Deficit<br>months/yr</th>
    <th class="lic">Licence<br>%</th><th class="for">Forest<br>%</th><th class="apl">APL<br>%</th><th class="dm">DMPG<br>%</th><th>Priority</th></tr></thead><tbody>`;
  for (const r of rows) {
    h += `<tr><td class="no">${r.no}</td><td>${Math.round(r.km2)}</td>
      <td><span class="sq" style="background:${BLUES[r.wb_class]}"></span></td><td>${Math.round(r.u_wb_mean)}</td>
      <td>${r.u_deficit_months == null ? '–' : r.u_deficit_months.toFixed(1)}</td>
      <td>${pc(r.lic)}</td><td>${pc(r.forest)}</td><td>${pc(r.apl)}</td><td>${pc(r.dmpg)}</td><td>${KELAS(r.kelas)}</td></tr>`;
  }
  h += `</tbody></table><div class="note">Licence, forest area and APL add up to 100% of the sub-KHG; DMPG is the share inside village land, which overlaps them. Priority is the class of the delivered sub-KHG prioritisation.</div>`;
  t.innerHTML = h;
  void meta;
}

async function main() {
  const [meta, sub, khg] = await Promise.all([getJSON('meta.json'), getJSON('subkhg.geojson'), getJSON('khg.geojson')]);
  const titles = {
    grid: 'who holds the land, in screen cells over the water balance',
    unit: 'who holds the land in each sub-KHG, over the water balance',
    necklace: 'who holds the land in each sub-KHG, as a necklace around the KHG',
  };
  document.getElementById('title').textContent = `${meta.name} (${CODE}): ${titles[KIND]}`;
  const subs = {
    grid: `Each glyph sums the ${meta.cell_m} m land-holder grid inside one ${GRID_PX}-pixel cell of this view; cells are bins of the view, not places.`,
    unit: 'One glyph per sub-KHG, on the inside point of the unit. Numbers are the sub-KHG numbers.',
    necklace: 'One glyph per sub-KHG, placed on a ring at the bearing of its unit and joined to it by a line, so no glyph covers the map.',
  };
  document.getElementById('sub').textContent = subs[KIND];
  document.getElementById('foot').textContent = 'Sources: RE-PEAT sub-KHG prioritisation and water balance (CHIRPS rain, MODIS MOD16 ET); forest area function 2023; business licences 2025; DMPG villages. '
    + 'Made with screengrid (gridded glyphmaps, after Slingsby) and glyphlens (necklace placement, after Speckmann & Verbeek). Pilot, Dec 2026.';

  const fill = ['match', ['get', 'wb_class'], 0, BLUES[0], 1, BLUES[1], 2, BLUES[2], 3, BLUES[3], 4, BLUES[4], '#eeeeee'];
  const map = new maplibregl.Map({
    container: 'map', interactive: false, attributionControl: false, preserveDrawingBuffer: true, fadeDuration: 0,
    style: { version: 8, sources: {}, layers: [{ id: 'bg', type: 'background', paint: { 'background-color': '#ffffff' } }] },
    bounds: bboxOf(khg), fitBoundsOptions: { padding: KIND === 'necklace' ? 150 : 40 },
  });
  await new Promise((r) => map.on('load', r));
  map.addSource('sub', { type: 'geojson', data: sub });
  map.addSource('khg', { type: 'geojson', data: khg });
  map.addLayer({ id: 'sub-fill', type: 'fill', source: 'sub', paint: { 'fill-color': fill } });
  map.addLayer({ id: 'sub-line', type: 'line', source: 'sub', paint: { 'line-color': '#ffffff', 'line-width': 1 } });
  map.addLayer({ id: 'khg-line', type: 'line', source: 'khg', paint: { 'line-color': '#4d4d4d', 'line-width': 1.2 } });
  let extra = '', info = {};

  if (KIND === 'grid') {
    const pts = await getJSON('points.json');
    const lat = (map.getBounds().getNorth() + map.getBounds().getSouth()) / 2;
    const mpp = (78271.517 * Math.cos((lat * Math.PI) / 180)) / 2 ** map.getZoom();
    const full = ((GRID_PX * mpp) / meta.cell_m) ** 2;              // grid points in a cell that lies fully inside the KHG
    let nCells = 0, nFaded = 0;
    map.addLayer(new ScreenGridLayerGL({
      id: 'glyphs', data: pts, getPosition: (d) => [d[0], d[1]], getWeight: () => 1,
      cellSizePixels: GRID_PX, enableGlyphs: true, glyphSize: 0.9, hoverRepaint: false,
      colorScale: () => [0, 0, 0, 0],
      onDrawCell: (ctx, x, y, nv, cell) => {
        const s = sharesOf(cell.cellData);
        const faded = s.n < 0.35 * full;
        nCells++; if (faded) nFaded++;
        drawRose(ctx, x, y, cell.glyphRadius, s, { faded });
      },
    }));
    extra = `<h3>Faded glyphs</h3><div class="note">Cells less than a third inside the KHG: their shares rest on little land.</div>`;
    extra += `<div class="note" style="margin-top:6px">One cell here is about ${(GRID_PX * mpp / 1000).toFixed(1)} km across.</div>`;
    await new Promise((r) => setTimeout(r, 1500));
    info = { nCells, nFaded, cell_km: GRID_PX * mpp / 1000 };
  } else if (KIND === 'unit') {
    const anchors = {
      type: 'FeatureCollection',
      features: sub.features.map((f) => ({ type: 'Feature', geometry: { type: 'Point', coordinates: [f.properties.lab_lon, f.properties.lab_lat] }, properties: f.properties })),
    };
    const R = SLIDE ? 15 : 23;
    map.addLayer(new ScreenGridLayerGL({
      id: 'glyphs', source: anchors, placement: { strategy: 'point' }, renderMode: 'feature-anchors',
      anchorSizePixels: 2 * R, enableGlyphs: true, hoverRepaint: false, colorScale: () => [0, 0, 0, 0],
      onDrawCell: (ctx, x, y, nv, cell) => {
        const p = cell.props;
        drawRose(ctx, x, y, R, p);
        ctx.font = '700 11px Segoe UI, Arial'; ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
        ctx.lineWidth = 3; ctx.strokeStyle = 'rgba(255,255,255,0.9)'; ctx.strokeText(String(p.no), x + R + 2, y + R - 4);
        ctx.fillStyle = '#222'; ctx.fillText(String(p.no), x + R + 2, y + R - 4);
      },
    }));
    await new Promise((r) => setTimeout(r, 1500));
  } else {
    await new Promise((r) => map.once('idle', r));
    // centre the KHG and zoom so the ring and its glyphs (R up to 24 px, numbers outside) fit inside the map frame
    for (let k = 0; k < 4; k++) {
      const pts = [];
      khg.features.forEach((f) => outerRings(f.geometry).forEach((r) => r.forEach((ll) => pts.push(map.project(ll)))));
      let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
      pts.forEach((p) => { x0 = Math.min(x0, p.x); x1 = Math.max(x1, p.x); y0 = Math.min(y0, p.y); y1 = Math.max(y1, p.y); });
      const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
      const reach = Math.max(...pts.map((p) => Math.hypot(p.x - cx, p.y - cy)));
      const el = document.getElementById('map'), W2 = el.clientWidth / 2, H2 = el.clientHeight / 2;
      const room = Math.min(W2, H2) - 8 - (16 + 2 * 24 + 22);       // half the frame minus ring gap, glyph, number
      if (Math.abs(reach - room) < 2 && Math.abs(cx - W2) < 2 && Math.abs(cy - H2) < 2) break;
      map.jumpTo({ center: map.unproject([cx, cy]), zoom: map.getZoom() + Math.log2(room / reach) });
      await new Promise((r) => map.once('idle', r));
    }
    info = necklace(map, sub, khg);
    if (!SLIDE) table(info.order, meta);
    info = { ...info, order: info.order.map((p) => p.no) };
    extra = SLIDE ? `<h3>Reading the necklace</h3><div class="note">Each glyph sits on the ring near the direction of its sub-KHG (black dot). Numbers: see the table.</div>` : `<h3>Reading the necklace</h3><div class="note">Each glyph sits on the ring as close as it can to the bearing of its sub-KHG (black dot) without overlapping its neighbours. Numbers are the sub-KHG numbers; the table lists them clockwise from north.</div>`;
  }
  side(meta, extra);
  await new Promise((r) => setTimeout(r, 300));
  window.__info = info;
  window.__done = true;
}

main().catch((e) => { window.__error = String(e && e.stack || e); window.__done = true; });
