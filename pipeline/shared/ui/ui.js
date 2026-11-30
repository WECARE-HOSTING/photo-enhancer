/* Photo Enhancer review pages: one script for the three gates.

   A page is drawn from a single payload, window.PE, which the stage's generator
   writes into the page as JSON (pipeline/shared/gate.py, `frame()` and the stage's
   own fields): nothing a page shows is written in its HTML. The page keeps the
   marks in memory, turns them into the text of a file (picks.txt, rooms.md,
   gate.txt) and hands that text either to the clipboard or to the local server,
   pipeline/shared/serve.py. Both routes call the same function, so a saved file
   and a pasted one are the same bytes.

   Every word of those files that a reader parses back - the two words of the
   gate.txt grammar, its options, the inks, the catalogue's columns, the bracket
   join, picks.txt's header - comes from the payload, handed over by the Python
   that reads the file. Nothing here retypes one.

   Sections, in order: helpers, state, the server, the marks, the frame,
   selection, edit, watermark, the review mode, dialogs and the run console, keys,
   start-up.                                                                    */

(function () {
'use strict';

const PE = window.PE || (function () {
  const el = document.getElementById('pe-payload');
  try { return el ? JSON.parse(el.textContent) : null; } catch (e) { return null; }
})();
if (!PE) { document.body.textContent = 'This page has no payload.'; return; }
window.PE = PE;

const Q = new URLSearchParams(location.search);
const PAGE = PE.page;
const ITEMS = PE.items;
const ROOMS = PE.rooms;
const TOK = PE.tokens;
const N = ITEMS.length;

/* ----------------------------------------------------------------- helpers */

function add(el, kids) {
  for (const k of kids) {
    if (k == null || k === false) continue;
    if (Array.isArray(k)) add(el, k);
    else el.append(k.nodeType ? k : document.createTextNode(String(k)));
  }
  return el;
}

const PROPS = new Set(['value', 'checked', 'disabled', 'hidden', 'tabIndex', 'selected', 'open', 'type', 'readOnly']);

function h(tag, props, ...kids) {
  const el = document.createElement(tag);
  if (props) for (const k in props) {
    const v = props[k];
    if (v == null || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k === 'text') el.textContent = v;
    else if (k === 'style') el.style.cssText = v;
    else if (k === 'data') Object.assign(el.dataset, v);
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (PROPS.has(k)) el[k] = v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  return add(el, kids);
}

const $ = (sel, root) => (root || document).querySelector(sel);
const clear = el => { while (el.firstChild) el.firstChild.remove(); return el; };
const kbd = (...keys) => keys.map(k => h('kbd', { text: k }));
const MINUS = '−';

function plural(n, one, many) { return n + ' ' + (n === 1 ? one : many); }

/* 'Redo {n} {photo|photos}' with n = 3 gives 'Redo 3 photos'. */
function fill(tpl, n) {
  return tpl.replace(/\{n\}/g, n).replace(/\{([^|}]+)\|([^}]+)\}/g, (m, one, many) => (n === 1 ? one : many));
}

/* POWDER_ROOM reads 'Powder room'. The code itself stays as it is wherever it
   is a file name. */
function kindLabel(code) {
  const s = String(code).toLowerCase().replace(/_/g, ' ');
  return s ? s[0].toUpperCase() + s.slice(1) : s;
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
function when(iso) {
  const m = /^(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d)/.exec(iso || '');
  return m ? Number(m[3]) + ' ' + MONTHS[Number(m[2]) - 1] + ' ' + m[1] + ', ' + m[4] + ':' + m[5] : '';
}
function whenShort(iso) {
  const m = /^(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d)/.exec(iso || '');
  return m ? Number(m[3]) + ' ' + MONTHS[Number(m[2]) - 1] + ', ' + m[4] + ':' + m[5] : '';
}
function signed(x, digits) {
  const s = Math.abs(x).toFixed(digits);
  return (x < 0 ? MINUS : '+') + s;
}
const ratio = x => Number(x).toFixed(2) + ':1';
const one = s => String(s || '').replace(/\s+/g, ' ').trim();

/* A path relative to the page, as a URL: each segment escaped, so a file name
   with a space, a # or an accent still names its file, served or from disk. */
const url = p => String(p || '').split('/').map(encodeURIComponent).join('/');

/* A file name that loses its middle, never its end: the end is the frame
   number, and at the small size it is all that is shown, as on a contact sheet. */
function fileName(name) {
  const ext = (/\.\w+$/.exec(name) || [''])[0];
  const base = name.slice(0, name.length - ext.length);
  const tail = (/[\d\s().]*$/.exec(base) || [''])[0].trim();
  const keep = tail.length >= 2 && tail.length <= 16 ? tail.length + ext.length : Math.min(name.length, 11);
  const cut = name.length - keep;
  return h('span', { class: 'fn', title: name },
    h('span', { class: 'fn-a', text: name.slice(0, cut) }), h('span', { class: 'fn-b', text: name.slice(cut) }));
}

function photo(im, extra) {
  return h('span', Object.assign({ class: 'ph', style: '--r:' + (im.w / im.h).toFixed(4) }, extra || {}),
    h('img', { loading: 'lazy', decoding: 'async', src: url(im.src), width: im.w, height: im.h, alt: '' }));
}

/* localStorage is refused by some browsers under file://. Nothing here may
   depend on it: it only remembers how the desk was left. */
const store = {
  get(k) { try { return localStorage.getItem('pe.' + k); } catch (e) { return null; } },
  set(k, v) { try { localStorage.setItem('pe.' + k, v); } catch (e) { /* not available */ } },
};

/* The clipboard, with the two fallbacks a page opened from the disk needs: the
   old execCommand route, and failing that the text itself, selected, to copy by
   hand. A copy button that fails in silence is worse than a broken one. */
function copyText(text) {
  const legacy = () => {
    const t = h('textarea', { value: text, style: 'position:fixed;left:-9999px;top:0', 'aria-hidden': 'true' });
    document.body.append(t);
    t.select();
    let ok = false;
    try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
    t.remove();
    return ok ? Promise.resolve() : Promise.reject(new Error('blocked'));
  };
  if (navigator.clipboard && navigator.clipboard.writeText) {
    return navigator.clipboard.writeText(text).catch(legacy);
  }
  return legacy();
}

/* The generator's notes carry a little markup of their own (<b>, <code>, <br>).
   They are rebuilt here from that allow-list and nothing else - text and those
   few tags - so a note can never put a live element on the page. DOMParser's
   document runs no script and loads nothing. */
const RICH = new Set(['B', 'STRONG', 'CODE', 'EM', 'I', 'BR']);
function rich(markup) {
  const doc = new DOMParser().parseFromString('<!doctype html><body>' + String(markup || ''), 'text/html');
  const out = document.createDocumentFragment();
  (function walk(from, into) {
    from.childNodes.forEach(n => {
      if (n.nodeType === 3) into.append(n.textContent);
      else if (n.nodeType === 1 && RICH.has(n.tagName)) walk(n, into.appendChild(document.createElement(n.tagName.toLowerCase())));
      else if (n.nodeType === 1) walk(n, into);
    });
  })(doc.body, out);
  return out;
}

/* ------------------------------------------------------------------- state */

const MATS = [['black', 'Black'], ['grey', 'Grey card'], ['white', 'White']];
const SIZES = [['s', 'Small'], ['m', 'Medium'], ['l', 'Large']];
const PAGES = {
  selection: { title: 'Selection' },
  edit: { title: 'Edit' },
  watermark: { title: 'Watermark' },
};

const S = {
  mode: 'disk',      // 'served' once this page's server answers; 'gone' when served by nothing that does
  mat: 'black',
  size: 'm',
  filter: 'all',
  sel: 0,
  dirty: false,
  busy: false,       // a save or a run is in progress
  ended: false,      // the job has left this stage: the page is read-only
  review: null,      // { view, pane, before, x, zoom, peek } while the review mode is open
  running: null,     // { name, n } of the action being run
  finished: null,    // the name of the action that has just ended well
  inspOpen: true,
};

const E = {};        // the elements of the frame, by name
const TILE = [];     // the element of each photograph on the table
const FILM = [];     // and in the filmstrip

/* Which files hold marks the page has not handed over yet. */
const DIRTY = new Set();
function setDirty(v, file) {
  file = file || (PAGE === 'selection' ? PE.files.picks : PE.files.gate);
  if (v) DIRTY.add(file); else DIRTY.delete(file);
  S.dirty = DIRTY.size > 0;
  if (E.unsaved) {
    E.unsaved.hidden = !S.dirty || S.ended;
    E.unsaved.textContent = 'Not saved yet: ' + Array.from(DIRTY).join(', ');
  }
}

/* The address carries the state that is worth returning to: a reload after a
   run comes back to the same photograph, on the same mat. The server's token,
   ?t=, is left as it was. */
function syncUrl() {
  const q = new URLSearchParams(location.search);
  const put = (k, v) => { if (v == null || v === '') q.delete(k); else q.set(k, v); };
  put('mat', S.mat);
  put('sel', N ? S.sel + 1 : null);
  put('review', S.review ? S.sel + 1 : null);
  put('view', S.review && PAGE === 'edit' ? S.review.view : null);
  put('pane', S.review && PAGE === 'edit' && S.review.view !== 'sbs' ? S.review.pane : null);
  put('filter', S.filter === 'all' ? null : S.filter);
  q.delete('help');
  try { history.replaceState(null, '', location.pathname + '?' + q.toString()); } catch (e) { /* file:// may refuse */ }
}

function setMat(m, keep) {
  if (!MATS.some(x => x[0] === m)) return;
  S.mat = m;
  document.documentElement.dataset.mat = m;
  const name = MATS.find(x => x[0] === m)[1];
  document.querySelectorAll('.wedge button').forEach(b => b.setAttribute('aria-checked', String(b.dataset.mat === m)));
  document.querySelectorAll('.matsw-l b').forEach(b => { b.textContent = name; });
  if (keep) { store.set('mat', m); syncUrl(); }
}

function matSwitch() {
  return h('div', { class: 'matsw' },
    h('span', { class: 'matsw-l' }, h('span', { text: 'Mat ' }), h('b')),
    h('div', { class: 'wedge', role: 'radiogroup', 'aria-label': 'Mat behind the photographs' },
      MATS.map(([id, name]) => h('button', {
        type: 'button', role: 'radio', title: name + ' mat', 'aria-label': name, data: { mat: id },
        onclick: () => setMat(id, true),
      }))),
    kbd('M'));
}

function setSize(s, keep) {
  if (!SIZES.some(x => x[0] === s)) return;
  S.size = s;
  document.documentElement.dataset.size = s;
  const tile = { s: 128, m: 196, l: 300 }[s];
  /* Large on the edit page is the size to judge an edit at: a row as tall as the
     window allows, and the rail folds into the room menu to give the panes its
     width (ui.css). */
  const pane = { s: '200px', m: '320px', l: PAGE === 'edit' ? 'max(480px, calc(100vh - ' + (S.mode !== 'served' ? 326 : 262) + 'px))' : '480px' }[s];
  document.documentElement.style.setProperty('--tile', tile + 'px');
  document.documentElement.style.setProperty('--pane-h', pane);
  if (E.sizes) E.sizes.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.size === s)));
  if (keep) store.set('size.' + PAGE, s);
  layoutSheet();
}

/* -------------------------------------------------------------- the server

   Everything the page says to the local server goes through this one object,
   and each method is one endpoint of serve.py:

     probe()             GET  /_gate/state    is this page's server there, what can it do
     save(name, text)    POST /_gate/save     write the action's file, run nothing
     run(name, text)     POST /_gate/run      write the file, start the command
     stream(id, ...)     GET  /_gate/stream   the command's output, line by line
     cancel(id)          POST /_gate/cancel   stop the run

   Every POST carries the token the server printed (the page's ?t=) and, except
   a cancel, the generation of the page it came from: a page drawn before the
   last run finished is answered 409 instead of overwriting newer work. The page
   never names a file or a command - it names an action, and the server's
   registry decides the rest.                                                   */

const Server = (function () {
  const token = Q.get('t') || '';
  let gen = 0;

  function headers(withGen) {
    const out = { 'Content-Type': 'application/json', 'X-Gate-Token': token };
    if (withGen) out['X-Gate-Gen'] = String(gen);
    return out;
  }

  /* { ok, status, ...the server's answer }, never a throw: a refusal is shown
     to the person, not swallowed. */
  async function post(path, body, withGen) {
    let r;
    try {
      r = await fetch(path, { method: 'POST', headers: headers(withGen), body: JSON.stringify(body) });
    } catch (e) {
      return { ok: false, status: 0, error: 'The server did not answer. Is it still running in the terminal that started it?' };
    }
    let out = {};
    try { out = await r.json(); } catch (e) { out = {}; }
    if (typeof out.gen === 'number' && r.ok) gen = out.gen;
    return Object.assign({}, out, { ok: r.ok, status: r.status, error: r.ok ? '' : (out.error || 'error ' + r.status) });
  }

  return {
    async probe() {
      if (!/^https?:$/.test(location.protocol)) return { on: false, why: 'disk' };
      try {
        const r = await fetch('/_gate/state', { cache: 'no-store' });
        if (!r.ok) return { on: false, why: 'gone' };
        const s = await r.json();
        if (!s || !Array.isArray(s.actions)) return { on: false, why: 'gone' };
        gen = s.gen;
        return { on: true, actions: s.actions, running: s.running, closed: !!s.closed };
      } catch (e) {
        /* Served over http, but not by this page's server: a session that has
           ended, or a plain file server. Not "opened from disk" either. */
        return { on: false, why: 'gone' };
      }
    },
    save(name, text) { return post('/_gate/save', text == null ? { action: name } : { action: name, text }, true); },
    run(name, text) { return post('/_gate/run', text == null ? { action: name } : { action: name, text }, true); },
    stream(id, from, onLine, onEnd) {
      const es = new EventSource('/_gate/stream?run=' + encodeURIComponent(id) + '&from=' + (from || 0));
      let over = false;
      es.addEventListener('line', e => onLine(e.data));
      es.addEventListener('end', e => {
        over = true;
        es.close();
        let d = {};
        try { d = JSON.parse(e.data); } catch (x) { d = {}; }
        if (typeof d.gen === 'number') gen = d.gen;
        onEnd(d);
      });
      /* After an action that ends the session the server stops answering a
         second after the `end` event, which is the expected ending. Before
         `end`, a dropped stream means the page lost the server. */
      es.onerror = () => { if (over) return; over = true; es.close(); onEnd({ lost: true }); };
      return { close() { over = true; es.close(); } };
    },
    cancel(id) { return post('/_gate/cancel', { run: id }, false); },
  };
})();

/* --------------------------------------------------------------- the marks

   What the human has decided, per photograph, and the text of the files those
   decisions become. Nothing below touches the page.                           */

const ROOM = {};
ROOMS.forEach(r => { ROOM[r.id] = r; });

/* selection: picks.txt pre-ticks the sheet and its notes come back under their
   photographs (cull.py, apply_picks) */
