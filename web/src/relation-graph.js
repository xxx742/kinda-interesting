// Contextual local knowledge graph for Connections (Reader and My Insights). Pure functions over stored framework-knowledge
// records plus user-initiated discovery candidates. Questions and mechanism names are temporary, in-memory overlays.
import {disposition} from './framework-links.js';

const KIND_ORDER = {SAVED: 0, METHOD: 1, CHAPTER: 2};
export const nodeKind = n => n.kind === 'BOOK_CHAPTER' ? 'CHAPTER' : n.saved_framework_id ? 'SAVED' : 'METHOD';
const usableRelations = (knowledge, nodes) => (knowledge?.relationships || []).filter(r => r.binding_valid && nodes.has(r.a.id) && nodes.has(r.b.id)).map(r => ({...r, disposition: disposition(r)}));

// A source method the user saved is one framework with two catalog entries (saved:… and method:…). Leads, centres and
// edges always use the saved entry, so one framework is one node.
export function canonicalIds(knowledge) {
  const nodes = knowledge?.nodes || [], key = n => n.analysis_id + '|' + n.method_id;
  const saved = new Map(nodes.filter(n => n.saved_framework_id).map(n => [key(n), n.id]));
  const twin = new Map(nodes.filter(n => !n.saved_framework_id && n.analysis_id && saved.has(key(n))).map(n => [n.id, saved.get(key(n))]));
  return id => twin.get(id) || id;
}

// The one visual centre. A Saved Framework when there is one; otherwise an explicitly labelled source-derived primary method.
// `centerId` is any object the reader picked from centresFor: choosing it changes the view only, never what is stored.
export function anchorFor(knowledge, {item, savedId, centerId, analysisId} = {}) {
  const nodes = knowledge?.nodes || [];
  const picked = centerId && nodes.find(n => n.id === centerId && n.item === item);
  if (picked) return {id: picked.id, basis: picked.saved_framework_id ? 'SAVED' : 'METHOD'};
  if (savedId && nodes.some(n => n.id === 'saved:' + savedId)) return {id: 'saved:' + savedId, basis: 'SAVED'};
  const own = nodes.filter(n => n.item === item && n.kind !== 'BOOK_CHAPTER');
  if (!own.length) return null;
  const degree = id => (knowledge.relationships || []).filter(r => r.binding_valid && (r.a.id === id || r.b.id === id) && disposition(r) !== 'NOT_RECOMMENDED').length;
  const rank = (a, b) => degree(b.id) - degree(a.id) || (b.analysis_id === analysisId) - (a.analysis_id === analysisId) || String(a.method_id).localeCompare(String(b.method_id)) || a.id.localeCompare(b.id);
  const saved = own.filter(n => n.saved_framework_id).sort(rank);
  if (saved.length) return {id: saved[0].id, basis: 'SAVED'};
  return {id: own.sort(rank)[0].id, basis: 'PRIMARY_METHOD'};
}

// Every Saved Framework of one item can be the centre; the default stays anchorFor's choice.
export const savedCenters = (knowledge, item) => (knowledge?.nodes || []).filter(n => n.item === item && n.saved_framework_id && n.kind !== 'BOOK_CHAPTER').sort((a, b) => String(a.name).localeCompare(String(b.name)) || a.id.localeCompare(b.id));

// Everything of one item that can be the centre: its Saved Frameworks, then its unsaved source methods (of the Deep Dive
// version in view when given). A saved method's twin is not offered twice. Picking an unsaved method saves nothing.
export function centresFor(knowledge, item, analysisId) {
  const canon = canonicalIds(knowledge), own = (knowledge?.nodes || []).filter(n => n.item === item && n.kind !== 'BOOK_CHAPTER' && canon(n.id) === n.id);
  const methods = own.filter(n => !n.saved_framework_id), inView = methods.filter(n => n.analysis_id === analysisId);
  const byName = (a, b) => String(a.name).localeCompare(String(b.name)) || a.id.localeCompare(b.id);
  return [...own.filter(n => n.saved_framework_id).sort(byName), ...(inView.length ? inView : methods).sort(byName)];
}

