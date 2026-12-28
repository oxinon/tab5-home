/* =====================================================================
   diag.js – picture of a plant (SVG) with measuring points

   const S = DIAG.stage('#stage', {title, w, h, legend, build(D) {…}});
     S.set(id, value, extra, state)    measuring point + row in the list (ok|warn|bad|info|idle)
     S.flow(id, {on, fault, speed, color})  switch a pipe (flow animation)
     S.state(part, state)              colour the frame of a device
     S.text(id, text)                  set a text in the picture (D.text with id)
     S.focus(part)                     highlight a part
   Coordinates in units of the viewBox (w x h), origin at the top left.
   Needs: i18n.js (t).
   ===================================================================== */
(function () {
'use strict';
const COL = {grid: '#5ab4ff', safe: '#3ddc97', gen: '#ff8a3d', dc: '#ffd447', crit: '#ff5050',
  chw: '#2f7dff', chwr: '#7cc8ff', gly: '#22d3c5', glyr: '#8ff0e0', hot: '#ff5f5f', liq: '#ff9a3d', suc: '#5ab4ff', eco: '#b18cff',
  heat: '#ff4d4d', heatr: '#ff9c9c', cold: '#6cc4ff', warm: '#ff8a5c'};
const KINDS = ['ok', 'warn', 'bad', 'info', 'idle'];
const I = {flow: '<path d="M3 8h11a3 3 0 1 0-3-3M3 12h15a3 3 0 1 1-3 3M3 16h7a2.5 2.5 0 1 1-2.5 2.5"/>',
  labels: '<path d="M12 21s-6-5.5-6-10a6 6 0 0 1 12 0c0 4.5-6 10-6 10z"/><circle cx="12" cy="11" r="2"/>',
  panels: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M8 4v16M16 4v16"/>', full: '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>'};
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
const pts = p => p.map(q => q[0] + ',' + q[1]).join(' ');

function stage(sel, opt) {
  const host = typeof sel === 'string' ? document.querySelector(sel) : sel;
  host.classList.add('dg');
  const tr = s => window.t ? t(s) : s, W = opt.w || 1200, H = opt.h || 640, TOP = opt.top || 0, HT = H + TOP;   // top: strip above the picture for value boards
  const view = document.createElement('div'); view.className = 's3-view dg-view'; host.prepend(view);
  const btn = (a, l, on) => '<button type="button" data-act="' + a + '" title="' + tr(l) + '" aria-label="' + tr(l) + '"' + (on != null ? ' aria-pressed="' + on + '"' : '') + '><svg viewBox="0 0 24 24" aria-hidden="true">' + I[a] + '</svg><span>' + tr(l) + '</span></button>';

  // ---- Zeichnen: Teile sammeln, dann einmal ins SVG
  const out = [], labs = [], D = {W, H, COL};
  const part = p => p ? ' data-part="' + p + '"' : '';
  D.raw = s => out.push(s);
  D.rect = (x, y, w, h, o) => { o = o || {}; out.push('<rect class="dg-' + (o.cls || 'dev') + '" x="' + x + '" y="' + y + '" width="' + w + '" height="' + h + '" rx="' + (o.r == null ? 8 : o.r) + '"' + part(o.part) + (o.fill ? ' style="fill:' + o.fill + '"' : '') + '/>'); };
  D.dev = (x, y, w, h, title, p, o) => { o = o || {}; D.rect(x, y, w, h, {part: p, r: o.r}); if (title) D.text(x + 10, y + 20, title, {cls: 'dg-title', id: o.tid}); };
  D.text = (x, y, s, o) => { o = o || {}; out.push('<text class="' + (o.cls || 'dg-t') + '" x="' + x + '" y="' + y + '"' + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '') + (o.id ? ' id="dgt-' + o.id + '"' : '') + (o.noi18n ? '' : '') + '>' + esc(o.raw ? s : tr(s)) + '</text>'); };
  D.line = (p, o) => { o = o || {}; out.push('<polyline class="' + (o.cls || 'dg-line') + '" points="' + pts(p) + '"' + (o.color ? ' style="stroke:' + o.color + '"' : '') + '/>'); };
  // pipe: base line + moving dashes (id for S.flow)
  D.pipe = (id, p, color, w) => { w = w || 7; out.push('<g class="dg-pipe" id="dgf-' + id + '" style="--c:' + color + ';--w:' + w + 'px"><polyline class="b" points="' + pts(p) + '"/><polyline class="f" points="' + pts(p) + '"/></g>'); };
  D.arrow = (x, y, dir, color) => { const a = {r: 0, d: 90, l: 180, u: 270}[dir] || 0; out.push('<path class="dg-arrow" d="M-7,-6 L5,0 L-7,6 z" transform="translate(' + x + ',' + y + ') rotate(' + a + ')" style="fill:' + color + '"/>'); };
  D.pump = (id, x, y, p) => { out.push('<g class="dg-pump" id="dgp-' + id + '"' + part(p || id) + ' transform="translate(' + x + ',' + y + ')"><circle r="17"/><path d="M-8,-10 L12,0 L-8,10 z"/></g>'); };
  D.fan = (id, x, y, r) => { out.push('<g class="dg-fan" id="dgn-' + id + '" transform="translate(' + x + ',' + y + ')"><circle r="' + r + '"/><g class="rot"><path d="M0,0 C' + (r * .2) + ',' + (-r * .9) + ' ' + (r * .7) + ',' + (-r * .7) + ' ' + (r * .3) + ',' + (-r * .1) + 'z M0,0 C' + (r * .9) + ',' + (r * .2) + ' ' + (r * .7) + ',' + (r * .7) + ' ' + (r * .1) + ',' + (r * .3) + 'z M0,0 C' + (-r * .2) + ',' + (r * .9) + ' ' + (-r * .7) + ',' + (r * .7) + ' ' + (-r * .3) + ',' + (r * .1) + 'z M0,0 C' + (-r * .9) + ',' + (-r * .2) + ' ' + (-r * .7) + ',' + (-r * .7) + ' ' + (-r * .1) + ',' + (-r * .3) + 'z"/></g></g>'); };
  D.hx = (x, y, w, h, p) => { let d = ''; for (let i = 1; i < 6; i++) d += 'M' + (x + w * i / 6) + ',' + (y + 6) + ' v' + (h - 12) + ' '; out.push('<g' + part(p) + '><rect class="dg-dev" x="' + x + '" y="' + y + '" width="' + w + '" height="' + h + '" rx="4"' + part(p) + '/><path class="dg-plates" d="' + d + '"/></g>'); };
  D.tank = (x, y, w, h, p) => { out.push('<rect class="dg-dev dg-tank" x="' + x + '" y="' + y + '" width="' + w + '" height="' + h + '" rx="' + (w / 2) + '"' + part(p) + '/>'); };
  D.valve = (id, x, y, vert) => { const s = 9, d = vert ? 'M' + (x - s) + ',' + (y - s) + ' L' + (x + s) + ',' + (y - s) + ' L' + (x - s) + ',' + (y + s) + ' L' + (x + s) + ',' + (y + s) + ' z' : 'M' + (x - s) + ',' + (y - s) + ' L' + (x + s) + ',' + (y + s) + ' L' + (x + s) + ',' + (y - s) + ' L' + (x - s) + ',' + (y + s) + ' z'; out.push('<path class="dg-valve" id="dgv-' + id + '" d="' + d + '"/>'); };
  D.sw = (id, x, y, len, vert) => { out.push('<g class="dg-sw" id="dgs-' + id + '" transform="translate(' + x + ',' + y + ')' + (vert ? ' rotate(90)' : '') + '"><circle cx="0" cy="0" r="4"/><circle cx="' + len + '" cy="0" r="4"/><line class="blade" x1="0" y1="0" x2="' + len + '" y2="0"/></g>'); };
  // measuring point: dot in the picture + value board (dx, dy = offset of the board)
  D.label = (id, title, at, p, off) => { labs.push({id, title, x: at[0], y: at[1], part: p || id, dx: off ? off[0] : 0, dy: off ? off[1] : -46}); };

  opt.build(D);
  view.innerHTML = '<div class="dg-box"><svg class="dg-svg" viewBox="0 ' + (-TOP) + ' ' + W + ' ' + HT + '" role="img" aria-label="' + esc(tr(opt.title)) + '">' + out.join('') +
    labs.map(l => '<polyline class="dg-lead" data-lid="' + l.id + '" points="' + l.x + ',' + l.y + ' ' + (l.x + l.dx) + ',' + (l.y + l.dy) + '"/>').join('') +
    labs.map(l => '<circle class="dg-dot idle" data-lid="' + l.id + '" cx="' + l.x + '" cy="' + l.y + '" r="5"/>').join('') + '</svg><div class="s3-labels"></div></div>' +
    '<div class="s3-legend">' + (opt.legend || []).map(l => '<span style="--c:' + COL[l[0]] + '"><i></i>' + tr(l[1]) + '</span>').join('') + '</div>' +
    '<div class="s3-glass s3-tools" role="toolbar">' + btn('flow', 'Flow animation', true) + btn('labels', 'Values', true) + '<i class="sep"></i>' + btn('panels', 'Panels', true) + btn('full', 'Full screen') + '</div>';
  const box = view.querySelector('.dg-box'), svgEl = box.querySelector('svg'), elLab = box.querySelector('.s3-labels');
  const P = {}, rows = {}, S = {el: host, view, COL, noGL: false};
  labs.forEach(l => {
    const e = document.createElement('div'); e.className = 's3-lab idle'; e.innerHTML = '<small></small><b data-noi18n>–</b><span data-noi18n></span>'; e.children[0].textContent = tr(l.title);
    e.style.left = ((l.x + l.dx) / W * 100) + '%'; e.style.top = ((l.y + l.dy + TOP) / HT * 100) + '%'; e.dataset.part = l.part;
    e.onclick = () => S.focus(l.part); e.onmouseenter = () => hi(l.part); e.onmouseleave = () => hi(null); elLab.append(e);
    P[l.id] = {lab: e, dot: svgEl.querySelector('.dg-dot[data-lid="' + l.id + '"]'), line: svgEl.querySelector('.dg-lead[data-lid="' + l.id + '"]'), part: l.part, kind: 'idle'};
  });
  function put(e, s) { s = String(s == null ? '–' : s); if (e.textContent !== s) e.textContent = s; }
  function kindOf(e, k) { KINDS.forEach(c => e.classList.toggle(c, c === k)); }
  S.set = function (id, val, sub, kind) {
    kind = kind || 'ok';
    const p = P[id];
    if (p) { put(p.lab.children[1], val); put(p.lab.children[2], sub || ''); if (p.kind !== kind) { p.kind = kind; [p.lab, p.dot, p.line].forEach(e => e && kindOf(e, kind)); } }
    (rows[id] || []).forEach(e => { put(e.children[2], val); e.children[0].className = 'dot ' + kind; e.title = sub || ''; });
  };
  S.list = function (el, groups) {
    el = typeof el === 'string' ? document.querySelector(el) : el; el.classList.add('s3-list');
    groups.forEach(([g, list]) => {
      const h = document.createElement('div'); h.className = 'grp'; h.textContent = tr(g); el.append(h);
      list.forEach(([id, name, prt]) => {
        const r = document.createElement('div'); r.className = 'r'; r.innerHTML = '<i class="dot idle"></i><span class="n"></span><b data-noi18n>–</b>'; r.children[1].textContent = tr(name);
        if (prt) { r.tabIndex = 0; r.setAttribute('role', 'button'); r.onclick = () => S.focus(prt); r.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); S.focus(prt); } }; r.onmouseenter = () => hi(prt); r.onmouseleave = () => hi(null); r.dataset.part = prt; }
        (rows[id] = rows[id] || []).push(r); el.append(r);
      });
    });
  };
  const fl = {};
  S.flow = function (id, o) {
    const g = fl[id] || (fl[id] = svgEl.querySelector('#dgf-' + id)); if (!g) return;
    if (o.on != null) g.classList.toggle('on', !!o.on);
    if (o.fault != null) g.classList.toggle('fault', !!o.fault);
    if (o.speed != null) { const d = (1.6 / Math.max(.15, Math.min(4, o.speed))).toFixed(2) + 's'; if (g.style.getPropertyValue('--d') !== d) g.style.setProperty('--d', d); }
    if (o.color != null) { const c = typeof o.color === 'number' ? '#' + o.color.toString(16).padStart(6, '0') : o.color; if (g.style.getPropertyValue('--c') !== c) g.style.setProperty('--c', c); }
  };
  S.state = function (prt, kind) { svgEl.querySelectorAll('[data-part="' + prt + '"]').forEach(e => { if (e.dataset.k !== kind) { e.dataset.k = kind || ''; kindOf(e, kind); } }); };
  S.spin = function (id, on, speed) { const g = svgEl.querySelector('#dgn-' + id) || svgEl.querySelector('#dgp-' + id); if (!g) return; g.classList.toggle('on', !!on); if (speed) g.style.setProperty('--d', (1.2 / Math.max(.2, speed)).toFixed(2) + 's'); };
  S.sw = function (id, closed) { const g = svgEl.querySelector('#dgs-' + id); if (g) g.classList.toggle('closed', !!closed); };
  S.valve = function (id, kind) { const g = svgEl.querySelector('#dgv-' + id); if (g) kindOf(g, kind); };
  S.text = function (id, s) { const e = svgEl.querySelector('#dgt-' + id); if (e) put(e, s); };
  function hi(prt) {
    host.querySelectorAll('.s3-list .r').forEach(r => r.classList.toggle('hl', prt != null && r.dataset.part === prt));
    for (const k in P) { const p = P[k], h = prt != null && p.part === prt; [p.lab, p.dot, p.line].forEach(e => e && e.classList.toggle('hl', h)); }
    svgEl.querySelectorAll('[data-part]').forEach(e => e.classList.toggle('hl', prt != null && e.dataset.part === prt));
  }
  S.focus = function (prt) {
    hi(prt); clearTimeout(S._ft); S._ft = setTimeout(() => hi(null), 1800);
    host.querySelectorAll('.s3-side [data-part]').forEach(c => { if (c.dataset.part.split(' ').includes(prt)) { c.classList.remove('flash'); void c.offsetWidth; c.classList.add('flash'); } });
  };
  S.frame = S.dirtyShadow = S.goView = () => {};

  // ---- Werkzeuge
  const act = a => view.querySelector('[data-act="' + a + '"]');
  act('flow').onclick = function () { const off = view.classList.toggle('noflow'); this.setAttribute('aria-pressed', !off); };
  act('labels').onclick = function () { const off = view.classList.toggle('nolabels'); this.setAttribute('aria-pressed', !off); };
  act('panels').onclick = function () { const off = host.classList.toggle('nopanels'); this.setAttribute('aria-pressed', !off); fit(); };
  act('full').onclick = () => { if (document.fullscreenElement) document.exitFullscreen(); else if (host.requestFullscreen) host.requestFullscreen(); };
  // fit the picture into the free area with a fixed aspect ratio
  function fit() {
    const r = view.getBoundingClientRect(), aw = r.width - 24, ah = r.height - 96;
    if (aw <= 0 || ah <= 0) return;
    const s = Math.min(aw / W, ah / HT);
    box.style.width = Math.round(W * s) + 'px'; box.style.height = Math.round(HT * s) + 'px';
    box.style.setProperty('--dg-s', Math.max(.62, Math.min(1, s * 1.15)).toFixed(3));
  }
  if (window.ResizeObserver) new ResizeObserver(fit).observe(view); else window.addEventListener('resize', fit);
  setTimeout(fit, 0);
  return S;
}

window.DIAG = {stage, COL};
})();