const pick = ITEMS.map(it => !!it.picked);
const roomOf = ITEMS.map(it => it.room);       // where each photograph is filed now
const why = ITEMS.map(it => it.note || '');

/* edit and watermark: gate.txt pre-fills the marks */
const OPT_TOKENS = PAGE === 'watermark' ? [TOK.inkDark, TOK.inkLight, TOK.glowOn] : [];
const redo = ITEMS.map(() => false);
const text = ITEMS.map(() => '');
const opt = ITEMS.map(() => '');               // watermark: '' or one of OPT_TOKENS

(PE.prefill || []).forEach(m => {
  const i = ITEMS.findIndex(it => it.name === m.name);
  if (i < 0) return;
  redo[i] = !!m.redo && hasResult(i);
  text[i] = m.text || '';
  opt[i] = OPT_TOKENS.includes(m.opt) ? m.opt : '';
});

function hasResult(i) { return PAGE !== 'edit' || !!ITEMS[i].b; }
const isMoved = i => roomOf[i] !== ITEMS[i].room;
const redFlags = it => (it.flags || []).length;
const ROOM_RE = TOK.roomRe ? new RegExp(TOK.roomRe) : null;

/* Every room on the page, plus any invented since it was drawn. In page order,
   so the list reads the same under every photograph. */
function roomsInPlay() {
  const out = ROOMS.map(r => r.id);
  roomOf.forEach(r => { if (!out.includes(r)) out.push(r); });
  return out;
}

/* The lowest index this kind of room does not use yet, by the room pattern the
   catalogue reads. Asking for a new room twice gives two rooms; to put two
   photographs in the same new room, send the first and then choose that room by
   name for the second. */
function nextFree(kind) {
  const used = new Set();
  roomsInPlay().forEach(r => {
    const m = ROOM_RE.exec(r);
    if (m && m[1] === kind) used.add(Number(m[2]));
  });
  let n = 1;
  while (used.has(n)) n++;
  return kind + '_' + String(n).padStart(2, '0');
}

function tally() {
  const per = {};
  let total = 0, over = 0;
  if (PAGE === 'selection') {
    pick.forEach((p, i) => { if (p) { per[roomOf[i]] = (per[roomOf[i]] || 0) + 1; total++; } });
    ROOMS.forEach(r => { over += Math.max(0, (per[r.id] || 0) - r.slots); });
  } else {
    redo.forEach((p, i) => { if (p) { per[ITEMS[i].room] = (per[ITEMS[i].room] || 0) + 1; total++; } });
  }
  return { per, total, over };
}

/* picks.txt, in gate.picks' grammar. The order is the page's, which is the
   order the photographer walked the property, and it becomes the order of the
   gallery. */
function picksText() {
  const lines = [];
  ITEMS.forEach((it, i) => {
    if (!pick[i]) return;
    const name = (it.bracket || [it.file]).join(TOK.bracketJoin);
    const note = one(why[i]);
    lines.push(note ? name + '   # ' + note : name);
  });
  return PE.picksHeader + lines.join('\n') + '\n';
}

/* rooms.md is never composed here: it is the catalogue the page was handed,
   with the changed cells rewritten in place. rooms.py owns the format; the page
   only knows which cell is which, because rooms.py told it (TOK.columns, TOK.col).
   A moved photograph gets its room code, its index and the manual source
   together: that is the row the catalogue honours as a person's, number and all,
   so "+ new KITCHEN" stays KITCHEN_02 through the re-cut. 'Seen' is left alone on
   purpose: it records what the last check saw, and the gap between it and
   'Room' is what proves the change was a human's. Returns [text, rows changed]. */
function catalogText() {
  const want = {};
  ITEMS.forEach((it, i) => (it.bracket || [it.file]).forEach(f => { want[f] = roomOf[i]; }));
  const col = TOK.col;
  let changed = 0;
  const out = PE.catalog.split('\n').map(line => {
    if (!line.startsWith('|') || !line.endsWith('|')) return line;
    const cells = line.slice(1, -1).split('|');
    if (cells.length !== TOK.columns) return line;
    if (cells.every(c => /^[-: ]*$/.test(c))) return line;
    const to = want[cells[col.file].trim().replace(/^`|`$/g, '')];
    if (!to) return line;
    const m = ROOM_RE.exec(to);
    if (!m || (cells[col.room].trim() === m[1] && cells[col.index].trim() === m[2])) return line;
    const put = (k, v) => { cells[k] = ' ' + v.padEnd(Math.max(cells[k].length - 2, v.length)) + ' '; };
    put(col.room, m[1]); put(col.index, m[2]); put(col.source, TOK.manual);
    changed++;
    return '|' + cells.join('|') + '|';
  }).join('\n');
  return [out, changed];
}

const movedCount = () => ITEMS.reduce((n, it, i) => n + (isMoved(i) ? 1 : 0), 0);

/* gate.txt, in gate.parse's grammar: 'redo NAME # sentence' sends a photo back,
   'note NAME # sentence' keeps the sentence and sends nothing. On the watermark
   page the ink choice rides at the end of the sentence, as a token. */
function markLines() {
  const out = [];
  ITEMS.forEach((it, i) => {
    let note = one(text[i]);
    if (opt[i]) note = (note ? note + ' ' : '') + opt[i];
    if (!redo[i] && !note) return;
    const head = (redo[i] ? TOK.redo : TOK.note) + ' ' + it.name;
    out.push(note ? head.padEnd(33) + '# ' + note : head);
  });
  return out;
}

function gateText() {
  return PE.gateHeader + '\n' + markLines().join('\n') + '\n';
}

/* What the server writes, per file. The same functions the copy buttons call. */
const FILE_TEXT = {};
if (PE.files.picks) FILE_TEXT[PE.files.picks] = picksText;
if (PE.files.rooms) FILE_TEXT[PE.files.rooms] = () => catalogText()[0];
if (PE.files.gate) FILE_TEXT[PE.files.gate] = gateText;

const dataLines = t => t.split('\n').filter(l => l.trim() && !l.trim().startsWith('#')).length;

/* A marked photograph with no sentence does not run. Only the edit page asks
   for a sentence: on the watermark page the mark alone is the instruction. */
const needsText = i => PAGE === 'edit' && redo[i] && !one(text[i]);

/* The photographs with no result: on the edit page they are on the table with
   an empty pane; on the watermark page they have no mark to show, and the
   generator lists them. */
const missing = () => (PAGE === 'edit' ? ITEMS.filter(it => !it.b).map(it => it.name) : (PE.missing || []));

/* Approving a job with photographs still marked would throw that rework away,
   and a job with a photograph that has no result cannot go on. */
function blocked() {
  if (redo.some(Boolean)) return 'Clear the marks or send them first';
  if (missing().length) return PAGE === 'watermark' ? 'A photo still has no mark' : 'A photo still has no result';
  return '';
}

/* --------------------------------------------------------------- the frame

   Header, the band a page opened from the disk shows, the rail of rooms, the
   table (the mat), the inspector and the bar. The same on the three pages; what
   differs is what a photograph looks like on the table and what the inspector
   says about it, and those live in the page sections further down.            */

const BUILD = {}, PAINT = {}, INSPECT = {}, SYNC = {};
const paintTile = i => PAINT[PAGE](i);
const syncInsp = () => SYNC[PAGE]();
const MOD = /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘' : 'Ctrl ';

const FILTERS = {
  selection: [['all', 'All'], ['picked', 'Picked'], ['flagged', 'Flagged']],
  edit: [['all', 'All'], ['marked', 'Marked'], ['retouched', 'Retouched']],
  watermark: [['all', 'Photos'], ['dark', 'Dark ink'], ['light', 'Light ink'], ['glow', 'With glow'], ['marked', 'Marked']],
}[PAGE];

function matches(i, f) {
  const it = ITEMS[i];
  switch (f) {
    case 'picked': return pick[i];
    case 'flagged': return redFlags(it) > 0;
    case 'marked': return redo[i] || !!one(text[i]) || !!opt[i];
    case 'retouched': return doneReqs(it).length > 0;
    case 'dark': return it.ink === PE.inks.dark;
    case 'light': return it.ink === PE.inks.light;
    case 'glow': return !!it.glow;
    default: return true;
  }
}

function buildHead() {
  /* once the job has left this stage, the header shows where it went */
  const now = PE.stages.findIndex(s => s.id === PE.stage) + (S.ended ? 1 : 0);
  return h('header', { class: 'head' },
    h('div', { class: 'job' },
      h('span', { class: 'job-n', text: 'Job ' + PE.job.number }),
      h('span', { class: 'job-d', text: PE.job.delivery, title: PE.job.folder })),
    h('ol', { class: 'stages', 'aria-label': 'Stages of the job' }, PE.stages.map((s, k) =>
      h('li', { class: 'stage' + (k < now ? ' is-done' : k === now ? ' is-now' : ''), 'aria-current': k === now ? 'step' : null },
        h('span', { class: 'stage-n', text: String(k + 1) }), h('span', { class: 'stage-l', text: s.label })))),
    h('div', { class: 'head-r' }, matSwitch(),
      h('button', { class: 'btn btn-quiet btn-sm', type: 'button', onclick: () => openHelp() }, 'Keys', kbd('?'))));
}

/* A page with no server to talk to says so, instead of looking broken, and
   gives the way back to a served page: the command, and the launcher beside the
   page when the generator wrote one (only on a Mac). */
function paintBand() {
  const b = clear(E.band);
  b.className = 'band';
  if (S.ended) {
    b.classList.add('band-end');
    b.hidden = false;
    b.append(h('p', { class: 'band-t' }, h('b', { text: 'This job has left the ' + PAGES[PAGE].title.toLowerCase() + ' stage. ' }),
      'The page is read-only now: nothing on it writes or runs any more.'));
    return;
  }
  b.hidden = S.mode === 'served';
  if (b.hidden) return;
  const code = h('code', { text: PE.commands.open });
  const btn = h('button', { class: 'btn btn-sm', type: 'button' }, h('span', { text: 'Copy command' }));
  btn.addEventListener('click', () => {
    /* With the newline: pasted into the terminal it runs, instead of waiting
       for a return nobody realises is missing. */
    copyText(PE.commands.open + '\n').then(
      () => { flash(btn, 'Copied'); say('Command copied. Paste it into the terminal.'); },
      () => {
        const r = document.createRange();
        r.selectNodeContents(code);
        const s = getSelection();
        s.removeAllRanges();
        s.addRange(r);
        say('The browser blocked the copy. The command is selected: press ' + MOD + 'C.');
      });
  });
  const launcher = PE.files.launcher
    ? ['To get the buttons back, double-click ', h('b', { text: PE.files.launcher }), ' in this folder, or run:']
    : 'To get the buttons back, run:';
  const lead = S.mode === 'gone'
    ? [h('b', { text: 'The server that opened this page is not answering. ' }),
      'The one-click buttons are off; the copy buttons do the same work. Copy, paste into the file beside this page, run the command. ']
    : [h('b', { text: 'This page was opened from disk, so its buttons are off. ' }),
      'They talk to the local server. ("Copy instead" still does the same work by hand.) '];
  b.append(h('p', { class: 'band-t' }, lead, launcher), h('div', { class: 'band-c' }, code, btn));
}

/* ---- the rail */

const RAIL = {};

function railRow(id, isNew) {
  if (RAIL[id]) return RAIL[id];
  const n = h('span', { class: 'rail-n' });
  const btn = h('button', { class: 'rail-row' + (isNew ? ' is-new' : ''), type: 'button', onclick: () => jumpRoom(id) },
    h('span', { class: 'rail-name', text: id }), n);
  const li = h('li', null, btn);
  E.railList.append(li);
  RAIL[id] = { btn, n, li };
  return RAIL[id];
}

function buildRail() {
  E.railList = h('ul', { class: 'rail-list' });
  E.railFacts = h('div', { class: 'rail-facts' });
  const nav = h('nav', { class: 'rail', 'aria-label': 'Rooms' },
    h('div', { class: 'rail-h' }, 'Rooms', h('span', { class: 'cond', text: ROOMS.length + ', ' + plural(N, 'photo', 'photos') })),
    E.railList, E.railFacts);
  let kind = null;
  ROOMS.forEach(r => {
    if (kind !== null && r.kind !== kind) E.railList.append(h('li', { class: 'rail-gap', 'aria-hidden': 'true' }));
    kind = r.kind;
    railRow(r.id, false);
  });
  return nav;
}

/* ---- the desk: tools above, the table under them */

function buildDesk() {
  E.filters = h('div', { class: 'seg', role: 'group', 'aria-label': 'Show' }, FILTERS.map(([id, name]) =>
    h('button', { type: 'button', data: { f: id }, onclick: () => setFilter(id) }, name, h('b'))));
  E.sizes = h('div', { class: 'seg', role: 'group', 'aria-label': 'Size of the photographs' }, SIZES.map(([id, name]) =>
    h('button', { type: 'button', data: { size: id }, onclick: () => setSize(id, true),
      title: PAGE === 'edit' && id === 'l' ? 'Large: each row as big as the window allows, to judge the edit. The rooms move to the menu on the left.' : name + ' photographs' }, name[0])));
  E.roomSel = h('select', { class: 'roomsel', 'aria-label': 'Jump to a room', onchange: e => jumpRoom(e.target.value) });
  E.tools = h('div', { class: 'tools' },
    E.roomSel, E.filters, kbd('F'),
    h('span', { class: 'tools-sp' }),
    PAGE === 'watermark' ? h('span', { class: 'tools-l', text: 'Corner at true pixels: 1 image pixel is 1 screen pixel' }) : [h('span', { class: 'tools-l', text: 'Size' }), E.sizes, kbd(MINUS), kbd('+')]);
  E.warn = h('div', { class: 'warnrow', hidden: true, role: 'alert' });
  E.table = h('div', { class: 'table', tabIndex: 0, role: 'listbox', 'aria-label': 'Photographs' });
  E.empty = h('div', { class: 'empty', hidden: true }, 'No photograph matches this filter. ',
    h('button', { class: 'btn btn-sm', type: 'button', onclick: () => setFilter('all') }, 'Show all'));
  return h('main', { class: 'desk' }, E.tools, E.warn, E.table);
}

function setFilter(f) {
  if (!FILTERS.some(x => x[0] === f)) return;
  S.filter = f;
  E.filters.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.f === f)));
  applyFilter();
  syncUrl();
}

function applyFilter() {
  let any = false;
  ITEMS.forEach((it, i) => { const on = matches(i, S.filter); TILE[i].hidden = !on; if (FILM[i]) FILM[i].hidden = !on; any = any || on; });
  E.table.querySelectorAll('.room').forEach(sec => { sec.hidden = !sec.querySelector('[data-i]:not([hidden])'); });
  E.table.querySelectorAll('.kind').forEach(sec => { sec.hidden = !sec.querySelector('.room:not([hidden])'); });
  E.empty.hidden = any || !N;
  layoutSheet();
  if (any && TILE[S.sel].hidden) select(visible()[0], { still: true });
}