// Leads seen from one centre. A lead record belongs to the whole page; the centre is only a lens over it. Direct leads
// have the centre as an endpoint and are turned to start there; the page's other leads come back separately, never as
// links of the centre. One unordered pair is one lead: duplicate records keep the best-scoring one and list the others.
export function scopeLeads(candidates, center, canon = id => id) {
  const pairs = new Map();
  for (const c of candidates) {
    const a = canon(c.a.id), b = canon(c.b.id);
    if (a === b) continue;
    const key = [a, b].sort().join('|'), prev = pairs.get(key);
    const records = [...(prev?.records || []), c.id];
    const best = !prev || c.score > prev.score ? {...c, a: {...c.a, id: a}, b: {...c.b, id: b}} : prev;
    pairs.set(key, {...best, records});
  }
  const direct = [], other = [];
  for (const c of pairs.values()) {
    if (c.a.id === center) direct.push(c);
    else if (c.b.id === center) direct.push({...c, a: c.b, b: c.a, evidence: [...c.evidence].reverse()});
    else other.push({...c, context: true});
  }
  const order = (x, y) => y.score - x.score || x.id.localeCompare(y.id);
  return {direct: direct.sort(order), other: other.sort(order)};
}

// Stored relationships around the anchor. One hop by default; the second hop only on explicit expansion.
// A relationship the quality review did not recommend is not drawn: it means "do not establish this link", not that a
// source argues against it. Such records are returned separately for the audit view, with their reasons.
export function contextGraph(knowledge, {anchor, includeRejected = false, expand = false, candidates = []} = {}) {
  const nodes = new Map((knowledge?.nodes || []).map(n => [n.id, n]));
  if (!anchor || !nodes.has(anchor)) return {anchor: null, nodes: [], relations: [], mechanisms: [], evidence: [], candidates: [], rejected: [], hidden: {second: 0, rejected: 0, unbound: 0}};
  const all = usableRelations(knowledge, nodes);
  const usable = all.filter(r => includeRejected || r.disposition !== 'NOT_RECOMMENDED');
  const hop = new Map([[anchor, 0]]);
  for (let d = 0; d < 2; d++) for (const r of usable) for (const [x, y] of [[r.a.id, r.b.id], [r.b.id, r.a.id]]) if (hop.get(x) === d && !hop.has(y)) hop.set(y, d + 1);
  const second = [...hop.values()].filter(h => h === 2).length;
  if (!expand) for (const [id, h] of [...hop]) if (h === 2) hop.delete(id);
  const live = candidates.filter(c => c.binding_valid && nodes.has(c.a.id) && nodes.has(c.b.id));
  for (const c of live) for (const id of [c.a.id, c.b.id]) if (!hop.has(id)) hop.set(id, 'candidate');
  const inGraph = id => hop.has(id);
  // A stored relationship between two lead-only objects belongs to another context, not this one.
  const relations = usable.filter(r => inGraph(r.a.id) && inGraph(r.b.id) && (hop.get(r.a.id) !== 'candidate' || hop.get(r.b.id) !== 'candidate'));
  const mechanisms = relations.filter(r => r.disposition === 'RECOMMENDED' || userSaved(r)).map(r => ({id: 'rel:' + r.id, relation: r, label: mechanismLabel(r)}));
  // Evidence is grouped per source and role, so the bottom band stays a handful of compact groups.
  // Evidence comes only from the relationships drawn here. It is a challenge only when the record itself says so: a
  // contrasting relationship, or a quote stored with role "challenge" (semantic comparison).
  const groups = new Map(), core = id => hop.has(id) && hop.get(id) !== 'candidate';
  for (const r of relations) {
    for (const e of r.evidence || []) {
      if (!core(e.node_id)) continue;
      const role = e.role === 'challenge' || r.type === 'CONTRASTS_WITH' ? 'challenge' : 'support';
      const item = nodes.get(e.node_id).item, key = 'ev:' + item + ':' + role;
      if (!groups.has(key)) groups.set(key, {id: key, item, role, items: [], nodes: new Set(), relations: new Set()});
      const g = groups.get(key);
      if (!g.items.some(x => x.paragraph_id === e.paragraph_id && x.start === e.start)) g.items.push({...e, relation: r.id});
      g.nodes.add(e.node_id); g.relations.add(r.id);
    }
  }
  const evidence = [...groups.values()].map(g => ({...g, nodes: [...g.nodes], relations: [...g.relations]}));
  return {anchor, nodes: [...hop].map(([id, h]) => ({...nodes.get(id), hop: h})), relations, mechanisms, evidence,
    candidates: live.map(c => ({...c, id: 'cand:' + c.id, record: c.id})),
    rejected: all.filter(r => r.disposition === 'NOT_RECOMMENDED' && (core(r.a.id) || core(r.b.id))),
    hidden: {second: expand ? 0 : second, rejected: includeRejected ? 0 : all.filter(r => r.disposition === 'NOT_RECOMMENDED' && (inGraph(r.a.id) || inGraph(r.b.id))).length,
             unbound: (knowledge?.relationships || []).filter(r => !r.binding_valid && (inGraph(r.a.id) || inGraph(r.b.id))).length}};
}

