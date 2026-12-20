import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { buildGraph } from './src/net-model.js';

const web = fileURLToPath(new URL('.', import.meta.url));
const src = file => readFileSync(join(web, 'src', file), 'utf8');
const models = {
  questions: [{ mid: 'fixture-question', name: '谁承担风险', question: '谁承担风险？', status: 'core', total: 2 }],
  articles: [
    { key: 'first', title: '谁承担风险的另一种说法', kind: 'article', mids: ['fixture-question'] },
    { key: 'answer', title: '回答所在的另一篇', kind: 'article', mids: ['fixture-question'] },
  ],
  materials: [
    { uid: 'first-point', mid: 'fixture-question', article: 'first', kind: 'point', text: '第一篇的点' },
    { uid: 'other-answer', mid: 'fixture-question', article: 'answer', kind: 'answer', text: '第二篇的回答' },
  ],
  shared: [], relations: [],
};
const graph = buildGraph(models);
const render = (component, props) => renderToStaticMarkup(React.createElement(component, props));

const components = async () => {
  const bundle = await build({
    stdin: {
      contents: `
        export { ArticleSourceStatus } from './src/main.jsx';
        export { WorkspaceToolbar } from './src/workspace-shell.jsx';
        export { SearchPanel, QuestionPanel } from './src/net-panel.jsx';
        export { default as NetPage } from './src/net-page.jsx';
        export { default as FirstRunWizard } from './src/first-run.jsx';
        export { default as Settings } from './src/settings.jsx';
      `,
      resolveDir: web,
    },
    bundle: true, platform: 'node', format: 'esm', write: false,
    external: ['react', 'react-dom', 'react-dom/client'],
    loader: { '.css': 'empty' },
    plugins: [{
      name: 'ignore-pdf-and-css',
      setup(build) {
        build.onResolve({ filter: /\.css$/ }, () => ({ path: 'styles', namespace: 'stub' }));
        build.onResolve({ filter: /\?url$/ }, () => ({ path: 'stub', namespace: 'stub' }));
        build.onResolve({ filter: /^pdfjs-dist/ }, () => ({ path: 'pdf', namespace: 'stub' }));
        build.onLoad({ filter: /.*/, namespace: 'stub' }, ({ path }) => ({ contents: path === 'pdf'
          ? 'export const GlobalWorkerOptions = {}; export const getDocument = () => ({}); export class TextLayer {}'
          : 'export default "";' }));
      },
    }],
  });
  const dir = mkdtempSync(join(web, '.review-regressions-'));
  const entry = join(dir, 'bundle.mjs');
  try {
    writeFileSync(entry, bundle.outputFiles[0].text);
    return await import(pathToFileURL(entry).href);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
};
let bundled;
const load = () => bundled ??= components();

function elementOfType(tree, type) {
  if (!React.isValidElement(tree)) return null;
  if (tree.type === type) return tree;
  return React.Children.toArray(tree.props.children).map(child => elementOfType(child, type)).find(Boolean);
}

test('顶栏输入接到网和资料库结果，问题排在匹配收藏之前', async () => {
  const { WorkspaceToolbar, SearchPanel } = await load();
  const question = models.questions[0].name;
  let query = '';
  const input = elementOfType(WorkspaceToolbar({ query, onQuery: value => { query = value; } }), 'input');
  assert.equal(input.props.type, 'search');
  input.props.onChange({ target: { value: question } });
  assert.equal(query, question);
  // App owns the query; assert the wiring on both sides of that state.
  const main = src('main.jsx');
  assert.match(main, /<WorkspaceToolbar\s+query=\{query\}\s+onQuery=\{v=>\{\s*setQuery\(v\)/);
  assert.match(main, /<NetPage\b[^]*?\bquery=\{query\}/);
  assert.match(src('net-page.jsx'), /query\.trim\(\)\s*\?\s*<SearchPanel\b[^]*?\bquery=\{query\}/);
  assert.match(main, /const questionHits\s*=\s*query\.trim\(\)[^]*?\.filter\(q=>q\.name\.toLowerCase\(\)\.includes\(query\.trim\(\)\.toLowerCase\(\)\)\)/);
  const list = main.slice(main.indexOf("className={'collection-list'"));
  assert.match(list, /\{questionHits\.map\(q=>[^]*?网 · 问题[^]*?\{q\.name\}[^]*?\{nav==='Daily Brief'\?briefList/);
  assert.ok(list.indexOf('questionHits.map') < list.indexOf('briefList'), '问题须先于普通列表');

  const html = render(SearchPanel, { d: models, g: graph, query, favorites: { first: { id: 'fixture-favorite' } } });
  const rows = [...html.matchAll(/<button[^>]*class="net-topic"[^>]*><b>([^<]+)/g)].map(match => match[1]);
  assert.deepEqual(rows.slice(0, 2), [question, models.articles[0].title]);
});

test('待处理导入记录按速览、点和读透的实际状态独立显示', async t => {
  const { ArticleSourceStatus } = await load();
  const item = {
    title: '合成测试文章', kind: 'article',
    source: { name: '合成来源', kind: 'rss' },
    access: { status: 'ready' },
    processing: { status: 'pending', limitations: ['not analyzed; RSS ingestion only'] },
    recommendation: { reasons: ['QUICK_INSIGHT_PENDING'], method: 'not analyzed; RSS ingestion only' },
  };
  const old = render(ArticleSourceStatus, { item });
  assert.match(old, /处理状态：待处理/);
  assert.match(old, /只完成 RSS 采集/);
  assert.match(src('main.jsx'), /<ArticleSourceStatus\s+item=\{item\}\s+quick=\{[^]*?\}\s+points=\{[^]*?\}\s+deep=\{/);
  for (const [label, props] of [
    ['已有速览', { quick: true }],
    ['已提取点', { points: 2 }],
    ['已读透', { deep: true }],
    ['已有速览 · 已提取点 · 已读透', { quick: true, points: 2, deep: true }],
  ]) {
    await t.test(label, () => {
      const html = render(ArticleSourceStatus, { item, ...props });
      assert.ok(html.includes('处理状态：' + label), html);
      assert.doesNotMatch(html, /待处理|尚未分析|只完成 RSS 采集/);
    });
  }
});

test('问题实例里的单篇回答显示答题文章的出处', async () => {
  const { QuestionPanel } = await load();
  const props = {
    d: models, g: graph, mid: models.questions[0].mid, ui: { tab: 'inst' },
    ctx: { ART: graph.ART, coverOf: () => null, glance: () => ({ noQuick: true }) },
  };
  const html = render(QuestionPanel, props);
  assert.match(html, /第一篇的点/);
  const answer = html.match(/class="net-acard"[^]*?<\/div><\/div><\/div>/)?.[0];
  assert.ok(answer, '未渲染问题中的单篇回答');
  assert.match(answer, /单篇回答[^]*出自《回答所在的另一篇》[^]*第二篇的回答/);
  assert.doesNotMatch(answer, /已读透|还没有速览/);
  assert.doesNotMatch(answer, /出自《谁承担风险的另一种说法》/);
  const expanded = render(QuestionPanel, { ...props, ui: { tab: 'inst', open: 'other-answer' } });
  assert.match(expanded, /net-acard open[^]*net-glance/);
  assert.doesNotMatch(expanded, /已读透|还没有速览/);
});

test('fresh-install walkthrough UI fixes (A1, A2, A5, A7, B1, B2, B3)', async () => {
  globalThis.localStorage ??= { getItem: () => null, setItem: () => {} };
  globalThis.location ??= { href: 'http://127.0.0.1:4470/?pi_settings=sources', search: '?pi_settings=sources' };
  const { NetPage, FirstRunWizard, Settings } = await load();

  // A1: 网 empty page explains 池, 挂接 and 读透 in plain Chinese
  const emptyNet = render(NetPage, { csrf: 't' });
  // Note: useNet2 starts with null without fetch, so verify component source & empty state wording
  const netPageSrc = src('net-page.jsx');
  assert.match(netPageSrc, /网正在建立[^]*留在池里[^]*挂接[^]*读透/);

  // A2: 收藏 empty right pane uses CollectionEmpty (not a blank section)
  const mainSrc = src('main.jsx');
  assert.doesNotMatch(mainSrc, /isFavorites&&data&&!orderedFavorites\.length\?<section[^>]*\/>/);
  assert.match(mainSrc, /CollectionEmpty[^>]*isFavorites&&!orderedFavorites\.length\?'还没有收藏'/);

  // A7, B1, B2, B3: Wizard step 1 renders 示例文章, WeChat RSS line, and single-row OPML control
  const wizardHtml = render(FirstRunWizard, {
    data: { csrf: 'csrf-1' },
    settings: { sources: [] },
    onReload: () => {},
    onDone: () => {},
  });
  assert.match(wizardHtml, /示例文章/);
  assert.match(wizardHtml, /Noahpinion/);
  assert.match(wizardHtml, /Not Boring/);
  assert.match(wizardHtml, /英文 · 经济与科技长文，抓取全文/);
  assert.match(wizardHtml, /公众号没有官方 RSS，可用第三方工具生成 RSS 地址后粘贴进来。/);
  assert.doesNotMatch(wizardHtml, /订阅微信公众号前，请按安装指南/);
  assert.match(wizardHtml, /<div class="source-subscription-input">[^]*导入 OPML · 其他播客 App 导出的订阅清单[^]*<\/div>/);

  // B2 in Settings -> 来源: removed button, quiet note kept, existing wechat sources remain editable
  const settingsSrc = src('settings.jsx');
  assert.doesNotMatch(settingsSrc, /添加已配置的公众号来源/);
  assert.match(settingsSrc, /WECHAT_RSS_NOTE/);

  // A5 in Settings -> 模型 without Codex or Antigravity: guidance shown and API Key card first
  globalThis.location = { href: 'http://127.0.0.1:4470/?pi_settings=models', search: '?pi_settings=models' };
  const modelsHtml = render(Settings, {
    initialPanel: 'models',
    data: { csrf: 'csrf-1', refresh: {} },
    settings: {
      sources: [],
      manual_deep_models: { luna: { status: 'CLI_NOT_INSTALLED', can_invoke: false }, sol61: { status: 'CLI_NOT_INSTALLED', can_invoke: false } },
      gemini_quota: { available: false, message: '未安装 Antigravity。' },
      model_keys: { deepseek: { set: false, last4: '' }, api: { set: false, last4: '' } },
      stage_models: {},
    },
    onReload: () => {},
  });
  assert.match(modelsHtml, /这台电脑尚未检测到 Codex 或 Antigravity/);
  assert.ok(modelsHtml.indexOf('<strong>API Key</strong>') < modelsHtml.indexOf('<strong>Codex（GPT）</strong>'), 'API Key card should appear first when neither CLI is installed');
});