/* The contact sheet packs: a room takes only the columns its photographs need,
   so three bathrooms of one photo each share a row instead of taking three. The
   order never changes, only how much of a row a room uses. */
const TILE_W = { s: 128, m: 196, l: 300 };
function layoutSheet() {
  if (!E.sheet) return;
  const gap = 16;
  const w = E.table.clientWidth - 40;
  const cols = Math.max(1, Math.floor((w + gap) / (TILE_W[S.size] + gap)));
  E.sheet.style.setProperty('--cols', String(cols));
  E.sheet.style.setProperty('--colw', ((w - (cols - 1) * gap) / cols).toFixed(2) + 'px');
  E.sheet.querySelectorAll('.kind').forEach(k => {
    let sum = 0;
    k.querySelectorAll('.room').forEach(r => {
      const n = r.querySelectorAll('.tile:not([hidden])').length;
      const span = Math.min(Math.max(n, 1), cols);
      r.style.setProperty('--span', String(span));
      if (n) sum += span;
    });
    k.style.setProperty('--span', String(Math.min(cols, Math.max(sum, 1))));
  });
}

const visible = () => ITEMS.map((it, i) => i).filter(i => !TILE[i].hidden);

/* At the large size an edit row is about as tall as the table: it is brought in
   whole, from its top, rather than just far enough to touch the edge. */
const tallRows = () => PAGE === 'edit' && S.size === 'l';

/* ---- which photograph is under the hand */

function select(i, o) {
  o = o || {};
  if (i == null || i < 0 || i >= N) return;
  const was = S.sel;
  S.sel = i;
  if (TILE[was]) { TILE[was].classList.remove('is-sel'); TILE[was].setAttribute('aria-selected', 'false'); }
  TILE[i].classList.add('is-sel');
  TILE[i].setAttribute('aria-selected', 'true');
  E.table.setAttribute('aria-activedescendant', TILE[i].id);
  if (!o.still && !S.review) TILE[i].scrollIntoView({ block: tallRows() ? 'start' : 'nearest' });
  if (S.review && was !== i) S.review.peek = null;
  paintInspector();
  if (S.review) paintReview();
  spy();
  syncUrl();
}

function step(d) {
  const v = visible();
  if (!v.length) return;
  const k = v.indexOf(S.sel);
  select(v[Math.max(0, Math.min(v.length - 1, (k < 0 ? 0 : k + d)))]);
}

/* Up and down go by what is above and below on the table, whatever the room. */
function stepRow(dir) {
  const v = visible();
  if (!v.length) return;
  const rects = v.map(i => { const r = TILE[i].getBoundingClientRect(); return { i, x: r.left + r.width / 2, y: r.top }; });
  const cur = rects.find(r => r.i === S.sel) || rects[0];
  const cand = rects.filter(r => (dir > 0 ? r.y > cur.y + 4 : r.y < cur.y - 4));
  if (!cand.length) return;
  const rowY = dir > 0 ? Math.min(...cand.map(r => r.y)) : Math.max(...cand.map(r => r.y));
  const row = cand.filter(r => Math.abs(r.y - rowY) < 4).sort((a, b) => Math.abs(a.x - cur.x) - Math.abs(b.x - cur.x));
  select(row[0].i);
}

function jumpRoom(id, o) {
  const sec = Array.from(E.table.querySelectorAll('.room')).find(s => s.dataset.room === id);
  const first = ITEMS.findIndex((it, i) => it.room === id && !TILE[i].hidden);
  if (sec && !sec.hidden) {
    sec.scrollIntoView({ block: 'start' });
    if (first >= 0) select(first, { still: true });
  } else if (first >= 0) {
    /* a sheet with no headings: the room starts at its first photograph */
    select(first, { still: true });
    TILE[first].scrollIntoView({ block: 'start' });
  } else {
    /* a room invented on this page has no heading yet: go to what was sent there */
    const k = roomOf.findIndex((r, i) => r === id && !TILE[i].hidden);
    if (k >= 0) select(k);
  }
  if (!(o && o.keep)) E.table.focus({ preventScroll: true });
}

function stepRoom(d) {
  const ids = ROOMS.map(r => r.id).filter(id => ITEMS.some((it, i) => it.room === id && !TILE[i].hidden));
  const k = ids.indexOf(ITEMS[S.sel].room);
  const to = ids[Math.max(0, Math.min(ids.length - 1, k + d))];
  if (to) jumpRoom(to);
}

/* The rail follows the table, not the other way round: it answers "where am I".
   While the photograph under the hand is in view, that is its room; once the
   wheel has carried it away, it is the room at the top of the table. */
let spyQueued = false;
function spy() {
  if (spyQueued || !N) return;
  spyQueued = true;
  requestAnimationFrame(() => {
    spyQueued = false;
    const box = E.table.getBoundingClientRect();
    const top = box.top + 110;
    let now = null;
    const sel = TILE[S.sel], r = sel && !sel.hidden ? sel.getBoundingClientRect() : null;
    if (r && r.bottom > box.top + 90 && r.top < box.bottom) now = ITEMS[S.sel].room;
    if (!now) E.table.querySelectorAll('.room:not([hidden])').forEach(sec => { if (sec.getBoundingClientRect().top <= top) now = sec.dataset.room; });
    if (!now && PAGE === 'watermark') { const k = visible().find(i => TILE[i].getBoundingClientRect().bottom > top); if (k != null) now = ITEMS[k].room; }
    if (!now) { const f = E.table.querySelector('.room:not([hidden])'); now = f ? f.dataset.room : null; }
    Object.keys(RAIL).forEach(id => RAIL[id].btn.classList.toggle('is-now', id === now));
    if (now && E.roomSel.value !== now) E.roomSel.value = now;
  });
}

/* ---- the counters, everywhere they appear */

const QUOTA = {};      // the counter in each room heading

function paintCounts() {
  const t = tally();
  const ids = roomsInPlay();
  ids.forEach(id => {
    const r = ROOM[id];
    const n = t.per[id] || 0;
    const row = railRow(id, !r);
    let label, hot = false, title = '';
    if (PAGE === 'selection') {
      label = r ? n + '/' + r.slots : String(n);
      hot = !!r && n > r.slots;
      title = r ? (hot ? (n - r.slots) + ' over its share of the quota' : n + ' picked of ' + plural(r.slots, 'slot', 'slots'))
        : 'A room made on this page. Its share of the quota is cut when you save and re-cut.';
    } else {
      label = n + ' of ' + r.photos;
      hot = n > 0;
      title = n ? plural(n, 'photo', 'photos') + ' sent back' : 'Nothing sent back';
    }
    row.n.textContent = label;
    row.n.classList.toggle('is-over', hot);
    row.btn.title = title;
    if (QUOTA[id]) {
      QUOTA[id].textContent = PAGE === 'selection' ? label + ' picked' : (n ? n + ' sent back' : 'none sent back');
      QUOTA[id].classList.toggle('is-over', hot);
    }
  });
  /* a room that was invented and then emptied leaves the rail again */
  Object.keys(RAIL).forEach(id => { RAIL[id].li.hidden = !ids.includes(id); });

  /* The menu that stands in for the rail when the rail folds away (a narrow
     window, or the large size on the edit page) carries the same counters. */
  ids.forEach(id => {
    let o = Array.from(E.roomSel.options).find(x => x.value === id);
    if (!o) o = E.roomSel.appendChild(h('option', { value: id }));
    o.textContent = id + ' ' + RAIL[id].n.textContent;
  });
  Array.from(E.roomSel.options).forEach(o => { o.hidden = !ids.includes(o.value); });

  E.filters.querySelectorAll('button').forEach(b => {
    b.querySelector('b').textContent = String(ITEMS.reduce((k, it, i) => k + (matches(i, b.dataset.f) ? 1 : 0), 0));
  });

  clear(E.counts);
  if (PAGE === 'selection') {
    E.counts.append(h('span', { class: 'count' }, h('b', { text: String(t.total) }), 'of ' + PE.delivery.quota.slots + ' picked'),
      h('span', { class: 'count-over', hidden: !t.over, text: t.over + ' over quota' }));
  } else {
    E.counts.append(h('span', { class: 'count' }, h('b', { text: String(t.total) }), 'sent back, of ' + N));
  }

  const gone = missing();
  E.warn.hidden = !gone.length;
  if (gone.length && PAGE === 'edit') {
    clear(E.warn).append(h('span', null, h('b', { text: plural(gone.length, 'photo has', 'photos have') + ' no result yet: ' }),
      gone.join(', ') + '. Approve stays off until every photo has one. To retry only those, run '), h('code', { text: PE.commands.retry }));
  } else if (gone.length) {
    clear(E.warn).append(h('span', null, h('b', { text: plural(gone.length, 'photo has', 'photos have') + ' no mark yet, so ' + (gone.length === 1 ? 'it is' : 'they are') + ' not on this page: ' }),
      gone.join(', ') + '. Approve stays off until every photo has one. Marking is free: run '), h('code', { text: PE.commands.retry }));
  }
  paintBar();
}

/* ---- the bar */

const BTN = {};
let BUTTONS = [];
let ACTIONS = [];      // what the server offers, named the way this page names it

function say(msg, fresh) {
  clear(E.say);
  E.say.classList.toggle('is-new', fresh !== false);
  if (typeof msg === 'string') E.say.textContent = msg; else add(E.say, [msg]);
}

function flash(btn, label) {
  const was = btn.firstChild.textContent;
  btn.firstChild.textContent = label;
  setTimeout(() => { btn.firstChild.textContent = was; paintBar(); }, 1600);
}

function buildBar() {
  E.counts = h('div', { class: 'counts' });
  E.unsaved = h('span', { class: 'unsaved', hidden: true, text: 'Not saved yet' });
  E.btns = h('div', { class: 'btns' });
  E.say = h('div', { class: 'say', role: 'status', 'aria-live': 'polite' });
  return h('footer', { class: 'bar' }, E.counts, E.unsaved, E.btns, E.say);
}

function copyOut(id, textOf, done) {
  const t = textOf();
  copyText(t).then(
    () => { flash(BTN[id], 'Copied'); done(t); },
    () => { copyByHand(t); say('The browser blocked the copy. The text is in the box: copy it by hand.'); });
}

/* The server's list of actions is the contract - what runs, what it writes,
   how it ends. The payload adds how this page names each one on its button
   ("Redo 3 photos", "Redoing 3 photos", "Redone") and the role it plays here. */
const NAMING = ['label', 'idle', 'doing', 'done', 'role', 'count', 'paid', 'needs'];
function mergeActions(server) {
  const extra = {};
  (PE.actions || []).forEach(a => { extra[a.name] = a; });
  return server.map(a => {
    const out = Object.assign({}, a);
    const x = extra[a.name] || {};
    NAMING.forEach(k => { if (x[k] != null) out[k] = x[k]; });
    out.doing = out.doing || out.label;
    out.done = out.done || out.label;
    return out;
  });
}
const byRole = role => ACTIONS.find(a => a.role === role);

/* The buttons of this page, for this mode. A served page gets one button per
   action the server offers, and keeps the clipboard ones folded away: they
   still work, and they are still the same text. */
function buildButtons() {
  const served = S.mode === 'served';
  const file = PAGE === 'selection' ? PE.files.picks : PE.files.gate;
  const clip = [];
  const edits = [];

  if (PAGE === 'selection') {
    clip.push({ id: 'copy_picks', label: () => 'Copy picks', go: () => !served,
      run: () => copyOut('copy_picks', picksText, t => { setDirty(false); say(h('span', null, plural(dataLines(t), 'line', 'lines') + ' copied. Paste over ', h('code', { text: PE.files.picks }), ' beside this page, then run ', h('code', { text: PE.commands.develop }))); }) });
    clip.push({ id: 'copy_rooms', label: () => 'Copy ' + PE.files.rooms + ' (' + movedCount() + ')', show: () => movedCount() > 0,
      run: () => copyOut('copy_rooms', () => catalogText()[0], () => { setDirty(false, PE.files.rooms); say(h('span', null, plural(catalogText()[1], 'row', 'rows') + ' changed. Paste over ', h('code', { text: PE.files.rooms }), ', then run ', h('code', { text: PE.commands.recut }))); }) });
    edits.push({ id: 'clear', label: () => 'Clear', off: () => (pick.some(Boolean) ? '' : 'Nothing is picked'), run: () => setAllPicks(false) });
    edits.push({ id: 'fill', label: () => 'Fill to quota', title: 'Top-ranked, unflagged, one per angle, up to each room\'s share. From the measurements alone: it has not looked at the pictures.', run: fillQuota });
  } else {
    clip.push({ id: 'copy_marks', label: () => 'Copy marks', go: () => !served && markLines().length > 0,
      run: () => copyOut('copy_marks', gateText, () => {
        const n = markLines().length;
        setDirty(false);
        say(n ? h('span', null, plural(n, 'line', 'lines') + ' copied. Paste into ', h('code', { text: file }), ' replacing everything (' + MOD + 'A, ' + MOD + 'V, ' + MOD + 'S), then run ', h('code', { text: PE.commands.rework }))
          : 'Nothing is marked. Copied anyway: the file ends up empty.');
      }) });
    clip.push({ id: 'copy_approve', label: () => 'Copy approve command', go: () => !served && !markLines().length && !blocked(), off: blocked,
      run: () => copyOut('copy_approve', () => PE.commands.approve + '\n', () => say('Command copied. Paste it into the terminal to send the job on.')) });
    edits.push({ id: 'clear', label: () => 'Clear', off: () => (redo.some(Boolean) ? '' : 'Nothing is marked'), run: () => setAllRedo(false) });
  }

  const acts = (served ? ACTIONS : []).map(a => ({
    id: 'act_' + a.name, action: a,
    label: () => actionLabel(a),
    tone: a.tone,
    off: () => actionOff(a),
    title: a.note || a.cmd || '',
    /* while it runs, its button brings the console back */
    run: () => (S.running && S.running.name === a.name && a.cmd ? showConsole() : ask(a.name)),
  }));

  clear(E.btns);
  const save = served && byRole('save');
  const hot = save ? ['act_' + save.name] : ['copy_picks', 'copy_marks'];
  const mk = d => {
    const b = h('button', { class: 'btn', type: 'button', onclick: () => { if (!b.disabled) d.run(); } }, h('span', { text: d.label() }));
    if (hot.includes(d.id)) b.append(kbd(MOD + 'S')[0]);
    BTN[d.id] = b;
    return b;
  };
  BUTTONS = [];
  /* Served or not, the clipboard buttons sit folded under "Copy instead": from
     the disk the way forward is the band's launcher, which serves this page. */
  {
    edits.forEach(d => { E.btns.append(mk(d)); BUTTONS.push(d); });
    if (served) {
      E.btns.append(h('span', { class: 'btns-sep' }));
      acts.forEach(d => { E.btns.append(mk(d)); BUTTONS.push(d); });
    }
    const pop = h('div', { class: 'menu-pop', hidden: true });
    clip.forEach(d => { pop.append(mk(d)); BUTTONS.push(d); });
    const tog = h('button', { class: 'btn btn-quiet', type: 'button', 'aria-haspopup': 'true', 'aria-expanded': 'false',
      onclick: () => { pop.hidden = !pop.hidden; tog.setAttribute('aria-expanded', String(!pop.hidden)); } }, 'Copy instead');
    E.btns.append(h('span', { class: 'btns-sep' }), h('div', { class: 'menu' }, tog, pop));
    document.addEventListener('click', e => { if (!pop.hidden && !e.target.closest('.menu')) { pop.hidden = true; tog.setAttribute('aria-expanded', 'false'); } });
    E.copyMenu = { pop, tog };
  }

  const cmd = PAGE === 'selection' ? PE.commands.develop : PE.commands.rework;
  say(served ? 'Served by the local server. Every button says what it will write and run, and asks first.'
    : h('span', null, 'Buttons are off: double-click ', h('b', { text: PE.files.launcher || 'Open.command' }), ' beside this page. Or copy instead, paste into ', h('code', { text: file }), ' and run ', h('code', { text: cmd })), false);
}

