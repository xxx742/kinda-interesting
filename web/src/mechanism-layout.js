// Layout for the question → mechanism → source graph, in the same grammar and units as layoutGraph (relation-graph.js):
// the centre in the middle, mechanisms in the two inner columns, questions in the row above, sources in the row below.
// Boxes grow with their text instead of clipping it. Positions depend only on the context, never on the selection.
import {BOX, MIN_VIEW, wrapLabel} from './relation-graph.js';

const INNER = 330, GAP = 14, QY = 0, ANCHOR_W = 248, QUESTION_W = BOX.question[0], NODE_W = BOX.node[0] + 12, SOURCE_W = 176;
const height = (lines, sub, base, line = 16) => Math.max(base, 24 + lines.length * line + (sub ? 16 : 0));

// ctx: {anchor:{id,title,sub}, top:[{id,title,sub}], sides:[{id,title,sub}], bottom:[{id,title,sub}],
//       edges:[{id,a,b,kind:'link'|'up'|'down'|'context',cls,pill}]} — a/b are node ids; 'up' joins a side to a top box.
export function mechanismLayout(ctx) {
  const P = {}, labels = [];
  const nb = id => ctx.edges.filter(e => e.a === id || e.b === id).map(e => e.a === id ? e.b : e.a);
  // Sides: mechanisms tied to questions first, then split into balanced left / right columns.
  const sides = ctx.sides.map((s, i) => ({...s, i, lines: wrapLabel(s.title, 13, 4), up: nb(s.id).filter(x => ctx.top.some(t => t.id === x)).length}))
    .map(s => ({...s, h: height(s.lines, s.sub, BOX.node[1])}));
  const order = [...sides].sort((a, b) => b.up - a.up || a.i - b.i);
  const L = [], R = [];
  order.forEach(s => (L.reduce((t, x) => t + x.h, 0) <= R.reduce((t, x) => t + x.h, 0) ? L : R).push(s));
  const colH = col => col.reduce((t, s) => t + s.h, 0) + Math.max(0, col.length - 1) * GAP;
  const anchorLines = wrapLabel(ctx.anchor.title, 14, 5);
  const anchorH = Math.max(BOX.anchor[1], 34 + anchorLines.length * 19 + 22);
  const tops = ctx.top.map(t => ({...t, lines: wrapLabel(t.title, 19, 4)}));
  const topH = tops.length ? Math.max(...tops.map(t => height(t.lines, t.sub, BOX.question[1]))) : 0;
  const tallest = Math.max(anchorH + 40, colH(L), colH(R));
  const AY = (tops.length ? QY + topH / 2 + 56 : 0) + tallest / 2;
  for (const [col, sign] of [[L, -1], [R, 1]]) {
    let y = AY - colH(col) / 2;
    if (col.length) labels.push({x: sign * INNER, y: y - 14, text: ctx.sideHeading || '机制（Framework）'});
    for (const s of col) { P[s.id] = {x: sign * INNER, y: y + s.h / 2, w: NODE_W, h: s.h, lines: s.lines, sub: s.sub}; y += s.h + GAP; }
  }
  P[ctx.anchor.id] = {x: 0, y: AY, w: ANCHOR_W, h: anchorH, lines: anchorLines, sub: ctx.anchor.sub};
  // Rows above and below follow the mean position of what they connect to, so lines rarely cross.
  const meanX = id => { const xs = nb(id).map(x => P[x]?.x).filter(x => x != null); return xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : 0; };
  const row = (items, w, y, wrap, base, key) => {
    const sorted = [...items].sort((a, b) => meanX(a.id) - meanX(b.id) || a.i - b.i);
    const step = w + 18, start = -(sorted.length - 1) * step / 2;
    sorted.forEach((t, k) => { const lines = t.lines || wrapLabel(t.title, wrap, 4); P[t.id] = {x: start + k * step, y, w, h: key === 'top' ? topH : height(lines, t.sub, base), lines, sub: t.sub}; });
  };
  row(tops.map((t, i) => ({...t, i})), QUESTION_W, QY, 19, BOX.question[1], 'top');
  if (tops.length) labels.push({x: 0, y: QY - topH / 2 - 14, text: ctx.topHeading || '问题'});
  const columnBottom = Math.max(AY + anchorH / 2, ...sides.map(s => P[s.id].y + P[s.id].h / 2));
  const bottom = ctx.bottom.map((b, i) => ({...b, i, lines: wrapLabel(b.title, 11, 3)}));
  const bottomH = bottom.length ? Math.max(...bottom.map(b => height(b.lines, b.sub, BOX.evidence[1]))) : 0;
  const EY = columnBottom + 74 + bottomH / 2;
  row(bottom, SOURCE_W, EY, 11, BOX.evidence[1], 'bottom');
  if (bottom.length) labels.push({x: 0, y: EY - bottomH / 2 - 14, text: ctx.bottomHeading || '来源'});
  const edges = ctx.edges.map(e => ({...e, ...geometry(e, P, ctx.anchor.id)})).filter(e => e.d);
  // Pills never collide: nudge later ones down until clear (as edgeGeometry does).
  const placed = [];
  for (const e of edges.filter(e => e.pill)) {
    const b = e.pill;
    while (placed.some(p => Math.abs(p.x - b.x) < (p.w + b.w) / 2 + 4 && Math.abs(p.y - b.y) < (p.h + b.h) / 2 + 4)) b.y += 8;
    placed.push(b);
  }
  const boxes = [...Object.values(P), ...placed];
  return {P, labels, edges, bounds: frame(boxes, 20), core: frame(boxes, 20)};
}