// A short mechanism name taken from the stored quality wording; the full text stays in the Inspector.
// A relationship the user saved from a model comparison is named by the comparison's own shared mechanism (AI wording).
export const userSaved = r => r.origin === 'USER_SAVED_SEMANTIC_CANDIDATE';
export function mechanismLabel(r) {
  let t = ((userSaved(r) ? r.shared_mechanism : '') || r.quality?.relationship || r.quality?.summary || r.reason || '').trim();
  const colon = t.indexOf('：');
  if (colon > 0 && colon <= 6) t = t.slice(colon + 1);
  t = t.split(/[，。；：,;]/)[0];
  const is = t.indexOf('是');
  if (is > 1 && is <= 10) t = t.slice(0, is);
  return t.length > 20 ? t.slice(0, 19) + '…' : t;
}

// AI-proposed organising questions from existing Research Focus records, matched by their own keywords against the
// context. Never persisted; absent when nothing matches well enough. At most two.
export function proposeQuestions(rf, graph, describe = () => '') {
  if (!rf?.questions?.length || !graph.nodes.length) return [];
  const text = [...graph.nodes.map(n => n.name + describe(n)), ...graph.relations.flatMap(r => [r.reason, r.quality?.gain, r.quality?.shared_mechanism, r.quality?.summary])].filter(Boolean).join(' ');
  const count = k => text.split(k).length - 1;
  const scored = rf.questions.map(q => ({...q, matched: (q.keywords || []).filter(k => text.includes(k))})).filter(q => q.matched.length >= 2)
    .map(q => ({...q, weight: q.matched.reduce((s, k) => s + count(k), 0)})).sort((a, b) => b.weight - a.weight || b.matched.length - a.matched.length || a.id.localeCompare(b.id));
  return scored.filter((q, i) => i === 0 || (i === 1 && q.weight * 2 >= scored[0].weight)).map(q => ({id: 'question:' + q.id, text: q.text, status: q.status, rf_version: rf.rf_version, question_id: q.id, matched: q.matched}));
}