/* The button counts the photos that are marked, as the counters do. Those with
   no sentence are named in the dialog as the ones that will not run, and a
   redo where none of them has a sentence cannot start. */
const runnable = () => ITEMS.reduce((n, it, i) => n + (redo[i] && one(text[i]) ? 1 : 0), 0);

function actionLabel(a) {
  if (S.running && S.running.name === a.name) return fill(a.doing, S.running.n);
  if (S.finished === a.name) return a.done;
  if (!a.count) return a.label;
  const n = tally().total;
  return n ? fill(a.label, n) : (a.idle || a.label);
}

function actionOff(a) {
  if (S.busy) return S.running && S.running.name === a.name && a.cmd ? '' : 'A run is in progress';
  if (a.needs === 'moves' && !movedCount()) return 'No photo changed room';
  if (a.count && !tally().total) return 'Nothing is marked';
  if (PAGE === 'edit' && a.count && !runnable()) return 'No marked photo has a sentence yet';
  if (a.needsClean) return blocked();
  return '';
}

function paintBar() {
  BUTTONS.forEach(d => {
    const b = BTN[d.id];
    if (!b) return;
    const off = S.ended ? 'The job has left this stage' : (d.off ? d.off() : '');
    b.firstChild.textContent = d.label();
    b.disabled = !!off;
    b.hidden = d.show ? !d.show() : false;
    b.title = off || d.title || '';
    b.classList.toggle('btn-go', !off && (d.tone === 'go' || (d.go ? d.go() : false)));
    b.classList.toggle('btn-bad', !off && d.tone === 'bad');
  });
}

/* ---- the inspector: built per page, painted when the selection moves */

const I = {};     // the live controls of the inspector, by name

function paintInspector() {
  const into = S.review ? E.rvInsp : E.insp;
  Object.keys(I).forEach(k => delete I[k]);
  clear(S.review ? E.insp : E.rvInsp);
  if (!N || TILE[S.sel].hidden) {
    clear(into).append(h('div', { class: 'i-sec' }, h('p', { class: 'i-sub', text: N ? 'No photograph is shown, so none is under the hand. Change the filter to choose one.' : 'There is no photograph on this page.' })));
    return;
  }
  add(clear(into), INSPECT[PAGE](S.sel));
  into.scrollTop = 0;
  syncInsp();
}

function inspHead(i, name, more) {
  const v = visible();
  const k = v.indexOf(i);
  const pos = S.filter === 'all' ? (i + 1) + ' of ' + N : (k + 1) + ' of ' + v.length + ' shown';
  return h('div', { class: 'i-sec' },
    h('div', { class: 'i-top' }, h('span', { class: 'i-pos', text: pos }),
      h('div', { class: 'i-nav' },
        h('button', { class: 'btn btn-sm i-arrow', type: 'button', title: 'Previous photo (left arrow)', 'aria-label': 'Previous photo', disabled: k <= 0, onclick: () => step(-1) }, '‹'),
        h('button', { class: 'btn btn-sm i-arrow', type: 'button', title: 'Next photo (right arrow)', 'aria-label': 'Next photo', disabled: k < 0 || k >= v.length - 1, onclick: () => step(1) }, '›'),
        S.review ? null : h('button', { class: 'btn btn-sm', type: 'button', onclick: () => openReview(i) }, h('span', { text: 'Review' }), kbd('Enter')[0]))),
    h('h2', { class: 'i-name', text: name }), more);
}

const label = (txt, ...keys) => h('div', { class: 'i-label' }, h('span', { text: txt }), keys.length ? h('span', null, kbd(...keys)) : null);

/* Back to the table, so the next key moves a photograph and not a caret. */
function toTable() {
  (S.review ? E.stage : E.table).focus({ preventScroll: true });
}

/* --------------------------------------------------------------- selection

   The contact sheet. A photograph on the table carries its marks and nothing
   else; what the passes measured and said about it is in the inspector.       */

/* What pre-ticked a photograph, for the line under its pick toggle. The notice
   above the sheet says the same in full, in the generator's words. */
const TICKED_BY = {
  picks: 'Ticked in ' + (PE.files.picks || '') + '.',
  curated: 'Ticked by whoever curated the delivery.',
  ranking: 'Suggested by the ranking pass.',
};

const BADGE = {
  corrected: { text: 'corrected', say: 'The model named this room from the picture.' },
  yours: { text: 'yours', say: 'You set this room. It is not sent to the model again.' },
  unverified: { text: '?', say: 'Nobody verified this room: it was mapped from the label and the vision pass did not run.' },
};
const CONFIRMED = 'Named from the photographer\'s label, and the picture agreed.';

function badge(r) {
  const b = BADGE[r.badge];
  if (!b) return null;
  return h('span', { class: 'badge' + (r.badge === 'yours' ? ' is-yours' : ''), tabIndex: 0, text: b.text,
    title: b.say + (r.note ? ' ' + r.note : '') });
}

BUILD.selection = function () {
  const d = PE.delivery;
  if ((PE.notes || []).length) E.table.append(h('div', { class: 'notice' }, PE.notes.map(n => h('p', null, rich(n)))));

  const of = {};
  ROOMS.forEach(r => { of[r.id] = []; });
  ITEMS.forEach((it, i) => of[it.room].push(i));
  const perKind = {};
  ROOMS.forEach(r => { perKind[r.kind] = (perKind[r.kind] || 0) + 1; });

  E.sheet = h('div', { class: 'sheet' });
  let kind = null, sec = null;
  ROOMS.forEach(r => {
    if (r.kind !== kind) {
      kind = r.kind;
      sec = h('div', { class: 'kind-rooms' });
      E.sheet.append(h('section', { class: 'kind', data: { kind } },
        h('h2', { class: 'kind-h', title: kindLabel(kind) }, h('span', { text: kindLabel(kind) }),
          h('small', { text: [r.category, perKind[kind] > 1 ? perKind[kind] + ' rooms' : ''].filter(Boolean).join(', ') })), sec));
    }
    QUOTA[r.id] = h('span', { class: 'quota' });
    const grid = h('div', { class: 'grid' });
    of[r.id].forEach(i => grid.append(buildTile(i)));
    const facts = [r.label, r.all ? 'all it has' : '', plural(r.photos, 'photo', 'photos'), plural(r.angles, 'angle', 'angles')].filter(Boolean).join(', ');
    sec.append(h('div', { class: 'room', data: { room: r.id } },
      h('h3', { class: 'room-h', id: 'room-' + r.id },
        h('span', { class: 'room-id', text: r.id, title: [r.id, r.label].filter(Boolean).join(', ') }),
        h('span', { class: 'room-r' }, QUOTA[r.id], badge(r), h('span', { class: 'room-f', text: facts, title: facts }))),
      grid));
  });
  E.table.append(E.sheet, E.empty);
  new ResizeObserver(() => layoutSheet()).observe(E.table);

  const q = d.quota;
  clear(E.railFacts).append(
    h('b', { text: 'Type ' + d.type }), ': ' + d.typeNote + '. ',
    plural(d.files, 'file', 'files') + ', ' + plural(d.scenes, 'scene', 'scenes') + ', ' + d.angles + ' distinct angles, read in ' + d.read + '. ',
    h('b', { text: 'Quota ' + q.slots }), q.targetMax ? ' for a target of ' + q.targetMin + ' to ' + q.targetMax : '',
    ' (' + q.note + '). Rules ' + d.rules + ', ' + when(PE.generated) + '.');
};

function buildTile(i) {
  const it = ITEMS[i];
  const box = h('input', { type: 'checkbox', class: 'box', tabIndex: -1, 'aria-label': 'Pick ' + it.file,
    onchange: e => { select(i, { still: true }); setPick(i, e.target.checked); } });
  const el = h('div', { class: 'tile', id: 't' + i, data: { i }, role: 'option', 'aria-selected': 'false' },
    h('div', { class: 'cell' }, photo(it)),
    h('div', { class: 'cap' }, box, fileName(it.file)),
    h('div', { class: 'sig' }),
    tileNotes(it));
  TILE[i] = el;
  return el;
}

function metaLine(it) {
  return [
    it.bracket ? it.bracket.length + ' exposures' + (it.ev ? ' ' + it.ev : '') : '',
    it.focal != null ? it.focal + ' mm' + (it.focalEq ? ' eq.' : '') : '',
    it.roll != null ? 'roll ' + signed(it.roll, 1) + '°' : '',
    it.splay != null ? 'splay ' + it.splay + '°' : '',
    it.dups ? (it.best ? 'best of ' + (it.dups + 1) : plural(it.dups, 'near-duplicate', 'near-duplicates')) : '',
  ].filter(Boolean).join(', ');
}

/* What the passes said, under the photograph itself: shown at the large size,
   where a sheet is read rather than scanned. The inspector says it in full. */
function tileNotes(it) {
  const meta = metaLine(it);
  return h('div', { class: 'more' },
    meta ? h('p', { class: 'more-m', text: meta }) : null,
    it.saw ? h('p', { title: it.saw }, h('b', { text: 'Saw ' }), it.saw) : null,
    it.reason ? h('p', { title: it.reason }, h('b', { text: 'Picked because ' }), it.reason) : null);
}

/* A mark under a photograph: a short form for the small size, words otherwise. */
const chip = (cls, short, long, title) => h('span', { class: 'chip ' + cls, title: title || '' },
  h('span', { class: 'chip-s', text: short }), h('span', { class: 'chip-w', text: long }));

PAINT.selection = function (i) {
  const it = ITEMS[i], el = TILE[i];
  el.classList.toggle('is-picked', pick[i]);
  el.classList.toggle('is-pre', !!it.picked);
  el.classList.toggle('is-moved', isMoved(i));
  el.querySelector('.box').checked = pick[i];
  const sig = clear(el.querySelector('.sig'));
  const rooms = it.flags.filter(f => f.k === 'room'), rules = it.flags.filter(f => f.k === 'rule');
  if (isMoved(i)) sig.append(h('span', { class: 'chip chip-inv', text: 'to ' + roomOf[i], title: 'Moved from ' + it.room }));
  if (rooms.length) sig.append(chip('chip-red', '?', 'Not this room?', rooms.map(f => notRoom(f) + ' ' + f.t).join(' ')));
  if (rules.length) sig.append(chip('chip-red', String(rules.length), plural(rules.length, 'flag', 'flags'), rules.map(f => f.t).join('. ')));
  if (it.warns.length) sig.append(chip('', String(it.warns.length), plural(it.warns.length, 'warning', 'warnings'), it.warns.join('. ')));
  if (!it.best) sig.append(chip('', 'dup', 'near-duplicate', 'Not the best of its cluster'));
  if (one(why[i])) sig.append(chip('', 'note', 'note', one(why[i])));
  if (FILM[i]) FILM[i].classList.toggle('is-picked', pick[i]);
};

function notRoom(f) {
  if (f.room === TOK.unknown) return 'Not this room?';
  const name = kindLabel(f.room).toLowerCase();
  return 'Not ' + (/^[aeiou]/.test(name) ? 'an ' : 'a ') + name + '?';
}

function setPick(i, v) {
  if (S.ended) return;
  pick[i] = v;
  setDirty(true);
  paintTile(i);
  paintCounts();
  if (S.filter === 'picked') applyFilter();
  syncInsp();
  if (S.review) paintReview();
}

function setAllPicks(v) {
  if (S.ended) return;
  pick.fill(v);
  setDirty(true);
  ITEMS.forEach((it, i) => paintTile(i));
  paintCounts();
  applyFilter();
  syncInsp();
  say(v ? 'Everything is picked.' : 'Every pick cleared.');
}

/* Top-ranked, unflagged, one per angle, up to each room's share. A starting
   point from the measurements alone: it has not looked at the pictures. */
function fillQuota() {
  if (S.ended) return;
  const used = {};
  ITEMS.forEach((it, i) => {
    const r = ROOM[roomOf[i]];
    pick[i] = false;
    if (!it.best || it.flags.some(f => f.k === 'rule') || !r) return;
    if ((used[r.id] || 0) >= r.slots) return;
    used[r.id] = (used[r.id] || 0) + 1;
    pick[i] = true;
  });
  setDirty(true);
  ITEMS.forEach((it, i) => paintTile(i));
  paintCounts();
  applyFilter();
  syncInsp();
  say('Filled to quota from the measurements: ' + plural(tally().total, 'photo', 'photos') + ' picked.');
}

function setRoom(i, value) {
  if (S.ended) return;
  roomOf[i] = value.startsWith('new:') ? nextFree(value.slice(4)) : value;
  setDirty(movedCount() > 0, PE.files.rooms);
  paintTile(i);
  paintCounts();
  paintInspector();
  if (I.room) I.room.focus();
  say(isMoved(i) ? ITEMS[i].file + ' goes to ' + roomOf[i] + '. Save rooms and re-cut to give it its share of the quota.'
    : ITEMS[i].file + ' is back in ' + roomOf[i] + '.');
}