function geometry(e, P, anchorId) {
  const a = P[e.a], b = P[e.b];
  if (!a || !b) return {};
  if (e.a === anchorId || e.b === anchorId) {
    const A = e.a === anchorId ? a : b, n = e.a === anchorId ? b : a;
    if (Math.abs(n.y - A.y) > A.h / 2 + n.h / 2 && Math.abs(n.x - A.x) < (A.w + n.w) / 2) {
      // a box above (a related question): straight down into the anchor's top edge
      const top = n.y < A.y;
      return {d: `M${n.x},${n.y + (top ? 1 : -1) * n.h / 2} L${A.x + (n.x - A.x) * 0.3},${A.y + (top ? -1 : 1) * A.h / 2}`};
    }
    // anchor to a side box: leaves the anchor's flank and runs level into the box (as in layoutGraph)
    const dir = Math.sign(n.x - A.x) || 1;
    const ax = A.x + dir * A.w / 2, nx = n.x - dir * n.w / 2, mid = (ax + nx) / 2, ay = A.y + Math.max(-A.h / 2 + 12, Math.min(A.h / 2 - 12, (n.y - A.y) * 0.25));
    return {d: `M${ax},${ay} C${ax + dir * 50},${ay} ${mid - dir * 60},${n.y} ${mid},${n.y} L${nx},${n.y}`,
            pill: e.pill ? {x: mid, y: n.y, w: Math.max(64, e.pill.length * 13 + 22), h: 26, text: e.pill} : null};
  }
  // side ↔ row above / below: vertical S-curve between facing edges
  const [hi, lo] = a.y < b.y ? [a, b] : [b, a];
  const y1 = hi.y + hi.h / 2, y2 = lo.y - lo.h / 2, m = (y1 + y2) / 2;
  return {d: `M${hi.x},${y1} C${hi.x},${m} ${lo.x},${m} ${lo.x},${y2}`};
}

const frame = (bs, m) => {
  const x0 = Math.min(...bs.map(b => b.x - b.w / 2)) - m, x1 = Math.max(...bs.map(b => b.x + b.w / 2)) + m, y0 = Math.min(...bs.map(b => b.y - b.h / 2)) - m - 20, y1 = Math.max(...bs.map(b => b.y + b.h / 2)) + m;
  const w = Math.max(x1 - x0, MIN_VIEW.w), h = Math.max(y1 - y0, MIN_VIEW.h);
  return {x: (x0 + x1 - w) / 2, y: (y0 + y1 - h) / 2, w, h};
};

// What a click highlights: the element plus its direct neighbours.
export function mechanismNeighbourhood(edges, selected) {
  if (!selected) return null;
  const keep = new Set([selected]);
  for (const e of edges) if (e.id === selected || e.a === selected || e.b === selected) { keep.add(e.id); keep.add(e.a); keep.add(e.b); }
  return keep;
}