// Geometry in viewBox units. Positions depend only on the context (anchor, expansion, candidates), never on the selection.
export const BOX = {anchor: [224, 108], question: [300, 50], node: [188, 54], pill: [108, 36], evidence: [164, 50]};
const CX = 0, INNER = 330, OUTER = 572, ROW = 66, HEADER = 26, QY = 0;
export function layoutGraph(graph, questions = [], describe = () => null) {
  const P = {}, labels = [];
  if (!graph.anchor) return {P, labels, edges: [], bounds: {x: 0, y: 0, w: 1, h: 1}, core: {x: 0, y: 0, w: 1, h: 1}};
  const anchor = graph.nodes.find(n => n.id === graph.anchor);
  const others = graph.nodes.filter(n => n.id !== graph.anchor);
  // Sources become side groups; the anchor's own source starts on the left; sides are balanced by node count.
  const side = {};
  const place = (ring) => {
    const byItem = new Map();
    for (const n of others.filter(n => ring(n))) byItem.set(n.item, [...(byItem.get(n.item) || []), n]);
    const count = s => Object.values(side).filter(v => v === s).length;
    const groups = [...byItem.entries()].sort(([a, x], [b, y]) => (b === anchor.item) - (a === anchor.item) || y.length - x.length || a.localeCompare(b));
    for (const [item, ns] of groups) {
      const prior = Object.entries(side).find(([id]) => graph.nodes.find(n => n.id === id)?.item === item)?.[1];
      const s = item === anchor.item ? 'L' : prior || (count('L') <= count('R') ? 'L' : 'R');
      ns.forEach(n => { side[n.id] = s; });
    }
  };
  place(n => n.hop === 1 || n.hop === 'candidate'); place(n => n.hop === 2);
  const columns = {};
  for (const n of others) {
    const key = side[n.id] + (n.hop === 2 ? 'O' : 'I');
    (columns[key] ||= []).push(n);
  }
  const colHeight = ns => { const items = [...new Set(ns.map(n => n.item))]; return items.length * HEADER + ns.length * ROW - 14; };
  const tallest = Math.max(BOX.anchor[1] + 40, ...Object.values(columns).map(colHeight));
  const AY = QY + BOX.question[1] / 2 + 44 + tallest / 2;
  for (const [key, ns] of Object.entries(columns)) {
    const x = (key[0] === 'L' ? -1 : 1) * (key[1] === 'O' ? OUTER : INNER);
    ns.sort((a, b) => (b.item === anchor.item) - (a.item === anchor.item) || a.item.localeCompare(b.item) || KIND_ORDER[nodeKind(a)] - KIND_ORDER[nodeKind(b)] || (a.hop === 'candidate') - (b.hop === 'candidate') || a.name.localeCompare(b.name));
    let y = AY - colHeight(ns) / 2, last = null;
    for (const n of ns) {
      if (n.item !== last) { labels.push({x, y: y + 12, text: sourceHeading(describe(n.item))}); y += HEADER; last = n.item; }
      P[n.id] = {x, y: y + BOX.node[1] / 2, w: BOX.node[0], h: BOX.node[1]};
      y += ROW;
    }
  }
  P[anchor.id] = {x: CX, y: AY, w: BOX.anchor[0], h: BOX.anchor[1]};
  questions.forEach((q, i) => { P[q.id] = {x: CX + (questions.length > 1 ? (i ? 1 : -1) * (BOX.question[0] / 2 + 14) : 0), y: QY, w: BOX.question[0], h: BOX.question[1]}; });
  const columnBottom = Math.max(AY + BOX.anchor[1] / 2, ...others.map(n => P[n.id].y + P[n.id].h / 2));
  // Evidence groups sit under their source, ordered left to right by where that source's nodes are.
  const EY = columnBottom + 86;
  const meanX = g => g.nodes.reduce((s, id) => s + (P[id]?.x ?? 0), 0) / (g.nodes.length || 1);
  const evs = [...graph.evidence].sort((a, b) => meanX(a) - meanX(b) || (a.role === 'challenge') - (b.role === 'challenge') || a.id.localeCompare(b.id));
  const step = BOX.evidence[0] + 18, start = CX - (evs.length - 1) * step / 2;
  evs.forEach((g, i) => { P[g.id] = {x: start + i * step, y: EY, w: BOX.evidence[0], h: BOX.evidence[1]}; });
  const edges = edgeGeometry(graph, questions, P, columnBottom);
  const boxes = [...Object.values(P), ...edges.filter(e => e.pill).map(e => e.pill)];
  const bounds = box(boxes, 20);
  const coreBoxes = [P[anchor.id], ...questions.map(q => P[q.id]), ...others.filter(n => n.hop !== 2).map(n => P[n.id]), ...evs.map(g => P[g.id])];
  return {P, labels, edges, bounds, core: box(coreBoxes, 20), anchorY: AY};
}
// A small network keeps normal text size: the view never shrinks below a minimum extent, centred on its content.
export const MIN_VIEW = {w: 860, h: 420};
const box = (bs, m) => {
  const x0 = Math.min(...bs.map(b => b.x - b.w / 2)) - m, x1 = Math.max(...bs.map(b => b.x + b.w / 2)) + m, y0 = Math.min(...bs.map(b => b.y - b.h / 2)) - m, y1 = Math.max(...bs.map(b => b.y + b.h / 2)) + m;
  const w = Math.max(x1 - x0, MIN_VIEW.w), h = Math.max(y1 - y0, MIN_VIEW.h);
  return {x: (x0 + x1 - w) / 2, y: (y0 + y1 - h) / 2, w, h};
};
const sourceHeading = d => d ? clip(d.label || d.title, 16) : '来源';
const clip = (t, n) => t.length > n ? t.slice(0, n - 1) + '…' : t;