INSPECT.selection = function (i) {
  const it = ITEMS[i], r = ROOM[it.room], b = BADGE[r.badge];

  I.pick = h('button', { class: 'toggle', type: 'button', onclick: () => setPick(i, !pick[i]) },
    h('span', { class: 'box' }), h('span', { class: 'toggle-l' }), kbd('P')[0]);
  const about = [];
  if (it.picked && TICKED_BY[PE.ticks]) about.push(TICKED_BY[PE.ticks]);
  if (it.dups) about.push(it.best ? 'Best of its cluster of ' + (it.dups + 1) + ' near-duplicates.' : 'Not the best of its cluster: ' + plural(it.dups, 'near-duplicate', 'near-duplicates') + '.');

  I.room = h('select', { class: 'inp', 'aria-label': 'Room this photo is delivered as', onchange: e => setRoom(i, e.target.value) },
    h('optgroup', { label: 'Rooms in this delivery' }, roomsInPlay().map(id => h('option', { value: id, text: id, selected: id === roomOf[i] }))),
    h('optgroup', { label: 'New room' }, PE.kinds.map(k => h('option', { value: 'new:' + k, text: '+ new ' + k }))));

  const flags = it.flags.map(f => h('li', { class: 'flag is-red' }, f.k === 'room' ? [h('b', { text: notRoom(f) + ' ' }), f.t] : f.t))
    .concat(it.warns.map(w => h('li', { class: 'flag', text: w })));

  const facts = [];
  if (it.bracket) facts.push(['Bracket', it.bracket.length + ' exposures' + (it.ev ? ', ' + it.ev : '')]);
  if (it.focal != null) facts.push(['Focal length', it.focal + ' mm' + (it.focalEq ? ' equivalent' : '')]);
  if (it.roll != null) facts.push(['Roll', signed(it.roll, 1) + '°']);
  if (it.splay != null) facts.push(['Vertical splay', it.splay + '°']);
  if (it.dups) facts.push(['Near-duplicates', String(it.dups)]);
  facts.push(['Proxy', it.w + ' × ' + it.h]);
  if (it.bracket) facts.push(['Frames', it.bracket.join(', ')]);

  I.note = h('textarea', { class: 'inp', rows: 2, value: why[i], placeholder: 'Why this one. It goes into the job record with the pick.',
    'aria-label': 'Why', oninput: e => { why[i] = e.target.value; setDirty(true); paintTile(i); } });

  return [
    inspHead(i, it.file, [
      h('div', { class: 'i-room' }, h('b', { text: it.room }), badge(r)),
      h('p', { class: 'i-sub', text: (b ? b.say : CONFIRMED) + (r.badge === 'corrected' && r.note ? ' ' + r.note : '') })]),
    h('div', { class: 'i-sec' }, I.pick, about.length ? h('p', { class: 'i-sub', text: about.join(' ') }) : null),
    h('div', { class: 'i-sec' }, label('Deliver as', 'R'), I.room,
      isMoved(i) ? [h('p', { class: 'hint' }, 'Moved from ' + it.room + '. The counters follow it now; its share of the quota is cut when you save and re-cut.'),
        h('button', { class: 'btn btn-sm', type: 'button', style: 'margin-top:8px', onclick: () => setRoom(i, it.room) }, 'Put it back in ' + it.room)]
        : h('p', { class: 'hint', text: 'The room is the file name: ' + roomOf[i] + '_0001.jpg. Change it when the picture disagrees, or when one room turns out to be two.' })),
    flags.length ? h('div', { class: 'i-sec' }, label(it.flags.length ? 'Flags' : 'Worth a second look'), h('ul', { class: 'flags' }, flags)) : null,
    h('div', { class: 'i-sec' }, h('dl', { class: 'facts' }, facts.map(f => [h('dt', { text: f[0] }), h('dd', { text: f[1] })]))),
    h('div', { class: 'i-sec' },
      label('Classifier saw'), h('p', { class: 'i-text', text: it.saw || 'Nothing recorded.' }),
      it.reason ? [label('Picked because'), h('p', { class: 'i-text', text: it.reason })] : null),
    h('div', { class: 'i-sec' }, label('Why', 'N'), I.note),
  ];
};

SYNC.selection = function () {
  if (!I.pick) return;
  const on = pick[S.sel];
  I.pick.setAttribute('aria-pressed', String(on));
  I.pick.querySelector('.box').classList.toggle('is-on', on);
  I.pick.querySelector('.toggle-l').textContent = on ? 'Picked' : 'Not picked';
  I.pick.disabled = S.ended;
  I.room.disabled = S.ended;
  I.note.disabled = S.ended;
};

/* -------------------------------------------------------------------- edit

   Source and edit side by side; three panes once a retouch has an edit to
   compare against. The sentence written for a photograph is the whole prompt of
   its retouch, so the page keeps showing it next to the photograph it is about:
   under the row, in the inspector, and in the dialog before anything is sent.  */

const doneReqs = it => (it.requests || []).filter(r => r.status === 'done');

/* How long the run that drew the page took, when one did: a page redrawn by
   ./pe open says nothing about a run. */
const RAN = /^\d/;
const ranFor = () => (PE.run && RAN.test(PE.run.wall || '') ? ', the last run took ' + PE.run.wall : '');

/* Oldest to newest, which is also left to right: original, the edit the last
   retouch replaced (the newest shelved file on disk, which the generator found),
   the edit as it is now. `peek` swaps the middle one for the shelved edit of an
   older round. */
function panesOf(it, peek) {
  const prev = peek ? { im: peek.shelved, ask: peek.text, label: 'Edit before ' + peek.label.toLowerCase() }
    : it.c ? { im: it.c, ask: it.cAsk, label: 'Previous edit' } : null;
  const out = [{ k: 'a', label: 'Original', im: it.a }];
  if (prev) out.push({ k: 'c', label: prev.label, im: prev.im, ask: prev.ask });
  out.push({ k: 'b', label: it.c ? 'Retouch' : 'Edit', im: it.b });
  return out;
}

function noResult(it) {
  return h('span', { class: 'ph', style: '--r:' + (it.a.w / it.a.h).toFixed(4) }, h('span', { text: 'No result yet' }));
}

BUILD.edit = function () {
  const of = {};
  ROOMS.forEach(r => { of[r.id] = []; });
  ITEMS.forEach((it, i) => of[it.room].push(i));
  ROOMS.forEach(r => {
    QUOTA[r.id] = h('span', { class: 'quota' });
    const rows = h('div', { class: 'rows' });
    of[r.id].forEach(i => rows.append(buildRow(i)));
    E.table.append(h('div', { class: 'room', data: { room: r.id } },
      h('h3', { class: 'room-h', id: 'room-' + r.id },
        h('span', { class: 'room-id', text: r.id }),
        h('span', { class: 'room-r' }, h('span', { text: plural(r.photos, 'photo', 'photos') }), QUOTA[r.id])),
      rows));
  });
  E.table.append(E.empty);
  const retouched = ITEMS.filter(it => doneReqs(it).length).length;
  clear(E.railFacts).append(
    h('b', { text: plural(N, 'photo', 'photos') }), ' in ' + plural(ROOMS.length, 'room', 'rooms') + ', ' + retouched + ' already retouched. Model ',
    h('b', { text: PE.run.model }), ranFor() + '. Drawn ' + when(PE.generated) + '.');
};

function buildRow(i) {
  const it = ITEMS[i];
  const panes = panesOf(it);
  const box = h('input', { type: 'checkbox', class: 'box box-redo', tabIndex: -1, 'aria-label': 'Redo ' + it.name, disabled: !it.b,
    onchange: e => { select(i, { still: true }); setRedo(i, e.target.checked, true); } });
  const el = h('article', { class: 'row', id: 't' + i, data: { i }, role: 'option', 'aria-selected': 'false' },
    h('div', { class: 'row-h' }, h('label', { class: 'tick' }, box, 'Redo'), fileName(it.file),
      h('span', { class: 'row-meta' }), h('span', { class: 'echo' })),
    h('div', { class: 'panes', style: '--n:' + panes.length }, panes.map(p =>
      h('figure', { class: 'pane' + (p.im ? '' : ' is-missing'), data: { pane: p.k } },
        h('span', { class: 'pane-l', text: p.label }), p.im ? photo(p.im) : noResult(it)))));
  TILE[i] = el;
  return el;
}

PAINT.edit = function (i) {
  const it = ITEMS[i], el = TILE[i];
  el.classList.toggle('is-redo', redo[i]);
  el.querySelector('.box').checked = redo[i];
  const n = doneReqs(it).length, last = it.requests[it.requests.length - 1];
  el.querySelector('.row-meta').textContent = [
    n ? (n === 1 ? 'retouched once' : 'retouched ' + n + ' times') : '',
    last && last.status === 'failed' ? 'last retouch failed' : '',
    !it.b ? 'no result yet' : ''].filter(Boolean).join(', ');
  const echo = el.querySelector('.echo'), t = one(text[i]);
  echo.classList.toggle('is-missing', redo[i] && !t);
  echo.textContent = redo[i] ? (t ? '“' + t + '”' : 'No text: it will not run') : (t ? 'Note: “' + t + '”' : '');
  if (FILM[i]) FILM[i].classList.toggle('is-redo', redo[i]);
};

function setRedo(i, v, focus) {
  if (S.ended) return;
  if (v && !hasResult(i)) {
    paintTile(i);
    say(ITEMS[i].file + ' has no result yet, so there is nothing to send back. ' + PE.commands.retry + ' retries it.');
    return;
  }
  redo[i] = v;
  setDirty(true);
  paintTile(i);
  paintCounts();
  if (S.filter === 'marked') applyFilter();
  if (i !== S.sel) select(i, { still: true }); else syncInsp();
  if (S.review) paintReview();
  if (v && focus && I.text) I.text.focus();
}

function setAllRedo(v) {
  if (S.ended) return;
  ITEMS.forEach((it, i) => { redo[i] = v && hasResult(i); });
  setDirty(true);
  ITEMS.forEach((it, i) => paintTile(i));
  paintCounts();
  applyFilter();
  syncInsp();
  if (S.review) paintReview();
  say(v ? 'Every photo is marked.' : 'Every mark cleared. Sentences are kept as notes.');
}

function requestEl(i, r) {
  return h('div', { class: 'req' + (r.status === 'failed' ? ' is-failed' : '') },
    h('div', { class: 'req-h' }, h('b', { text: kindLabel(r.label) }), h('span', { text: whenShort(r.at) })),
    h('q', { text: r.text }),
    r.status === 'failed' ? h('span', { class: 'req-s', text: 'Nothing came back: the retouch failed.' }) : null,
    r.status === 'note' ? h('span', { class: 'req-s', text: 'Kept as a note: the photo was not sent back.' }) : null,
    r.status === 'done' && r.shelved ? h('button', { class: 'btn btn-sm', type: 'button',
      onclick: () => openReview(i, { view: 'flip', pane: 'c', peek: r }) }, 'See the edit from before') : null);
}

INSPECT.edit = function (i) {
  const it = ITEMS[i];
  const n = doneReqs(it).length;

  I.redo = h('button', { class: 'toggle is-redo', type: 'button', onclick: () => setRedo(i, !redo[i], true) },
    h('span', { class: 'box box-redo' }), h('span', { class: 'toggle-l' }), kbd('X')[0]);
  I.text = h('textarea', { class: 'inp', rows: 4, value: text[i], 'aria-label': 'What to change in this photo',
    placeholder: 'Say what to change, in your own words.',
    oninput: e => { text[i] = e.target.value; setDirty(true); paintTile(i); paintCounts(); syncInsp(); } });
  I.must = h('p', { class: 'must', hidden: true, text: 'No text: it will not run.' });
  I.kept = h('p', { class: 'hint', hidden: true, text: 'Kept as a note: the photo is not sent back unless you mark it for redo.' });

  const reqs = it.requests.slice().reverse();
  const history = reqs.length ? h('div', { class: 'i-sec' }, label('Requests so far'), requestEl(i, reqs[0]),
    reqs.length > 1 ? h('details', { class: 'older' },
      h('summary', { text: plural(reqs.length - 1, 'earlier request', 'earlier requests') }),
      reqs.slice(1).map(r => requestEl(i, r))) : null) : null;

  const size = im => (im ? im.w + ' × ' + im.h : 'no result yet');
  const facts = [['Original', size(it.a)], [it.c ? 'Retouch' : 'Edit', size(it.b)]];
  if (it.c) facts.splice(1, 0, ['Previous edit', size(it.c)]);

  return [
    inspHead(i, it.file, h('p', { class: 'i-sub', text: it.room + (n ? ', retouched ' + (n === 1 ? 'once' : n + ' times') : ', first edit') })),
    !it.b ? h('div', { class: 'i-sec' }, h('p', { class: 'must', text: 'No result yet.' }),
      h('p', { class: 'hint' }, 'The run failed or was stopped before this photo came back, so it cannot be sent back. Approve stays off until it has an edit. ',
        h('code', { text: PE.commands.retry }), ' retries only the photos with no result.')) : null,
    h('div', { class: 'i-sec' }, I.redo,
      h('div', { class: 'field' },
        h('div', { class: 'i-label' }, h('span', { text: 'What to change in this photo. This text is the whole instruction.' }), h('span', null, kbd('N'))),
        I.text, I.must, I.kept,
        h('p', { class: 'hint', text: 'It speaks about the edit as it is now, and may ask for what the standard prompt forbids: bring a person back, change the angle.' }))),
    history,
    h('div', { class: 'i-sec' }, h('dl', { class: 'facts' }, facts.map(f => [h('dt', { text: f[0] }), h('dd', { text: f[1] })]))),
  ];
};

SYNC.edit = function () {
  if (!I.redo) return;
  const i = S.sel, on = redo[i], t = one(text[i]);
  I.redo.setAttribute('aria-pressed', String(on));
  I.redo.querySelector('.box').classList.toggle('is-on', on);
  I.redo.querySelector('.toggle-l').textContent = on ? 'Marked for redo' : 'Redo this photo';
  I.redo.disabled = S.ended || !hasResult(i);
  I.text.disabled = S.ended;
  I.must.hidden = !(on && !t);
  I.kept.hidden = !(t && !on);
};

/* --------------------------------------------------------------- watermark

   The corner where the mark landed, at true pixels: one image pixel is one
   screen pixel, so what is legible here is legible on the listing. The whole
   photograph sits beside it for context. The mat matters most on this page:
   white is how a listing site shows the photo.                                */

const INKS = [['', 'Auto', '1'], [TOK.inkDark, 'Dark', '2'], [TOK.inkLight, 'Light', '3'], [TOK.glowOn, '+ Glow', '4']];
const inkName = it => (it.ink === PE.inks.dark ? 'Dark ink' : 'Light ink');
const glowWhy = it => it.glowWhy || 'forced';

/* The top-left corner of the marked photograph, unscaled. The window is the mark
   box plus a margin's worth of wall on each side (review.py, CROP_PAD), so the
   mark is judged against what is around it. */
function corner(it) {
  return h('div', { class: 'crop', style: 'width:' + it.crop[0] + 'px;height:' + it.crop[1] + 'px', title: 'The corner at true pixels' },
    h('img', { loading: 'lazy', decoding: 'async', src: url(it.src), width: it.w, height: it.h, alt: '' }));
}

/* One continuous sheet: the room is already in every file name, and nineteen
   corners are easier to compare with no headings between them. The rail still
   jumps from room to room and counts what each one sends back. */
