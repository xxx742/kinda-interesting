import assert from 'node:assert/strict';
import test from 'node:test';
import { existsSync, readFileSync } from 'node:fs';
import { basename, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import { bannedWords } from './checks/banned-words.mjs';
import { filesUnder, literal, parseFile, parseSource, walk } from './checks/syntax.mjs';

const web = fileURLToPath(new URL('.', import.meta.url));
const invisibleProps = /^(?:className|class|id|key|ref|role|style|type|href|src|htmlFor|autoComplete|aria-(?:controls|labelledby|describedby|current|live|hidden)|on[A-Z].*|data-(?!(?:reading-section|toc-label)$).*)$/;
const comparisons = ['===', '!==', '==', '!='];
function nonUi(node, [parent, ...ancestors]) {
  if (parent?.type === 'Property' && parent.key === node && !parent.computed) return true;
  if (parent?.type === 'BinaryExpression' && comparisons.includes(parent.operator)) return true;
  return [parent, ...ancestors].some((ancestor, index, path) => {
    const child = index === 0 ? node : path[index - 1];
    if (['ImportDeclaration', 'ExportAllDeclaration', 'ImportExpression', 'ThrowStatement'].includes(ancestor.type)) return true;
    if (ancestor.type === 'SwitchCase' && ancestor.test === child) return true;
    if (ancestor.type === 'Property' && path[index + 2]?.type === 'CallExpression' &&
        (['__ui', 'jsx', 'jsxs'].includes(path[index + 2].callee.name) ||
         path[index + 2].callee.type === 'MemberExpression' && /^jsx[s]?$/.test(path[index + 2].callee.property.name))) {
      const prop = ancestor.key.name ?? ancestor.key.value;
      return invisibleProps.test(prop);
    }
    if (ancestor.type === 'CallExpression' && ancestor.arguments.includes(child)) {
      const callee = ancestor.callee;
      return ['console', 'logger'].includes(callee.object?.name) ||
        callee.object?.property?.name === 'classList' ||
        ['querySelector', 'querySelectorAll', 'matches', 'closest'].includes(callee.property?.name) ||
        ['fetch', 'useJSON', 'getJSON', 'Error'].includes(callee.name);
    }
    return false;
  });
}

function scanSyntax({ tree, line }, file, context) {
  const hits = [];
  walk(tree, (node, parents) => {
    const text = literal(node);
    if (!text || nonUi(node, parents)) return;
    for (const rule of bannedWords(text, context)) {
      hits.push(`${file}:${line(node.start)} [${rule.word}] ${JSON.stringify(text.trim())}`);
    }
  });
  return hits;
}

function scan(file, source) {
  const path = relative(web, file);
  const context = { surface: source ? 'source' : 'dist', file: source ? path : basename(file) };
  return scanSyntax(parseFile(file, source), path, context);
}

test('扫描 JSX 文案、辅助标签和常量，跳过注释、类名、日志及请求内容', () => {
  const syntax = parseSource(`
    // M04
    const caption = '不表示事实验证';
    const Q5 = / C2 实验 /;
    console.log('Saved');
    fetch('/model', { body: JSON.stringify({ prompt: 'Research Focus' }) });
    document.querySelector('.Connections');
    export const view = <section className="M04" title="Deep Dive">
      <h2>C2 实验</h2>
      <button aria-label="Update settings">{caption}</button>
      <input placeholder="想深" />
    </section>;
  `);
  const hits = scanSyntax(syntax, 'fixture.jsx', { surface: 'source' });
  assert.deepEqual(hits.map(hit => hit.match(/\[(.*?)\]/)[1]),
    ['不表示事实验证', 'Deep Dive', 'C2', '实验', 'Update', '想深']);
});

test('禁用词区分短标签、工程编号和普通用语', () => {
  for (const text of ['Update', 'Update my brief', '进入 C2 实验', '资料：Deep Dive', 'Q5：问题', '证据已核验']) {
    assert.ok(bannedWords(text).length, text);
  }
  for (const text of ['The Update on AI', 'C200', '常规实验', '更新今日', 'C3PO']) {
    assert.equal(bannedWords(text).length, 0, text);
  }
});

test('界面源码禁用词（JSX、可见属性与字符串常量）', () => {
  const hits = filesUnder(joinWeb('src'), /\.[cm]?jsx?$/).flatMap(file => scan(file, true));
  assert.ok(hits.length === 0, hits.join('\n'));
});

function joinWeb(path) {
  return fileURLToPath(new URL(path, import.meta.url));
}

test('构建产物交叉扫描', () => {
  const dist = joinWeb('dist/');
  assert.ok(existsSync(dist), '先运行 npm run build --prefix web');
  const html = readFileSync(joinWeb('dist/index.html'), 'utf8');
  // Scan app bundles, including lazy chunks. PDF.js has a separate vendor worker with no app UI.
  const chunks = filesUnder(dist, /\.[cm]?js$/).filter(file => !/^pdf\.worker[.-]/.test(basename(file)));
  assert.ok(chunks.length > 0, 'dist 缺少应用脚本');
  const htmlText = html.replace(/<!--[\s\S]*?-->|<(?:script|style)\b[\s\S]*?<\/(?:script|style)>/gi, '');
  const labels = [...htmlText.matchAll(/\b(?:aria-label|title|placeholder|alt)="([^"]*)"|>([^<>]+)</g)];
  const hits = [
    ...labels.flatMap(match => bannedWords(match[1] ?? match[2]).map(rule => `dist/index.html [${rule.word}] ${match[0]}`)),
    ...chunks.flatMap(file => scan(file, false)),
  ];
  assert.ok(hits.length === 0, hits.join('\n'));
});