function edgeGeometry(graph, questions, P, columnBottom) {
  const A = P[graph.anchor];
  const edge = (a, b) => {
    const pa = P[a], pb = P[b];
    if (!pa || !pb) return null;
    if (a === graph.anchor || b === graph.anchor) {
      // Anchor to a side node: a curve leaves the anchor's flank and runs level into the node; the pill sits on the level part.
      const n = a === graph.anchor ? pb : pa, dir = Math.sign(n.x - A.x) || 1;
      const ax = A.x + dir * A.w / 2, nx = n.x - dir * n.w / 2, mid = (ax + nx) / 2, ay = A.y + Math.max(-A.h / 2 + 12, Math.min(A.h / 2 - 12, (n.y - A.y) * 0.25));
      return {d: `M${ax},${ay} C${ax + dir * 50},${ay} ${mid - dir * 60},${n.y} ${mid},${n.y} L${nx},${n.y}`, mid: {x: mid, y: n.y}};
    }
    if (Math.sign(pa.x) === Math.sign(pb.x)) {
      if (pa.x === pb.x) {
        // Same column: an arc on the outer side, away from the anchor.
        const dir = Math.sign(pa.x) || 1, x = pa.x + dir * pa.w / 2, bulge = x + dir * (34 + Math.abs(pa.y - pb.y) / 8);
        return {d: `M${x},${pa.y} C${bulge},${pa.y} ${bulge},${pb.y} ${x},${pb.y}`, mid: {x: bulge - dir * 8, y: (pa.y + pb.y) / 2}};
      }
      const [i, o] = Math.abs(pa.x) < Math.abs(pb.x) ? [pa, pb] : [pb, pa], dir = Math.sign(o.x);
      const x1 = i.x + dir * i.w / 2, x2 = o.x - dir * o.w / 2, m = (x1 + x2) / 2;
      return {d: `M${x1},${i.y} C${m},${i.y} ${m},${o.y} ${x2},${o.y}`, mid: {x: m, y: (i.y + o.y) / 2}};
    }
    // Opposite sides: routed through the corridor under the anchor and columns, never across boxes.
    const y = columnBottom + 30, ya = pa.y + pa.h / 2, yb = pb.y + pb.h / 2;
    return {d: `M${pa.x},${ya} C${pa.x},${y} ${pb.x},${y} ${pb.x},${yb}`, mid: {x: (pa.x + pb.x) / 2, y: y - 4}};
  };
  const out = [];
  for (const r of graph.relations) {
    const g = edge(r.a.id, r.b.id); if (!g) continue;
    // Recommended relationships carry their mechanism; a user-saved one carries the comparison's mechanism plus its state label.
    const saved = userSaved(r) && !!mechanismLabel(r), mech = r.disposition === 'RECOMMENDED' || saved;
    out.push({id: 'rel:' + r.id, kind: 'relation', relation: r, d: g.d, label: saved ? {x: g.mid.x, y: g.mid.y + BOX.pill[1] / 2 + 13} : mech ? null : g.mid,
      pill: mech ? {x: g.mid.x, y: g.mid.y, w: BOX.pill[0], h: BOX.pill[1]} : null});
  }
  for (const c of graph.candidates) { const g = edge(c.a.id, c.b.id); if (g) out.push({id: c.id, kind: 'candidate', candidate: c, d: g.d, label: g.mid}); }
  for (const q of questions) out.push({id: 'ql:' + q.id, kind: 'question', question: q, d: `M${P[q.id].x},${P[q.id].y + P[q.id].h / 2} L${A.x + (P[q.id].x - A.x) * 0.3},${A.y - A.h / 2}`});
  for (const g of graph.evidence) {
    // One thin line per group, to the node of that source nearest the group.
    const target = g.nodes.filter(id => P[id]).sort((a, b) => Math.abs(P[a].x - P[g.id].x) - Math.abs(P[b].x - P[g.id].x) || a.localeCompare(b))[0];
    if (target) out.push({id: 'evl:' + g.id, kind: 'evidence', evidence: g, node: target, d: `M${P[g.id].x},${P[g.id].y - P[g.id].h / 2} L${P[target].x},${P[target].y + P[target].h / 2}`});
  }
  // Relation labels and pills must never collide: nudge later ones down until clear.
  const placed = [];
  for (const e of out.filter(e => e.pill || e.label)) {
    const b = e.pill || {x: e.label.x, y: e.label.y, w: 56, h: 18};
    while (placed.some(p => Math.abs(p.x - b.x) < (p.w + b.w) / 2 + 4 && Math.abs(p.y - b.y) < (p.h + b.h) / 2 + 4)) { b.y += 8; if (e.label) e.label.y = b.y; }
    placed.push(b);
  }
  return out;
}