BUILD.watermark = function () {
  const grid = h('div', { class: 'grid grid-wm' });
  ITEMS.forEach((it, i) => {
    const box = h('input', { type: 'checkbox', class: 'box box-redo', tabIndex: -1, 'aria-label': 'Redo the mark on ' + it.name,
      onchange: e => { select(i, { still: true }); setRedo(i, e.target.checked, false); } });
    TILE[i] = h('div', { class: 'tile wm', id: 't' + i, data: { i }, role: 'option', 'aria-selected': 'false' },
      h('div', { class: 'wm-pair' }, corner(it),
        h('div', { class: 'cell whole', style: 'height:' + it.crop[1] + 'px' }, photo(it))),
      h('div', { class: 'cap' }, h('label', { class: 'tick' }, box, 'Redo'), fileName(it.file), h('span', { class: 'wm-ink' })),
      h('p', { class: 'wm-detail', text: 'Background ' + it.lum.toFixed(3) + ', spread ' + it.spread.toFixed(3) +
        '. Dark ink ' + ratio(it.cDark) + ', light ink ' + ratio(it.cLight) + '.' }),
      h('div', { class: 'sig' }));
    grid.append(TILE[i]);
  });
  E.table.append(grid, E.empty);
  const dark = ITEMS.filter(it => it.ink === PE.inks.dark).length, glow = ITEMS.filter(it => it.glow).length;
  clear(E.railFacts).append(
    h('b', { text: plural(N, 'photo', 'photos') }), ': ' + dark + ' in dark ink, ' + (N - dark) + ' in light ink, ' + glow + ' with glow' +
    ranFor() + '. Drawn ' + when(PE.generated) + '.');
};

PAINT.watermark = function (i) {
  const it = ITEMS[i], el = TILE[i];
  el.classList.toggle('is-redo', redo[i]);
  el.querySelector('.box').checked = redo[i];
  clear(el.querySelector('.wm-ink')).append(h('b', { text: inkName(it) }), ' ' + ratio(it.contrast));
  const sig = clear(el.querySelector('.sig'));
  if (it.glow) sig.append(h('span', { class: 'chip', text: 'glow: ' + glowWhy(it) }));
  if (it.inkWhy === 'forced') sig.append(h('span', { class: 'chip', text: 'ink forced' }));
  if (opt[i]) sig.append(h('span', { class: 'chip chip-inv', text: 'next: ' + INKS.find(k => k[0] === opt[i])[1].replace('+ ', '').toLowerCase() + (opt[i] === TOK.glowOn ? ' added' : ' ink') }));
  if (one(text[i])) sig.append(h('span', { class: 'chip', text: 'note', title: one(text[i]) }));
  if (FILM[i]) FILM[i].classList.toggle('is-redo', redo[i]);
};

/* Forcing the ink is asking for the mark to be drawn again, so it marks the
   photo. Going back to auto leaves the mark alone: that is the human's call. */
function setInk(i, token) {
  if (S.ended) return;
  opt[i] = token;
  if (token) redo[i] = true;
  setDirty(true);
  paintTile(i);
  paintCounts();
  if (S.filter === 'marked') applyFilter();
  syncInsp();
  if (S.review) paintReview();
}

INSPECT.watermark = function (i) {
  const it = ITEMS[i];
  I.inks = h('div', { class: 'seg seg-ink', role: 'radiogroup', 'aria-label': 'Ink for the next mark' }, INKS.map(([token, name, key]) =>
    h('button', { type: 'button', role: 'radio', data: { token }, onclick: () => setInk(i, token) }, name, kbd(key)[0])));
  I.redo = h('button', { class: 'toggle is-redo', type: 'button', onclick: () => setRedo(i, !redo[i], false) },
    h('span', { class: 'box box-redo' }), h('span', { class: 'toggle-l' }), kbd('X')[0]);
  I.text = h('textarea', { class: 'inp', rows: 2, value: text[i], 'aria-label': 'Note', placeholder: 'What happened to the mark on this photo. It goes into the job record.',
    oninput: e => { text[i] = e.target.value; setDirty(true); paintTile(i); paintCounts(); } });

  const facts = [
    ['Ink', inkName(it) + ', ' + (it.inkWhy === 'forced' ? 'forced' : 'chosen by ' + it.inkWhy)],
    ['Contrast', ratio(it.contrast)],
    ['Glow', it.glow ? 'added, ' + glowWhy(it) : 'none'],
    ['Background luminance', it.lum.toFixed(3)],
    ['Spread', it.spread.toFixed(3)],
    ['Dark-ink contrast', ratio(it.cDark)],
    ['Light-ink contrast', ratio(it.cLight)],
    ['Mark box', it.box[2] + ' × ' + it.box[3] + ' at ' + it.box[0] + ', ' + it.box[1]],
    ['Photo', it.w + ' × ' + it.h],
  ];

  return [
    inspHead(i, it.file, h('p', { class: 'i-sub', text: it.room })),
    S.review ? h('div', { class: 'i-sec loupe-sec' }, label('The corner at true pixels'), h('div', { class: 'loupe' }, corner(it))) : null,
    h('div', { class: 'i-sec' },
      label('Ink for the next mark'), I.inks,
      h('p', { class: 'hint', text: 'Auto lets the measurement choose. Forcing an ink or adding the glow marks the photo to be drawn again.' }),
      h('div', { class: 'field' }, I.redo),
      h('div', { class: 'field' }, label('Note', 'N'), I.text)),
    h('div', { class: 'i-sec' }, h('dl', { class: 'facts' }, facts.map(f => [h('dt', { text: f[0] }), h('dd', { text: f[1] })]))),
  ];
};

SYNC.watermark = function () {
  if (!I.redo) return;
  const i = S.sel, on = redo[i];
  I.redo.setAttribute('aria-pressed', String(on));
  I.redo.querySelector('.box').classList.toggle('is-on', on);
  I.redo.querySelector('.toggle-l').textContent = on ? 'Marked for redo' : 'Redo the mark';
  I.redo.disabled = S.ended;
  I.text.disabled = S.ended;
  I.inks.querySelectorAll('button').forEach(b => { b.setAttribute('aria-checked', String(b.dataset.token === opt[i])); b.disabled = S.ended; });
};

/* --------------------------------------------------------- the review mode

   The whole window becomes the mat. Left and right move between photographs
   without closing; the filmstrip shows where you are and what is marked; the
   inspector stays, so a mark and its sentence are made without leaving.

   On the edit page it compares three ways: side by side, flipped in place
   (a / b / c, space, or a click), and wiped with a divider you drag.          */

const VIEWS = [['sbs', 'Side by side', 'S'], ['flip', 'Flip', 'Space'], ['wipe', 'Wipe', 'W']];

function buildReview() {
  E.rvName = h('span', { class: 'rv-name' });
  E.rvPos = h('span', { class: 'rv-pos' });
  E.views = PAGE !== 'edit' ? null : h('div', { class: 'seg', role: 'group', 'aria-label': 'How to compare' }, VIEWS.map(([id, name, key]) =>
    h('button', { type: 'button', data: { view: id }, onclick: () => { setView(id); E.stage.focus(); } }, name, kbd(key)[0])));
  E.stage = h('div', { class: 'rv-stage', tabIndex: 0, role: 'group', 'aria-label': 'Photograph under review' });
  E.film = h('div', { class: 'rv-film', 'aria-label': 'All photographs' });
  E.rvInsp = h('aside', { class: 'insp', 'aria-label': 'Selected photograph' });
  E.review = h('div', { class: 'review', hidden: true, role: 'dialog', 'aria-modal': 'true', 'aria-label': 'Review' },
    h('div', { class: 'rv-top' },
      h('button', { class: 'btn btn-sm', type: 'button', onclick: closeReview }, h('span', { text: 'Close' }), kbd('Esc')[0]),
      E.rvName, E.rvPos, E.views,
      h('div', { class: 'head-r' }, matSwitch(),
        h('button', { class: 'btn btn-quiet btn-sm', type: 'button', onclick: toggleInsp }, h('span', { text: 'Inspector' }), kbd('I')[0]))),
    E.stage, E.film, E.rvInsp);
  document.body.append(E.review);

  E.stage.addEventListener('click', e => {
    const R = S.review;
    if (!R || !e.target.closest('.ph, .rv-zoom img')) return;
    if (PAGE === 'watermark') { R.zoom = !R.zoom; paintReview(); return; }
    if (PAGE !== 'edit') return;
    const fig = e.target.closest('figure[data-pane]');
    if (R.view === 'sbs' && fig) setPane(fig.dataset.pane);
    else if (R.view === 'flip') cyclePane();
  });

  /* The strip is built hidden, inside a sideways scroller, where waiting for
     the image to come into view can leave it blank: a job-sized strip loads at
     once, and only a delivery-sized one (a big contact sheet) waits. */
  ITEMS.forEach((it, i) => {
    const im = PAGE === 'edit' ? (it.b || it.a) : it;
    FILM[i] = h('button', { class: 'film-i', type: 'button', tabIndex: -1, title: it.file, 'aria-label': it.file, hidden: TILE[i].hidden,
      onclick: () => { select(i); E.stage.focus(); } },
      h('img', { loading: N > 80 ? 'lazy' : 'eager', decoding: 'async', src: url(im.src), height: 54, width: Math.round(54 * im.w / im.h), alt: '' }));
    E.film.append(FILM[i]);
    paintTile(i);
  });
}

function openReview(i, o) {
  if (!N) return;
  if (!E.review) buildReview();
  if (S.sel !== i) select(i, { still: true });
  S.review = Object.assign({ view: PAGE === 'edit' ? 'sbs' : 'flip', pane: 'b', before: 'a', x: 50, zoom: false, peek: null }, o || {});
  E.review.hidden = false;
  setMat(S.mat);
  paintInspector();
  paintReview();
  E.stage.focus();
  syncUrl();
}

function closeReview() {
  if (!S.review) return;
  S.review = null;
  E.review.hidden = true;
  paintInspector();
  TILE[S.sel].scrollIntoView({ block: tallRows() ? 'start' : 'center' });
  E.table.focus({ preventScroll: true });
  syncUrl();
}

function toggleInsp() {
  S.inspOpen = !S.inspOpen;
  E.review.classList.toggle('no-insp', !S.inspOpen);
  store.set('insp', S.inspOpen ? '1' : '0');
}

function setView(v) {
  const R = S.review;
  if (!R || PAGE !== 'edit') return;
  R.view = v;
  paintReview();
  syncUrl();
}

/* a, b and c. In the wipe they choose what the edit is wiped against. */
function setPane(k) {
  const R = S.review;
  if (!R || PAGE !== 'edit') return;
  const has = panesOf(ITEMS[S.sel], R.peek).some(p => p.k === k && p.im);
  if (!has) return;
  if (R.view === 'wipe') { if (k !== 'b') R.before = k; } else { R.view = 'flip'; R.pane = k; }
  paintReview();
  syncUrl();
}

function cyclePane() {
  const R = S.review;
  if (!R || PAGE !== 'edit') return;
  const order = panesOf(ITEMS[S.sel], R.peek).filter(p => p.im).map(p => p.k);
  if (R.view !== 'flip') R.view = 'flip'; else R.pane = order[(order.indexOf(R.pane) + 1) % order.length];
  paintReview();
  syncUrl();
}

function nudgeWipe(d) {
  const R = S.review;
  if (!R || R.view !== 'wipe') return;
  R.x = Math.max(0, Math.min(100, R.x + d));
  const ph = E.stage.querySelector('.wipe');
  if (ph) { ph.style.setProperty('--x', R.x + '%'); ph.querySelector('.w-knob').setAttribute('aria-valuenow', String(Math.round(R.x))); }
}

const big = (im, cls) => h('span', { class: 'ph' + (cls ? ' ' + cls : ''), style: '--r:' + (im.w / im.h).toFixed(4) },
  h('img', { src: url(im.src), width: im.w, height: im.h, decoding: 'sync', draggable: 'false', alt: '' }));

function paintReview() {
  const R = S.review;
  if (!R) return;
  const i = S.sel, it = ITEMS[i], v = visible();
  E.rvName.textContent = it.file;
  E.rvPos.textContent = (v.indexOf(i) + 1) + ' of ' + v.length;
  E.review.classList.toggle('no-insp', !S.inspOpen);
  FILM.forEach((f, k) => { f.classList.toggle('is-now', k === i); f.setAttribute('aria-current', String(k === i)); });
  FILM[i].scrollIntoView({ inline: 'center', block: 'nearest' });

  const st = clear(E.stage);
  st.className = 'rv-stage';
  st.style.setProperty('--n', '1');
  const pill = h('div', { class: 'rv-pill' });
  const spacer = () => h('figcaption');

  if (PAGE === 'selection') {
    st.append(h('figure', null, spacer(), big(it, pick[i] ? 'is-picked' : '')));
    add(pill, [h('span', { class: 'pill-k' }, kbd('P')), h('b', { text: pick[i] ? 'Picked' : 'Not picked' }), h('span', { class: 'pill-t', text: roomOf[i] })]);
  } else if (PAGE === 'watermark') {
    if (R.zoom) st.append(h('div', { class: 'rv-zoom' }, h('img', { src: url(it.src), width: it.w, height: it.h, decoding: 'sync', alt: '' })));
    else st.append(h('figure', null, spacer(), big(it, redo[i] ? 'is-redo' : '')));
    st.querySelector('.ph, .rv-zoom img').style.cursor = R.zoom ? 'zoom-out' : 'zoom-in';
    add(pill, [h('span', { class: 'pill-k' }, kbd('Z')), h('b', { text: R.zoom ? 'True pixels' : 'Whole photo' }),
      h('span', { class: 'pill-t', text: R.zoom ? 'from the top-left corner, where the mark is' : inkName(it) + ' ' + ratio(it.contrast) + (it.glow ? ', glow' : '') })]);
  } else {
    const panes = panesOf(it, R.peek);
    const live = panes.filter(p => p.im);
    const has = k => live.some(p => p.k === k);
    if (!has(R.pane)) R.pane = has('b') ? 'b' : 'a';
    if (!has(R.before)) R.before = 'a';
    if (R.view === 'wipe' && !has('b')) R.view = 'sbs';
    E.views.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.view === R.view)));
    const keys = on => h('span', { class: 'pill-k' }, live.map(p => h('kbd', { class: p.k === on ? 'is-on' : '', text: p.k.toUpperCase() })));

    if (R.view === 'sbs') {
      st.style.setProperty('--n', String(panes.length));
      panes.forEach(p => st.append(h('figure', { class: p.im ? 'is-click' : '', data: { pane: p.k } },
        h('figcaption', null, kbd(p.k.toUpperCase())[0], p.label), p.im ? big(p.im) : noResult(it))));
      pill.hidden = true;
    } else if (R.view === 'flip') {
      st.classList.add('rv-flip');
      const p = live.find(x => x.k === R.pane);
      st.append(h('figure', null, spacer(), h('div', { class: 'flipbox' }, live.map(x => big(x.im, x.k === R.pane ? 'is-on' : '')))));
      add(pill, [keys(R.pane), h('span', { class: 'pill-t' }, h('b', { text: p.label }), p.k === 'c' && p.ask ? ', before “' + p.ask + '”' : '')]);
    } else {
      const A = live.find(x => x.k === R.before), B = live.find(x => x.k === 'b');
      const knob = h('button', { class: 'w-knob', type: 'button', role: 'slider', 'aria-label': 'Divider between ' + A.label.toLowerCase() + ' and ' + B.label.toLowerCase(),
        'aria-valuemin': '0', 'aria-valuemax': '100', 'aria-valuenow': String(Math.round(R.x)) });
      /* Same shape, as it almost always is: the two are laid exactly over each
         other. A different shape is shown whole instead of stretched. */
      const ra = A.im.w / A.im.h, rb = B.im.w / B.im.h;
      const ph = h('span', { class: 'ph wipe', style: '--r:' + rb.toFixed(4) + ';--x:' + R.x + '%' },
        h('img', { class: 'w-before', src: url(A.im.src), decoding: 'sync', draggable: 'false', alt: '', style: Math.abs(ra - rb) / rb > 0.02 ? 'object-fit:contain' : null }),
        h('img', { class: 'w-after', src: url(B.im.src), decoding: 'sync', draggable: 'false', alt: '' }),
        h('span', { class: 'w-line' }), knob,
        h('span', { class: 'w-tag w-tag-a', text: A.label }), h('span', { class: 'w-tag w-tag-b', text: B.label }));
      wipeEvents(ph, knob);
      st.append(h('figure', null, spacer(), ph));
      add(pill, [keys(R.before), h('span', { class: 'pill-t' }, h('b', { text: A.label + ' against ' + B.label.toLowerCase() }), '. Drag the divider, or hold Shift and press the arrows.')]);
    }
  }
  st.append(pill);
}

