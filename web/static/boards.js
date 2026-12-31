/* Tile editor (page Dashboards). Works on a copy of the dashboards; only "Save" sends it to the device.
   The server checks the rules (grid, no overlapping) again (tiles.check_boards).
   sel = {b: dashboard, k: tile} or {b, x, y} (free cell, add a tile there) or null. */
const BE = (() => {
  let boards = [], grid = {cols: 4, rows: 3, max_boards: 6, name_max: 12}, types = {}, sel = null, dirty = false, busy = false, aiUrl = '';

  // ---- Regeln ----
  const hits = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
  function fits(board, k, self) {
    return k.x >= 0 && k.y >= 0 && k.w >= 1 && k.h >= 1 && k.x + k.w <= grid.cols && k.y + k.h <= grid.rows &&
      !board.tiles.some(o => o !== self && hits(o, k));
  }
  // largest size up to w x h that fits at (x, y), otherwise null
  function sizeAt(board, x, y, w, h) {
    for (const [a, b] of [[w, h], [w, 1], [1, h], [1, 1]]) if (fits(board, {x: x, y: y, w: a, h: b})) return {x: x, y: y, w: a, h: b};
    return null;
  }
  function place(board, w, h) {
    for (const [a, b] of [[w, h], [w, 1], [1, h], [1, 1]])
      for (let y = 0; y < grid.rows; y++) for (let x = 0; x < grid.cols; x++) if (fits(board, {x: x, y: y, w: a, h: b})) return {x: x, y: y, w: a, h: b};
    return null;
  }

  // ---- Anzeige ----
  const pos = k => 'grid-column:' + (k.x + 1) + '/span ' + k.w + ';grid-row:' + (k.y + 1) + '/span ' + k.h;
  const title = k => t((types[k.type] || {}).title || k.type);
  function options(from, to, cur) {
    let h = '';
    for (let i = from; i <= to; i++) h += '<option value="' + i + '"' + (i === cur ? ' selected' : '') + '>' + i + '</option>';
    return h;
  }
  function panelHtml(bi) {
    if (!sel || sel.b !== bi) return '';
    const b = boards[bi];
    if (sel.k == null)
      return '<div class="bpanel"><label>' + esc(t('Add a tile here')) + '</label><div class="btns">' + Object.keys(types).map(n =>
        '<button type="button" data-add="' + esc(n) + '">' + esc(t(types[n].title)) + '</button>').join(' ') + '</div></div>';
    const k = b.tiles[sel.k], ty = types[k.type] || {opts: {}, labels: {}};
    const num = (key, label, off, max) => '<div><label for="p_' + key + '">' + esc(t(label)) + '</label><select id="p_' + key + '" data-num="' + key + '" data-off="' + off +
      '" data-noi18n>' + options(1, max, k[key] + off) + '</select></div>';
    let h = '<div class="bpanel"><h3>' + esc(title(k)) + '</h3><div class="psel">' + num('x', 'Column', 1, grid.cols) + num('y', 'Row', 1, grid.rows) +
      num('w', 'Width', 0, grid.cols) + num('h', 'Height', 0, grid.rows);
    if (boards.length > 1)
      h += '<div><label for="p_b">' + esc(t('Dashboard')) + '</label><select id="p_b" data-noi18n>' + boards.map((o, i) =>
        '<option value="' + i + '"' + (i === bi ? ' selected' : '') + '>' + esc(o.name || (i + 1)) + '</option>').join('') + '</select></div>';
    h += '</div>';
    for (const o in ty.opts) {
      const id = 'p_o_' + esc(o), lab = esc(t((ty.labels || {})[o] || o)), v = k.opt[o];
      if (typeof ty.opts[o] === 'boolean') h += '<label class="check"><input type="checkbox" id="' + id + '" data-opt="' + esc(o) + '"' + (v ? ' checked' : '') + '> ' + lab + '</label>';
      else if ((ty.choices || {})[o]) h += '<label for="' + id + '">' + lab + '</label><select id="' + id + '" data-opt="' + esc(o) + '" data-noi18n>' + ty.choices[o].map(c =>
        '<option value="' + esc(c) + '"' + (c === v ? ' selected' : '') + '>' + esc((ty.names || {})[c] ? t(ty.names[c]) : c) + '</option>').join('') + '</select>';
      else if ((ty.long || {})[o]) h += '<label for="' + id + '">' + lab + '</label><textarea id="' + id + '" data-opt="' + esc(o) + '" rows="5" maxlength="' + ty.long[o] + '" data-noi18n>' + esc(v) + '</textarea>';
      else h += '<label for="' + id + '">' + lab + '</label><input id="' + id + '" data-opt="' + esc(o) + '" maxlength="80"' +
        (typeof ty.opts[o] === 'number' ? ' type="number" step="1"' : '') + ' value="' + esc(v) + '">';
    }
    if (ty.source === 'ai')                              // source of the AI tile: takes effect at once, for all AI tiles and the clock page
      h += '<label for="p_ai">' + esc(t('AI source (address of the AI service)')) + '</label><input id="p_ai" maxlength="200" placeholder="192.168.1.10:5035" autocapitalize="none" spellcheck="false" data-noi18n value="' +
        esc(aiUrl) + '"><div style="margin-top:8px"><button type="button" data-ai>' + esc(t('Save source')) + '</button> <span class="muted" id="p_ai_note"></span></div>';
    else if (ty.source) h += '<div style="margin-top:10px"><a href="' + esc(ty.source) + '">' + esc(t('Set up the source of this tile')) + '</a></div>';
    return h + '<div style="margin-top:10px"><button type="button" data-del>' + esc(t('Delete tile')) + '</button></div></div>';
  }
  // ---- Source of the AI tile ----
  const AI = {nourl: 'No address set', wait: 'Waiting for the AI source …', ok: 'AI source answers', stale: 'AI source answers, but its data is old', error: 'AI source does not answer'};
  async function aiState() {
    try {
      const s = await getJSON('/api/ai-status'), e = $('p_ai_note');
      if (e) e.textContent = t(AI[s.kind] || s.kind) + (s.error ? ': ' + t(s.error) : '');
      return s.kind;
    } catch (e) { return ''; }
  }
  async function saveAi() {
    const r = await postJSON('/api/app', {ai: {url: $('p_ai').value.trim()}});
    if (!r.ok) { $('p_ai_note').textContent = t('Error while saving: {e}', {e: t(r.data.msg || '?')}); return; }
    aiUrl = r.data.ai.url;
    if ($('p_ai')) $('p_ai').value = aiUrl;
    for (let i = 0; i < 8; i++) { if (await aiState() !== 'wait' || !$('p_ai')) break; await new Promise(f => setTimeout(f, 1500)); }
  }
  function boardHtml(b, bi) {
    let h = '';
    b.tiles.forEach((k, i) => {
      h += '<div class="btile' + (sel && sel.b === bi && sel.k === i ? ' sel' : '') + '" role="button" tabindex="0" data-tile="' + i + '" style="' + pos(k) + '"><b>' +
        esc(title(k)) + '</b><small data-noi18n>' + k.w + ' × ' + k.h + '</small><span class="bsize" data-size title="' + esc(t('Change size')) + '"></span></div>';
    });
    for (let y = 0; y < grid.rows; y++) for (let x = 0; x < grid.cols; x++) if (fits(b, {x: x, y: y, w: 1, h: 1}))
      h += '<button type="button" class="bcell' + (sel && sel.b === bi && sel.k == null && sel.x === x && sel.y === y ? ' sel' : '') + '" data-cell="' + x + ',' + y +
        '" style="' + pos({x: x, y: y, w: 1, h: 1}) + '" aria-label="' + esc(t('Add a tile here')) + '">+</button>';
    return '<div class="card" data-board="' + bi + '"><div class="cardhead"><input class="bname" data-name maxlength="' + grid.name_max + '" value="' + esc(b.name) + '" aria-label="' +
      esc(t('Name of the dashboard')) + '">' + (boards.length > 1 ? '<button type="button" data-delboard>' + esc(t('Delete dashboard')) + '</button>' : '') + '</div>' +
      '<div class="bgrid" style="grid-template-columns:repeat(' + grid.cols + ',minmax(0,1fr));grid-template-rows:repeat(' + grid.rows + ',minmax(0,1fr))">' + h + '</div>' + panelHtml(bi) + '</div>';
  }
  function render(focus) {
    $('boards').innerHTML = boards.map(boardHtml).join('');
    $('b_add').style.display = boards.length < grid.max_boards ? '' : 'none';
    $('b_save').disabled = $('b_undo').disabled = !dirty || busy;
    const e = focus && document.querySelector(focus);
    if (e) e.focus();
    if ($('p_ai')) aiState();
  }
  // bar with Save: fixed at the bottom, only while there is something to save or to report
  const note = m => { $('status').textContent = m ? t(m) : ''; $('b_bar').hidden = !m && !dirty; };
  function changed(focus) { dirty = true; note('Not saved yet'); render(focus); }
  const tileSel = () => '[data-board="' + sel.b + '"] [data-tile="' + sel.k + '"]';

  // change a tile if it fits -> true
  function tryChange(b, k, change) {
    const n = Object.assign({}, k, change);
    if (!fits(b, n, k)) return false;
    Object.assign(k, change);
    return true;
  }
  function remove() {
    boards[sel.b].tiles.splice(sel.k, 1); sel = null; changed();
  }

  // ---- Ziehen (Maus, Finger, Stift) ----
  function drag(ev, el, bi, i, sizing) {
    const b = boards[bi], k = b.tiles[i], r = el.parentNode.getBoundingClientRect(), x0 = ev.clientX, y0 = ev.clientY;
    const o = {x: k.x, y: k.y, w: k.w, h: k.h}, cw = r.width / grid.cols, ch = r.height / grid.rows;
    const lim = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
    let moved = false;
    el.setPointerCapture(ev.pointerId);
    el.classList.add('drag');
    const move = e => {
      const dx = Math.round((e.clientX - x0) / cw), dy = Math.round((e.clientY - y0) / ch);
      const n = sizing ? {w: lim(o.w + dx, 1, grid.cols - o.x), h: lim(o.h + dy, 1, grid.rows - o.y)}
        : {x: lim(o.x + dx, 0, grid.cols - o.w), y: lim(o.y + dy, 0, grid.rows - o.h)};
      const ok = tryChange(b, k, n);                  // if it does not fit, the tile stays at the last free place
      el.classList.toggle('no', !ok);
      if (ok) { el.style.cssText = pos(k); el.querySelector('small').textContent = k.w + ' × ' + k.h; }
      moved = k.x !== o.x || k.y !== o.y || k.w !== o.w || k.h !== o.h;
    };
    const end = e => {
      el.removeEventListener('pointermove', move); el.removeEventListener('pointerup', end); el.removeEventListener('pointercancel', end);
      if (e.type === 'pointercancel') { Object.assign(k, o); moved = false; }
      sel = {b: bi, k: i};
      if (moved) changed(tileSel()); else render(tileSel());
    };
    el.addEventListener('pointermove', move); el.addEventListener('pointerup', end); el.addEventListener('pointercancel', end);
  }

  // ---- Events (once on the container, the cards are drawn again) ----
  const boardOf = e => { const c = e.closest('[data-board]'); return c ? +c.dataset.board : -1; };
  function wire() {
    document.body.appendChild($('b_bar'));             // out of the card: its style holds fixed bars inside
    const root = $('boards');
    root.addEventListener('pointerdown', ev => {
      const el = ev.target.closest('[data-tile]');
      if (!el || ev.button || busy || !ev.isPrimary) return;
      drag(ev, el, boardOf(el), +el.dataset.tile, !!ev.target.closest('[data-size]'));
    });
    root.addEventListener('click', ev => {
      const e = ev.target, bi = boardOf(e), cell = e.closest('[data-cell]'), add = e.closest('[data-add]');
      if (bi < 0 || busy) return;
      if (cell) { const [x, y] = cell.dataset.cell.split(',').map(Number); sel = {b: bi, x: x, y: y}; render('[data-add]'); }
      else if (add) {
        const ty = types[add.dataset.add], at = sizeAt(boards[bi], sel.x, sel.y, ty.size[0], ty.size[1]);
        if (!at) return;
        boards[bi].tiles.push(Object.assign({type: add.dataset.add}, at, {opt: Object.assign({}, ty.opts)}));
        sel = {b: bi, k: boards[bi].tiles.length - 1}; changed(tileSel());
      } else if (e.closest('[data-ai]')) saveAi();
      else if (e.closest('[data-del]')) remove();
      else if (e.closest('[data-delboard]')) {
        if (boards[bi].tiles.length && !confirm(t('Delete the dashboard “{b}” with its tiles?', {b: boards[bi].name}))) return;
        boards.splice(bi, 1); sel = null; changed();
      }
    });
    root.addEventListener('keydown', ev => { if (ev.target.id === 'p_ai' && ev.key === 'Enter') { ev.preventDefault(); saveAi(); } });
    root.addEventListener('input', ev => {              // without render(): the cursor stays in the field
      const e = ev.target, bi = boardOf(e);
      if (e.id === 'p_ai') { aiUrl = e.value; return; }
      if (e.dataset.name != null) boards[bi].name = e.value;
      else if (e.dataset.opt != null) {
        const k = boards[bi].tiles[sel.k], d = types[k.type].opts[e.dataset.opt];
        k.opt[e.dataset.opt] = typeof d === 'boolean' ? e.checked : (typeof d === 'number' ? parseInt(e.value, 10) || 0 : e.value);
      } else return;
      dirty = true; note('Not saved yet'); $('b_save').disabled = $('b_undo').disabled = false;
    });
    root.addEventListener('change', ev => {
      const e = ev.target, bi = boardOf(e);
      if (!sel || sel.k == null) return;
      const b = boards[bi], k = b.tiles[sel.k];
      if (e.dataset.num) {
        if (tryChange(b, k, {[e.dataset.num]: +e.value - +e.dataset.off})) changed('#' + e.id);
        else { render('#' + e.id); note('No room there.'); }
      } else if (e.id === 'p_b') {
        const to = +e.value, at = place(boards[to], k.w, k.h);
        if (!at) { render('#p_b'); note('No room on this dashboard.'); return; }
        b.tiles.splice(sel.k, 1); boards[to].tiles.push(Object.assign(k, at));
        sel = {b: to, k: boards[to].tiles.length - 1}; changed(tileSel());
      }
    });
    root.addEventListener('keydown', ev => {
      const el = ev.target.closest('[data-tile]');
      if (!el || ev.target !== el || busy) return;
      const bi = boardOf(el), i = +el.dataset.tile, k = boards[bi].tiles[i];
      const d = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]}[ev.key];
      if (!d && !['Enter', ' ', 'Delete'].includes(ev.key)) return;
      ev.preventDefault();
      sel = {b: bi, k: i};
      if (ev.key === 'Delete') remove();
      else if (!d) render(tileSel());
      else if (tryChange(boards[bi], k, ev.shiftKey ? {w: k.w + d[0], h: k.h + d[1]} : {x: k.x + d[0], y: k.y + d[1]})) changed(tileSel());
      else { render(tileSel()); note('No room there.'); }
    });
    window.addEventListener('beforeunload', ev => { if (dirty) { ev.preventDefault(); ev.returnValue = ''; } });
  }

  // ---- Laden, Speichern ----
  async function load() {
    try {
      const d = await getJSON('/api/app');
      if (!Object.keys(types).length) wire();
      boards = d.boards; grid = d.grid; types = {}; aiUrl = (d.ai || {}).url || '';
      d.types.forEach(k => { types[k.type] = k; });
      sel = null; dirty = false; note(''); render();
    } catch (e) { note('No connection to the device'); }
  }
  async function save() {
    busy = true; $('b_save').disabled = true;
    try {
      const r = await postJSON('/api/app', {boards: boards});
      if (r.ok) { boards = r.data.boards; dirty = false; note('Saved – the display changes at once.'); }
      else $('status').textContent = t('Error while saving: {e}', {e: r.data.msg || '?'});
    } catch (e) { note('No connection to the device'); }
    busy = false; render();
  }
  function addBoard() {
    if (boards.length >= grid.max_boards) return;
    boards.push({name: 'Home ' + (boards.length + 1), tiles: []}); sel = null;
    changed('[data-board="' + (boards.length - 1) + '"] [data-name]');
  }
  return {load: load, save: save, addBoard: addBoard};
})();