// What a click highlights: the element plus its direct neighbours. Layout is untouched.
export function neighbourhood(graph, questions, selected) {
  if (!selected) return null;
  const keep = new Set([selected]);
  const rel = id => graph.relations.find(r => 'rel:' + r.id === id);
  const addRel = r => { keep.add('rel:' + r.id); keep.add(r.a.id); keep.add(r.b.id); graph.evidence.filter(g => g.relations.includes(r.id)).forEach(g => { keep.add(g.id); keep.add('evl:' + g.id); }); };
  const r = rel(selected);
  if (r) addRel(r);
  const c = graph.candidates.find(c => c.id === selected);
  if (c) { keep.add(c.a.id); keep.add(c.b.id); }
  const g = graph.evidence.find(g => g.id === selected);
  if (g) { keep.add('evl:' + g.id); g.nodes.forEach(id => keep.add(id)); g.relations.forEach(id => keep.add('rel:' + id)); }
  const q = questions.find(q => q.id === selected);
  if (q) { keep.add('ql:' + q.id); keep.add(graph.anchor); graph.mechanisms.forEach(m => keep.add(m.id)); }
  if (graph.nodes.some(n => n.id === selected)) {
    graph.relations.filter(r => r.a.id === selected || r.b.id === selected).forEach(r => { keep.add('rel:' + r.id); keep.add(r.a.id); keep.add(r.b.id); });
    graph.candidates.filter(c => c.a.id === selected || c.b.id === selected).forEach(c => { keep.add(c.id); keep.add(c.a.id); keep.add(c.b.id); });
    graph.evidence.filter(g => g.nodes.includes(selected)).forEach(g => { keep.add(g.id); keep.add('evl:' + g.id); });
    if (selected === graph.anchor) questions.forEach(q => { keep.add(q.id); keep.add('ql:' + q.id); });
  }
  return keep;
}