function wipeEvents(ph, knob) {
  let down = false;
  const to = x => {
    const r = ph.getBoundingClientRect();
    nudgeWipe((x - r.left) / r.width * 100 - S.review.x);
  };
  ph.addEventListener('pointerdown', e => { down = true; ph.setPointerCapture(e.pointerId); to(e.clientX); e.preventDefault(); });
  ph.addEventListener('pointermove', e => { if (down) to(e.clientX); });
  const up = () => { down = false; };
  ph.addEventListener('pointerup', up);
  ph.addEventListener('pointercancel', up);
  knob.addEventListener('keydown', e => {
    const d = { ArrowLeft: -2, ArrowRight: 2, Home: -100, End: 100 }[e.key];
    if (d == null) return;
    nudgeWipe(e.shiftKey ? d * 5 : d);
    e.preventDefault();
    e.stopPropagation();
  });
}

/* ------------------------------------------------ dialogs and the run console

   A served button never acts on the click. It opens a dialog that names the
   file it will write, the command it will run, and what is about to be sent;
   only its own button starts anything. A run then streams into the console.    */

function dialog(cls, title, body, foot) {
  const d = h('dialog', { class: cls },
    h('h2', { class: 'dlg-h', text: title }), h('div', { class: 'dlg-b' }, body), h('div', { class: 'dlg-f' }, foot));
  d.addEventListener('close', () => { d.remove(); toTable(); });
  document.body.append(d);
  d.showModal();
  return d;
}

/* What this page is about to send, in full. On the edit page that is every
   photograph going back with its sentence: the last moment before a paid run to
   notice a sentence written under the wrong photo. Returns [nodes, can it go]. */
function summary(a) {
  const t = tally();
  if (PAGE === 'selection' && a.writes === PE.files.rooms) {
    const moved = ITEMS.map((it, i) => i).filter(isMoved);
    return [[h('p', { text: plural(moved.length, 'photo changes', 'photos change') + ' room:' }),
      h('ul', { class: 'dlg-list' }, moved.map(i => h('li', { class: 'is-skip' }, fileName(ITEMS[i].file), h('span', { text: ITEMS[i].room + ' to ' + roomOf[i] }))))], moved.length > 0];
  }
  if (PAGE === 'selection') {
    return [[h('p', null, plural(t.total, 'photo', 'photos') + ' picked of ' + PE.delivery.quota.slots + ' slots' + (t.over ? ', ' : '.'), t.over ? h('b', { text: t.over + ' over quota.' }) : null),
      a.role === 'forward' && movedCount() && DIRTY.has(PE.files.rooms) ? h('p', { class: 'danger', text: plural(movedCount(), 'photo has', 'photos have') + ' a new room that is not saved in ' + PE.files.rooms + ' yet. Save and re-cut first, or the old room becomes the file name.' }) : null,
      t.total ? null : h('p', { class: 'danger', text: 'Nothing is picked: there is nothing to develop.' })], t.total > 0 || a.role !== 'forward'];
  }
  const marked = ITEMS.map((it, i) => i).filter(i => redo[i]);
  const notes = ITEMS.filter((it, i) => !redo[i] && (one(text[i]) || opt[i])).length;
  if (a.role === 'save') {
    return [[h('p', { text: plural(marked.length, 'photo', 'photos') + ' marked for redo, ' + plural(notes, 'line', 'lines') + ' kept as a note.' })], true];
  }
  if (a.role === 'forward') {
    return [[h('p', { text: (PAGE === 'edit' ? plural(N, 'photo goes', 'photos go') + ' on to the watermark stage.' : plural(N, 'photo is', 'photos are') + ' delivered.') +
      (notes ? ' ' + plural(notes, 'note is', 'notes are') + ' recorded with the round.' : '') })], true];
  }
  if (a.role === 'rebrand') {
    return [[h('p', { text: 'Draws the mark again on all ' + N + ' photos, with the size and position set in the mark settings. A forced ink lasts one run, so every photo goes back to the measured one.' })], true];
  }
  if (PAGE === 'watermark') {
    return [[h('p', { text: plural(marked.length, 'photo gets', 'photos get') + ' the mark drawn again:' }),
      h('ul', { class: 'dlg-list' }, marked.map(i => h('li', { class: 'is-skip' }, fileName(ITEMS[i].name),
        h('span', { text: (opt[i] ? INKS.find(k => k[0] === opt[i])[1].replace('+ ', '') + (opt[i] === TOK.glowOn ? ' added' : ' ink, forced') : 'Automatic ink') + (one(text[i]) ? '. Note: ' + one(text[i]) : '') }))))], marked.length > 0];
  }
  const runs = marked.filter(i => one(text[i])).length;
  return [[h('p', null, plural(marked.length, 'photo goes', 'photos go') + ' back. Each sentence is the whole prompt of its retouch. ',
      h('b', { text: runs === marked.length ? (runs === 1 ? 'It will run.' : 'All ' + runs + ' will run.') : runs + ' will run, ' + (marked.length - runs) + ' will not.' })),
    h('ol', { class: 'dlg-list' }, marked.map(i => h('li', { class: one(text[i]) ? '' : 'is-skip' }, fileName(ITEMS[i].name),
      one(text[i]) ? h('q', { text: one(text[i]) }) : h('em', { text: 'No text: it will not run.' }))))], runs > 0];
}

function ask(name) {
  const a = ACTIONS.find(x => x.name === name);
  if (!a || S.mode !== 'served' || S.ended) return;
  const off = actionOff(a);
  if (off) { say(off + '.'); return; }
  if (document.querySelector('dialog[open]')) return;
  const make = a.writes && FILE_TEXT[a.writes];
  const txt = make ? make() : null;
  const title = actionLabel(a);
  const [sum, can] = summary(a);
  const ends = a.outcome === 'ends_session';

  const body = [
    a.writes ? h('p', null, 'Writes ', h('code', { text: a.writes }), ' — ' + plural(dataLines(txt || ''), 'line', 'lines') + ', the same text as the copy button.')
      : h('p', { text: 'Writes no file.' }),
    a.cmd ? [h('p', { text: a.writes ? 'Then runs:' : 'Runs:' }), h('code', { class: 'cmd', text: a.cmd })]
      : h('p', { text: 'Runs nothing — only saves the file.' }),
    sum,
    a.note ? h('p', { class: 'hint', style: 'margin:0', text: a.note }) : null,
    a.danger ? h('p', { class: 'danger' }, h('b', { text: a.paid ? 'Paid. ' : 'Not reversible. ' }), a.danger) : null,
    ends ? h('p', { class: 'ends', text: 'This ends the review: the job leaves this stage and this page stops responding. ' +
      'Once it starts it cannot be stopped from here, because a stop half-way could leave the job moved while the page said nothing changed.' }) : null,
  ];
  const no = h('button', { class: 'btn', type: 'button', text: 'Cancel', onclick: () => d.close() });
  const yes = h('button', { class: 'btn ' + (a.tone === 'bad' ? 'btn-bad' : 'btn-go'), type: 'button', text: title, disabled: !can, 'aria-label': 'Confirm: ' + title,
    onclick: () => { d.close(); go(a, txt); } });
  const d = dialog('ask', title, body, [no, yes]);
  /* the safe button holds the focus whenever the action cannot be taken back */
  (a.danger || ends || !can ? no : yes).focus();
}

async function go(a, txt) {
  S.busy = true;
  S.running = { name: a.name, n: tally().total };
  paintBar();
  if (!a.cmd) {
    const out = await Server.save(a.name, txt);
    S.busy = false;
    S.running = null;
    if (!out.ok) { refused(a, out); paintBar(); return; }
    setDirty(false, a.writes);
    done(a);
    say(h('span', null, 'Saved to ', h('code', { text: a.writes }), ', ' + plural(dataLines(txt || ''), 'line', 'lines') + '.'));
    return;
  }
  const out = await Server.run(a.name, txt);
  if (!out.ok) {
    S.busy = false;
    S.running = null;
    paintBar();
    /* another run is still going (a second tab started it): follow that one */
    const other = out.status === 409 && out.run ? ACTIONS.find(x => x.name === ((out.error || '').match(/'([^']+)'/) || [])[1]) : null;
    if (other) { attach({ id: out.run, action: other.name }); return; }
    refused(a, out);
    return;
  }
  if (a.writes) setDirty(false, a.writes);
  openConsole(a, out.run, 0);
}

/* The server said no before anything ran: shown in the console, in its words. */
function refused(a, out) {
  consoleFrame(a);
  E.console.classList.add('is-bad');
  E.conWhat.textContent = a.label && !a.count ? a.label : (a.idle || a.label);
  E.conSt.textContent = 'did not run';
  E.conKill.hidden = true;
  E.conOut.textContent = out.error + '\n';
  E.conNote.hidden = false;
  clear(E.conNote);
  if (out.status === 409 && typeof out.gen === 'number') {
    /* A page drawn before the last run finished. Its marks are not saved, and a
       reload draws the page again from the files, so it says how to keep them. */
    E.conNote.append('Nothing was written. This page is from an earlier round: reload it to see the files as they are now. ' +
      'A reload loses the marks made here since; to keep them, use Copy instead first. ',
    h('button', { class: 'btn btn-sm', type: 'button', text: 'Reload', onclick: () => { DIRTY.clear(); setDirty(false); location.reload(); } }));
  } else if (out.status === 410) {
    E.conNote.append('This review is over: the job has already left this stage.');
    endState();
  } else {
    E.conNote.append('Nothing was written and nothing ran.');
  }
}

/* The button keeps the action's name to the end: Redo 3 photos, Redoing 3
   photos, Redone. */
function done(a) {
  S.finished = a.name;
  paintBar();
  setTimeout(() => { if (S.finished === a.name && !S.ended) { S.finished = null; paintBar(); } }, 2600);
}

function showConsole() { if (E.console) { E.console.hidden = false; E.conOut.focus(); } }

function consoleFrame(a) {
  if (!E.console) {
    E.conWhat = h('b');
    E.conSt = h('span', { class: 'con-st' });
    E.conKill = h('button', { class: 'btn btn-sm', type: 'button', text: 'Cancel run' });
    E.conAsk = h('div', { class: 'con-ask', hidden: true });
    E.conNote = h('div', { class: 'con-note', hidden: true });
    E.conOut = h('pre', { class: 'con-out', tabIndex: 0, 'aria-label': 'Output of the run' });
    E.console = h('section', { class: 'console', 'aria-label': 'Run console' },
      h('div', { class: 'con-h' }, E.conWhat, E.conSt, h('span', { class: 'con-sp' }), E.conKill,
        h('button', { class: 'btn btn-sm', type: 'button', text: 'Close', onclick: () => {
          E.console.hidden = true;
          if (S.busy) say('The run goes on. Its button brings this back, and its output is also in the terminal that started the server.');
        } })),
      E.conAsk, E.conNote, E.conOut);
    document.body.append(E.console);
  }
  E.console.hidden = false;
  E.console.className = 'console';
  E.conOut.textContent = '';
  E.conAsk.hidden = true;
  E.conNote.hidden = true;
  E.conKill.hidden = true;
}

/* A run that was already going when the page loaded, or that another tab
   started: the console follows it from its first line. */
function attach(run) {
  const a = ACTIONS.find(x => x.name === run.action);
  if (!a) return;
  S.busy = true;
  S.running = { name: a.name, n: tally().total };
  paintBar();
  openConsole(a, run.id, 0);
}

function openConsole(a, runId, from) {
  consoleFrame(a);
  const n = S.running ? S.running.n : 0;
  const t0 = Date.now();
  const clock = () => { const s = Math.floor((Date.now() - t0) / 1000); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); };
  const ends = a.outcome === 'ends_session';
  let stopping = false;
  E.conWhat.textContent = fill(a.doing, n);
  E.conSt.textContent = 'running 0:00';
  const tick = setInterval(() => { if (!stopping) E.conSt.textContent = 'running ' + clock(); }, 1000);

  /* An action that ends the session moves the job on. A stop half-way through -
     the upload after an approval, say - would leave the job moved while the page
     reported nothing changed, so there is no stop button for it, and the page
     says why instead of offering one. */
  if (ends) {
    E.conNote.hidden = false;
    E.conNote.textContent = 'This run moves the job on, so it cannot be stopped from the page: stopped half-way, the job could have moved while this page said nothing changed. Its output is also in the terminal that started the server.';
  } else {
    E.conKill.hidden = false;
    /* Stopping asks first, in place: a run that spends money is not something to
       stop, or to keep, by accident. */
    E.conKill.onclick = () => {
      clear(E.conAsk).append(
        h('p', { text: a.paid ? 'Stop the run? What was already sent to fal.ai is already billed. A photo caught half-way may be left without its edit; it runs again next time.'
          : 'Stop the run? What it has already written stays written.' }),
        h('button', { class: 'btn btn-sm', type: 'button', text: 'Keep running', onclick: () => { E.conAsk.hidden = true; E.conKill.focus(); } }),
        h('button', { class: 'btn btn-sm btn-bad', type: 'button', text: 'Stop the run', onclick: async () => {
          E.conAsk.hidden = true;
          stopping = true;
          E.conSt.textContent = 'stopping';
          const out = await Server.cancel(runId);
          if (!out.ok) { stopping = false; E.conOut.textContent += out.error + '\n'; }
        } }));
      E.conAsk.hidden = false;
      E.conAsk.querySelector('button').focus();
    };
  }

  Server.stream(runId, from, line => {
    E.conOut.textContent += line + '\n';
    E.conOut.scrollTop = E.conOut.scrollHeight;
  }, end => {
    clearInterval(tick);
    S.busy = false;
    S.running = null;
    E.conKill.hidden = true;
    E.conAsk.hidden = true;
    E.conNote.hidden = false;
    if (end.lost) {
      E.console.classList.add('is-bad');
      E.conWhat.textContent = a.label && !a.count ? a.label : (a.idle || a.label);
      E.conSt.textContent = 'connection lost';
      E.conNote.textContent = 'The page lost the server before the run ended. The run may still be going: its output is in the terminal that started the server. Reload the page to see where it stands.';
      paintBar();
      return;
    }
    if (end.code !== 0) {
      E.console.classList.add('is-bad');
      E.conWhat.textContent = a.label && !a.count ? a.label : (a.idle || a.label);
      E.conSt.textContent = stopping ? 'stopped' : 'stopped with error ' + end.code;
      E.conNote.textContent = stopping
        ? 'Stopped. What it had already written stays written. The page was not redrawn: reload it to see where things stand.'
        : 'The run ended with an error. The page was not redrawn; the output above says how far it got.';
      paintBar();
      return;
    }
    E.console.classList.add('is-done');
    E.conWhat.textContent = a.done;
    E.conSt.textContent = 'done in ' + clock();
    if (end.outcome === 'ends_session') {
      E.conNote.textContent = 'The job has left this stage. This page is read-only now.';
      endState();
    } else if (end.outcome === 'reload') {
      E.conNote.textContent = 'Done. The page redraws itself with the new results.';
      DIRTY.clear();
      setDirty(false);
      setTimeout(() => location.reload(), 700);
    } else {
      E.conNote.hidden = true;
    }
    done(a);
  });
}

