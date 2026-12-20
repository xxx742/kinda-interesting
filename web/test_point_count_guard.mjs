import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import { relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import { filesUnder, literal, parseFile, walk } from './checks/syntax.mjs';

const root = fileURLToPath(new URL('./src/', import.meta.url));

function countSites(file) {
  const { tree, code } = parseFile(file, true);
  const hits = [];
  const textOf = node => node ? code.slice(node.start, node.end).replace(/\s+/gu, '') : '(文字)';
  walk(tree, (node, parents) => {
    const text = literal(node);
    if (!text || !/(?:^\s*|\d\s*)个点/u.test(text)) return;
    const [parent] = parents;
    let value;
    if (node.type === 'TemplateElement') value = parent.expressions[parent.quasis.indexOf(node) - 1];
    if (parent.type === 'BinaryExpression' && parent.operator === '+' && parent.right === node) {
      value = parent.left;
      // The final dynamic operand immediately before the point-count suffix.
      if (value.type === 'BinaryExpression' && value.operator === '+') value = value.right;
    }
    if (parent.type === 'CallExpression' && parent.callee.name === '__ui') {
      const index = parent.arguments.indexOf(node);
      if (index > 2) value = parent.arguments[index - 1];
    }
    const owner = parents.find(node => node.type === 'FunctionDeclaration' || node.type === 'VariableDeclarator' &&
      ['ArrowFunctionExpression', 'FunctionExpression'].includes(node.init?.type));
    // Keep the site and operand together so reusing an existing expression in a new site still requires review.
    hits.push(`${relative(root, file)} ${owner?.id?.name || '?'} ${textOf(value)} ${text.trim()}`);
  });
  return hits.sort();
}

// Source totals, visible/located card rows, and aggregates with different units of
// observation (pool, daily change, book chapters, and ordinal pin labels).
const knownSites = [
  // P0 receipts: distinct visible source points, run delta, and intersection with the before snapshot.
  'reader-viz.js readingReceiptLine r.new_points 个点、',
  'reader-viz.js readingReceiptLine r.points 个点、',
  'reader-viz.js readingReceiptLine r.reused_points 个点、',
  'book-page.jsx BookOverview pts 个点目前没有连上问题。',
  'book-page.jsx BookOverview pts-total 个点在池里',
  'book-page.jsx BookOverview r.points 个点',
  'book-page.jsx BookOverview r.points 个点：',
  'book-page.jsx BookOverview total 个点挂在',
  'book-page.jsx BookPoints rows.length 个点',
  'book-page.jsx stateText r.points 个点',
  'net-page.jsx NetBody d.pool_unattached 个点没连上',
  'net-position.js netMark e.pool 个点在池里',
  'reader-viz.jsx ArticleWhere pins.length 个点各在哪一段',
  'reader-viz.jsx ArticleWhere r.n 个点，',
  'reader-viz.jsx ArticleWhere rows.length 个点在哪、去了哪',
  'reader-viz.jsx EpTrack r.n 个点，',
  'reader-viz.jsx EpisodeTimeline pins.length 个点',
  'reader-viz.jsx EpisodeWhere pins.length 个点各在哪一段',
  'reader-viz.jsx EpisodeWhere rows.length 个点在整集的哪里 ·',
  'reader-viz.jsx PointsDoc rows.length 个点',
  'today-band.jsx PoolGroup rows.length 个点',
  'today-band.jsx TodayBand s.n 个点',
  'today-band.jsx TodayBand s.n 个点',
  'today-band.jsx TodayBand s.n 个点',
  'today-band.jsx TodayBand s.n 个点',
  'today-band.jsx TodayBand s.n 个点',
  'today-band.jsx TodayBand s.n 个点',
  'viz-data.js listPoints total 个点',
  'workspace-shell.jsx RailNet left 个点',
  'workspace-shell.jsx RailNet p 个点',
  'workspace-shell.jsx RailNet pool??"\\u2014" 个点。',
  'workspace-shell.jsx RailNet pts 个点，池里另有',
  'workspace-shell.jsx RailNet wait 个点等着挂进网',
  'workspace-shell.jsx RailNet wait 个点等着挂进网',
  'workspace-shell.jsx RailNet wait 个点等着挂进网',
];

test('每个「N 个点」显示点使用已审查的口径', () => {
  const actual = filesUnder(root, /\.[cm]?jsx?$/).flatMap(countSites).sort();
  const expected = [...knownSites].sort();
  assert.deepEqual(actual, expected, '新增或修改点数显示处时，确认用的是可见点、定位点子集或服务端汇总。');
});

test('资料库、收藏和 Reader 页头共用 listPoints；分布图与点卡共用 pointRows', () => {
  const source = file => readFileSync(new URL(file, new URL('./src/', import.meta.url)), 'utf8');
  const main = source('main.jsx'), viz = source('reader-viz.jsx'), data = source('viz-data.js');
  assert.match(main, /<FeedListRow\b[^]*?\binfo=\{retractedKeys\.has\(x\._key\)\?null:listPoints\(net2,x\._key\)\}/);
  assert.match(main, /isFavorites\?[^]*?\bfeedRow\(/);
  assert.match(main, /<ReaderDots\s+net2=\{net2\}\s+itemKey=\{[^}]*\bitem\._key\}/);
  assert.match(viz, /function ReaderDots\([^]*?<PointsLine info=\{listPoints\(net2,itemKey\)\}/);
  assert.match(data, /const total\s*=\s*b\?\.points\s*\?\?\s*0/);
  assert.match(viz, /function usePoints\([^]*?\bpointRows\(card,net2,item\?\._key\)/);
  for (const component of ['EpisodeWhere', 'ArticleWhere', 'PointsDoc', 'EpisodeTimeline']) {
    assert.match(viz, new RegExp(`function ${component}\\([^]*?const \\{(?:card,)?rows\\}\\s*=\\s*usePoints\\(item,net2\\)`));
  }
  assert.match(source('book-page.jsx'), /\bpointRows\(card,net2,item\._key\)/);
});