export function boxesOverlap(P, pad = 4) {
  const b = Object.entries(P);
  for (let i = 0; i < b.length; i++) for (let j = i + 1; j < b.length; j++) {
    const [, p] = b[i], [, q] = b[j];
    if (Math.abs(p.x - q.x) < (p.w + q.w) / 2 + pad && Math.abs(p.y - q.y) < (p.h + q.h) / 2 + pad) return [b[i][0], b[j][0]];
  }
  return null;
}

// Lines measured in CJK-character widths (Latin about half), broken between words rather than inside them.
const width = c => /[\u2E80-\uFFFF]/.test(c) ? 1 : 0.56;
const alnum = c => /[A-Za-z0-9]/.test(c || '');
export function wrapLabel(text, perLine = 13, lines = 2) {
  const out = []; let i = 0;
  while (i < text.length && out.length < lines) {
    let j = i, u = 0;
    while (j < text.length && u + width(text[j]) <= perLine) u += width(text[j++]);
    if (j < text.length && alnum(text[j]) && alnum(text[j - 1])) {
      let b = j - 1;
      while (b > i && alnum(text[b - 1])) b--;
      if (b > i) j = b;
    }
    out.push(text.slice(i, j).trim()); i = j;
    while (text[i] === ' ') i++;
  }
  if (i < text.length && out.length) {
    let last = out[out.length - 1], u = [...last].reduce((s, c) => s + width(c), 0);
    while (last && u > perLine - 1) { u -= width(last.at(-1)); last = last.slice(0, -1); }
    out[out.length - 1] = last.trimEnd() + '…';
  }
  // Two lines with a stub second line read badly: split the text evenly instead, at a dash or space when one is near.
  if (lines === 2 && out.length === 2 && i >= text.length && out[1].length <= 3 && text.length <= perLine * 2) {
    const mid = Math.ceil(text.length / 2), near = [...text].map((c, k) => /[—–\-\s·/]/.test(c) ? k + 1 : -1).filter(k => k > 0 && Math.abs(k - mid) <= 3);
    const cut = near.length ? near.sort((x, y) => Math.abs(x - mid) - Math.abs(y - mid))[0] : mid;
    return [text.slice(0, cut).trim(), text.slice(cut).trim()];
  }
  return out;
}

// Whole items joined with a separator, packed into lines; an item is only wrapped when it alone exceeds a line.
export function packLabels(items, perLine = 17, lines = 2, sep = ' · ') {
  const out = []; let line = '';
  for (const it of items) {
    const next = line ? line + sep + it : it;
    if ([...next].reduce((s, c) => s + width(c), 0) <= perLine) { line = next; continue; }
    if (line) out.push(line);
    line = it;
  }
  if (line) out.push(line);
  if (out.length <= lines) return out.flatMap(l => [...l].reduce((s, c) => s + width(c), 0) > perLine ? wrapLabel(l, perLine, 1) : [l]);
  const kept = out.slice(0, lines);
  kept[lines - 1] = wrapLabel(kept[lines - 1] + sep + '…', perLine, 1)[0];
  return kept;
}

// View box arithmetic for pan / zoom. Zoom is limited relative to the fitted view.
export const ZOOM = {min: 0.6, max: 3};
export function zoomView(view, fit, factor, at = null) {
  const k = Math.min(ZOOM.max, Math.max(ZOOM.min, (fit.w / view.w) * factor)), w = fit.w / k, h = fit.h / k;
  const cx = at ? at.x : view.x + view.w / 2, cy = at ? at.y : view.y + view.h / 2;
  const rx = at ? (at.x - view.x) / view.w : 0.5, ry = at ? (at.y - view.y) / view.h : 0.5;
  return {x: cx - rx * w, y: cy - ry * h, w, h};
}