/* The job has left this stage: everything that writes or runs is switched off,
   and the header moves on. */
function endState() {
  if (S.ended) return;
  S.ended = true;
  DIRTY.clear();
  setDirty(false);
  paintBand();
  E.app.replaceChild(buildHead(), E.app.querySelector('.head'));
  setMat(S.mat);
  if (N) syncInsp();
  document.querySelectorAll('.table .box').forEach(b => { b.disabled = true; });
  if (E.copyMenu) E.copyMenu.tog.disabled = true;
  paintBar();
}

function copyByHand(t) {
  const box = h('textarea', { class: 'inp dlg-copy', readOnly: true, value: t, 'aria-label': 'Text to copy' });
  const d = dialog('byhand', 'Copy it by hand', [h('p', { text: 'The browser would not write to the clipboard. The text is selected: copy it, then paste it into the file.' }), box],
    [h('button', { class: 'btn', type: 'button', text: 'Close', onclick: () => d.close() })]);
  box.focus();
  box.select();
}

const KEYS = {
  all: [[['←', '→'], 'Previous and next photo'], [['↑', '↓'], 'The row above and below'], [['[', ']'], 'Previous and next room'],
    [['Enter'], 'Open the review mode'], [['Esc'], 'Close it, or leave a text box'], [['M'], 'Next mat: black, grey card, white'],
    [['F'], 'Next filter'], [['N'], 'Write in the note box'], [[MOD + 'S'], 'Save, or copy when opened from disk'],
    [[MOD + 'Enter'], 'The action that moves the job on'], [['I'], 'Show or hide the inspector, in review']],
  selection: [[['P'], 'Pick or unpick (Space does the same)'], [['R'], 'Change the room it is delivered as'], [[MINUS, '+'], 'Smaller and larger photographs']],
  edit: [[['X'], 'Mark for redo and go to the text box'], [['A', 'B', 'C'], 'Original, current edit, previous edit'], [['Space'], 'Flip to the next pane'],
    [['W'], 'Wipe: drag, or Shift with the arrows'], [['S'], 'Side by side'], [[MINUS, '+'], 'Smaller and larger photographs']],
  watermark: [[['X'], 'Mark the photo to be marked again'], [['1', '2', '3', '4'], 'Ink: auto, dark, light, add the glow'], [['Z'], 'True pixels in review']],
};
const HOW = {
  selection: ['Tick the photographs that go to the listing. Each room has a share of the quota, and its counter turns red past it.',
    'A yellow frame is a pick. The small yellow square at a corner means the photo came pre-ticked: it stays when you untick, so what was suggested remains visible. A dashed frame is a photo sent to another room.',
    'The room under a photograph is the name it is delivered as: BEDROOM_02 becomes BEDROOM_02_0001.jpg. Change it when the picture disagrees, or when one room turns out to be two. “+ new BEDROOM” gives the second one its own number and its own share.',
    'When a room changed, save ' + (PE.files.rooms || 'the rooms') + ' and re-cut. It is free, and it cuts the quota again for the rooms you made.'],
  edit: ['Mark the photographs that are not good and write what to change. That text is the whole instruction of the retouch, and it may ask for what the standard prompt forbids.',
    'A marked photo with no text does not run. A sentence with no mark is kept as a note.',
    'A photo that came back from a retouch has a third pane: the edit the retouch replaced, with what you asked under it.'],
  watermark: ['Each photo shows its top-left corner at true pixels, beside the whole photo. Check that the mark is legible where it landed.',
    'Switch the mat to white to see it as a listing site shows it. A mark that only holds on black is not holding.',
    'Force the ink, or add the glow, where the automatic choice is wrong. Marking again is free.'],
};

function openHelp() {
  if (document.querySelector('dialog[open]')) return;
  const rows = KEYS[PAGE].concat(KEYS.all);
  const d = dialog('help', PAGES[PAGE].title + ' gate: keys', [
    h('div', { class: 'keys' }, rows.map(([keys, what]) => h('div', null, h('span', { class: 'k' }, kbd(...keys)), h('span', { text: what })))),
    h('p', { class: 'dlg-sub', text: 'How this gate works' }),
    h('div', { class: 'how' }, HOW[PAGE].map(t => h('p', { text: t })))],
    [h('button', { class: 'btn', type: 'button', text: 'Close', onclick: () => d.close() })]);
  d.querySelector('.dlg-f .btn').focus();
}

/* ------------------------------------------------------------------- keys

   A whole gate can be done from the keyboard. Letters act on the photograph
   under the hand wherever the focus is, except while typing; Escape always
   leads back to the table.                                                    */

function hotSave() {
  const a = S.mode === 'served' && byRole('save');
  if (a) ask(a.name);
  else if (BTN.copy_picks || BTN.copy_marks) (BTN.copy_picks || BTN.copy_marks).click();
}

function hotForward() {
  const a = S.mode === 'served' && byRole('forward');
  if (a) ask(a.name);
  else if (BTN.copy_approve || BTN.copy_picks) (BTN.copy_approve || BTN.copy_picks).click();
}

function cycle(list, cur, d) {
  const k = list.indexOf(cur);
  return list[(k + d + list.length) % list.length];
}

function onKey(e) {
  if (e.defaultPrevented || document.querySelector('dialog[open]')) return;
  const el = e.target, tag = el.tagName;
  const typing = tag === 'TEXTAREA' || tag === 'SELECT' || (tag === 'INPUT' && el.type !== 'checkbox') || el.isContentEditable;
  const mod = e.metaKey || e.ctrlKey;
  const key = e.key.length === 1 ? e.key.toLowerCase() : e.key;
  const R = S.review;
  const hit = fn => { e.preventDefault(); fn(); };

  if (mod && key === 's') return hit(hotSave);
  if (mod && key === 'Enter') return hit(hotForward);
  if (key === 'Escape') {
    if (typing) return hit(toTable);
    if (E.copyMenu && !E.copyMenu.pop.hidden) return hit(() => { E.copyMenu.pop.hidden = true; E.copyMenu.tog.focus(); });
    if (R) return hit(closeReview);
    return;
  }
  if (typing || mod || e.altKey) return;
  if (key === '?') return hit(openHelp);
  const none = !N || TILE[S.sel].hidden;          // the filter left nothing on the table
  if (none && key !== 'f' && key !== 'm') return;
  const control = tag === 'BUTTON' || tag === 'SUMMARY' || tag === 'A' || tag === 'INPUT';
  if (control && (key === ' ' || key === 'Enter')) return;
  if (el.classList && el.classList.contains('w-knob') && key.startsWith('Arrow')) return;

  const i = S.sel;
  switch (key) {
    case 'ArrowLeft': return hit(() => (e.shiftKey && R && R.view === 'wipe' ? nudgeWipe(-5) : step(-1)));
    case 'ArrowRight': return hit(() => (e.shiftKey && R && R.view === 'wipe' ? nudgeWipe(5) : step(1)));
    case 'ArrowUp': return hit(() => (R ? step(-1) : stepRow(-1)));
    case 'ArrowDown': return hit(() => (R ? step(1) : stepRow(1)));
    case 'Home': return hit(() => select(visible()[0]));
    case 'End': return hit(() => { const v = visible(); select(v[v.length - 1]); });
    case '[': return hit(() => stepRoom(-1));
    case ']': return hit(() => stepRoom(1));
    case 'Enter': if (!R) return hit(() => openReview(i)); return;
    case 'm': return hit(() => setMat(cycle(MATS.map(m => m[0]), S.mat, e.shiftKey ? -1 : 1), true));
    case 'f': return hit(() => setFilter(cycle(FILTERS.map(f => f[0]), S.filter, e.shiftKey ? -1 : 1)));
    case '-': case '_': if (PAGE !== 'watermark') return hit(() => setSize(SIZES[Math.max(0, SIZES.findIndex(s => s[0] === S.size) - 1)][0], true)); return;
    case '=': case '+': if (PAGE !== 'watermark') return hit(() => setSize(SIZES[Math.min(2, SIZES.findIndex(s => s[0] === S.size) + 1)][0], true)); return;
    case 'i': if (R) return hit(toggleInsp); return;
    case 'n': return hit(() => { const t = I.note || I.text; if (t) { if (R && !S.inspOpen) toggleInsp(); t.focus(); } });
    default: break;
  }

  if (PAGE === 'selection') {
    if (key === 'p' || key === ' ') return hit(() => setPick(i, !pick[i]));
    if (key === 'r') return hit(() => { if (R && !S.inspOpen) toggleInsp(); if (I.room) I.room.focus(); });
  } else if (PAGE === 'edit') {
    if (key === 'x') return hit(() => { if (R && !S.inspOpen) toggleInsp(); setRedo(i, !redo[i], true); });
    if (key === 'a' || key === 'b' || key === 'c') return hit(() => (R ? setPane(key) : openReview(i, { view: 'flip', pane: key })));
    if (key === ' ') return hit(() => (R ? cyclePane() : openReview(i, { view: 'flip', pane: 'b' })));
    if (key === 'w') return hit(() => (R ? setView('wipe') : openReview(i, { view: 'wipe' })));
    if (key === 's') return hit(() => (R ? setView('sbs') : openReview(i, { view: 'sbs' })));
  } else {
    if (key === 'x') return hit(() => setRedo(i, !redo[i], false));
    if ('1234'.includes(key)) return hit(() => setInk(i, INKS[Number(key) - 1][0]));
    if (key === 'z') return hit(() => { if (!R) openReview(i, { zoom: true }); else { R.zoom = !R.zoom; paintReview(); } });
  }
}

/* ---------------------------------------------------------------- start-up */

function indexOf(token) {
  if (!token || !N) return -1;
  if (/^\d+$/.test(token)) return Math.max(0, Math.min(N - 1, Number(token) - 1));
  return ITEMS.findIndex(it => it.name === token || it.file === token);
}

function start() {
  document.title = 'Job ' + PE.job.number + ', ' + PAGES[PAGE].title.toLowerCase() + ' review';
  document.documentElement.lang = 'en';

  E.app = $('#app');
  E.app.className = 'app';
  E.app.dataset.page = PAGE;
  E.band = h('div', { class: 'band', role: 'note', hidden: true });
  E.insp = h('aside', { class: 'insp', 'aria-label': 'Selected photograph' });
  E.rvInsp = h('aside');
  E.app.append(buildHead(), E.band, buildRail(), buildDesk(), E.insp, buildBar());
  BUILD[PAGE]();
  ROOMS.forEach(r => E.roomSel.append(h('option', { value: r.id, text: r.id })));
  ITEMS.forEach((it, i) => paintTile(i));

  setMat(MATS.some(m => m[0] === Q.get('mat')) ? Q.get('mat') : (store.get('mat') || 'black'));
  setSize(Q.get('size') || store.get('size.' + PAGE) || 'm');
  S.inspOpen = (Q.get('inspector') || store.get('insp') || '1') !== '0';

  E.table.addEventListener('scroll', spy, { passive: true });
  window.addEventListener('resize', spy);
  document.addEventListener('keydown', onKey);

  /* The first click on a photograph puts it under the hand; a click on the one
     already there opens it. A double click therefore opens, as it should. */
  E.table.addEventListener('click', e => {
    const tile = e.target.closest('[data-i]');
    if (!tile || e.target.closest('.box, .tick, button, .badge')) return;
    const i = Number(tile.dataset.i);
    const pic = e.target.closest('.ph, .crop');
    if (pic && i === S.sel) {
      const pane = e.target.closest('[data-pane]');
      openReview(i, PAGE === 'edit' && pane && !pane.classList.contains('is-missing') ? { view: 'flip', pane: pane.dataset.pane } : null);
      return;
    }
    select(i, { still: true });
  });

  /* A button pressed with the mouse hands the focus back to the table, so the
     next key is about a photograph again. Pressed from the keyboard it keeps the
     focus, as a keyboard user expects. */
  document.addEventListener('click', e => {
    if (!e.detail) return;
    const b = e.target.closest('button');
    if (b && !b.closest('dialog, .console, .menu') && document.activeElement === b) toTable();
  });

  /* Leaving with marks that are in no file loses them: the page asks first. */
  window.addEventListener('beforeunload', e => {
    if (!S.dirty || S.ended) return;
    e.preventDefault();
    e.returnValue = '';
  });

  Server.probe().then(st => {
    S.mode = st.on ? 'served' : st.why;
    if (st.on) ACTIONS = mergeActions(st.actions);
    E.app.dataset.mode = S.mode;
    paintBand();
    buildButtons();
    setSize(S.size);
    setFilter(FILTERS.some(f => f[0] === Q.get('filter')) ? Q.get('filter') : 'all');
    paintCounts();
    if (st.on && st.closed) endState();

    if (N) {
      const first = indexOf(Q.get('sel'));
      const rv = indexOf(Q.get('review'));
      const v = visible();
      select(rv >= 0 ? rv : first >= 0 ? first : (v.length ? v[0] : 0), { still: true });
      if (Q.get('room')) jumpRoom(Q.get('room'));
      else if (first >= 0 || rv >= 0) TILE[S.sel].scrollIntoView({ block: tallRows() ? 'start' : 'center' });
      spy();
      E.table.focus({ preventScroll: true });

      if (rv >= 0) {
        const o = {};
        if (['sbs', 'flip', 'wipe'].includes(Q.get('view'))) o.view = Q.get('view');
        if (['a', 'b', 'c'].includes(Q.get('pane'))) { o.pane = Q.get('pane'); if (o.view === 'wipe') o.before = o.pane === 'b' ? 'a' : o.pane; }
        openReview(rv, o);
      }
    } else {
      paintInspector();
    }
    if (st.on && st.running && !S.ended) attach(st.running);
    if (Q.get('help')) openHelp();
  });
}

start();

})();
