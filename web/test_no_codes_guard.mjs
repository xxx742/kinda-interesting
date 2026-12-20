import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import * as esbuild from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const FORBIDDEN_PATTERNS = [
  ['uppercase code [A-Z_]{6,}', /[A-Z_]{6,}/g],
  ['hex hash >=16 chars', /[0-9a-f]{16,}/gi],
  ['local macOS user path', /\/Users\//g],
  ['version suffix -v[0-9]', /-v[0-9]/g],
];

function visibleText(html) {
  return html
    .replace(/<style[\s\S]*?<\/style>/gi, ' ')
    .replace(/<script[\s\S]*?<\/script>/gi, ' ')
    .replace(/<[^>]+>/g, ' ')
    .replace(/&amp;/g, '&')
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/&nbsp;/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function assertCleanText(label, text) {
  for (const [name, re] of FORBIDDEN_PATTERNS) {
    const matches = text.match(re);
    assert.equal(
      matches,
      null,
      `${label} leaked ${name}: ${JSON.stringify(matches)} in "${text}"`,
    );
  }
}

async function loadFoldComponents() {
  const cwd = path.resolve(path.dirname(new URL(import.meta.url).pathname));
  const entrySource = `
    export { default as BriefProgress } from './src/refresh-status.jsx';
    export { ReaderOverviewStatus } from './src/reading-overview.jsx';
    export { PodcastProcessing, PodcastReaderStatus, PodcastTranscript, SpeakerLegend } from './src/podcast.jsx';
    export { DutouView } from './src/reader-viz.jsx';
    export { FocusFacts, default as FocusDiagnostics } from './src/focus-brief.jsx';
    export { DeepDiveBar, DeepRunForm } from './src/deep-dive-bar.jsx';
    export { default as EditorialDeep } from './src/editorial-deep.jsx';
    export { default as MethodCard } from './src/method-card.jsx';
    export { default as FrameworkLinks } from './src/framework-links.jsx';
    export { default as Settings } from './src/settings.jsx';
    export { ArticleSourceStatus, ReadingStatus, DeepProgress, ArgumentV2, ReaderLimit } from './src/main.jsx';
    export { BookMap } from './src/book.jsx';
    export { StandingList, Panorama } from './src/question-panorama.jsx';
  `;
  const ignoreCssAndPdf = {
    name: 'ignore-assets',
    setup(build) {
      build.onResolve({ filter: /\.css(\?.*)?$/ }, args => ({ path: args.path, namespace: 'ignore-css' }));
      build.onLoad({ filter: /.*/, namespace: 'ignore-css' }, () => ({ contents: '', loader: 'js' }));
      build.onResolve({ filter: /\?url$/ }, args => ({ path: args.path, namespace: 'ignore-url' }));
      build.onLoad({ filter: /.*/, namespace: 'ignore-url' }, () => ({ contents: 'export default "";', loader: 'js' }));
      build.onResolve({ filter: /^pdfjs-dist/ }, args => ({ path: args.path, namespace: 'stub-pdfjs' }));
      build.onLoad({ filter: /.*/, namespace: 'stub-pdfjs' }, () => ({ contents: 'export const GlobalWorkerOptions = {}; export const getDocument = () => ({}); export class TextLayer {}', loader: 'js' }));
    },
  };
  const result = await esbuild.build({
    stdin: { contents: entrySource, resolveDir: cwd, loader: 'js' },
    bundle: true,
    platform: 'node',
    format: 'esm',
    write: false,
    external: ['react', 'react-dom', 'react-dom/server', 'pdfjs-dist'],
    plugins: [ignoreCssAndPdf],
  });
  const tmpFile = path.join(cwd, `.tmp-no-codes-guard-${process.pid}-${Date.now()}.mjs`);
  fs.writeFileSync(tmpFile, result.outputFiles[0].text, 'utf8');
  try {
    return { mod: await import(pathToFileURL(tmpFile).href), tmpFile };
  } catch (err) {
    fs.rmSync(tmpFile, { force: true });
    throw err;
  }
}

test('fold components render dirty engineering fixtures without leaking codes', async () => {
  globalThis.localStorage ??= { getItem: () => null, setItem: () => {} };
  globalThis.location = { search: '?pi_settings=data', href: 'http://127.0.0.1:4436/?pi_settings=data' };
  const { mod, tmpFile } = await loadFoldComponents();
  try {
    const dirtyItem = {
      _key: 'item-dirty-1',
      _revision: '66fd3ea2bc8190aa1122334455667788',
      kind: 'episode',
      title: '测试播客单集',
      source: {
        name: '测试播客',
        kind: 'podcast',
        published_at: '2026-12-10T10:00:00Z',
        captured_at: '2026-12-10T22:56:12Z',
        url: 'https://example.com/ep1',
      },
      access: {
        status: 'ready',
        reason: 'Publisher notes via Apple Podcasts directory, not analyzed',
      },
      processing: {
        status: 'partial',
        is_fixture: false,
        limitations: [
          'DESCRIPTION_ONLY_NOT_TRANSCRIBED',
          'ASR_UNREVIEWED_NOT_VERIFIED_SPEECH',
        ],
      },
      recommendation: {
        reasons: ['D1 方向高度相关'],
        method: 'quick-v0.1-2026-10-22',
      },
      _article_reading: {
        title_kind: 'SOURCE_EXCERPT',
        display_title: '测试播客单集',
      },
      _legacy_asr_warning: '来源版本 66fd3ea2bc8190aa1122334455667788 来自 /Users/example/audio/ep1.mp3',
      _transcript_status: {
        state: 'description_only',
        label: '仅简介',
        reason: 'Audio has not been downloaded.',
      },
      _overview: {
        screen: { decision: 'READ_MORE', reason: 'AI_DRAFT_NOT_FACT_CHECKED' },
        attention_value: '值得精读 · quick-v0.1-2026-10-22',
        status_note: 'DESCRIPTION_ONLY_NOT_TRANSCRIBED',
      },
      evidence: [
        { id: 'E1', kind: 'text', quote: '原文引用片段', locator: { start: 0, end: 12 } },
      ],
      podcast: {
        duration: '45:10',
        audio_url: 'https://example.com/ep1.mp3',
        asr: {
          status: 'PARTIAL',
          model_name: 'large-v3-turbo-q5_0',
          coverage: 'ASR_UNREVIEWED_NOT_VERIFIED_SPEECH',
          provenance: { transcribed_at: '2026-12-10T22:56:12Z', tool: 'whisper.cpp' },
          quality_report: { status: 'PASS' },
          audio_sha256: 'deadbeef0123456789abcdef01234567',
        },
        processing: {
          tool: 'whisper.cpp',
          model_name: 'large-v3-turbo-q5_0',
          processing_seconds: 83,
          message: '已批准的模型不可用或 SHA 不符：/Users/example/.cache/ggml.bin',
        },
      },
      transcript: {
        coverage: 'ASR_UNREVIEWED_NOT_VERIFIED_SPEECH',
        version: 'asr-v2',
        audio_sha256: 'deadbeef0123456789abcdef01234567',
        provenance: { transcribed_at: '2026-12-10T22:56:12Z' },
        quality_report: { status: 'PASS' },
        segments: [{ id: 'seg_0001', start_ms: 0, end_ms: 5000, text: '第一段转录文字' }],
      },
    };

    const dirtyAnalysis = {
      analysis_id: 'run_66fd3ea2bc8190aa11223344',
      model: 'gpt-6-luna',
      returned_model: 'gpt-6-luna',
      provider: 'codex-cli',
      method_version: 'daily-brief-reader-v4',
      prompt_version: 'reading-record-v3.4',
      schema_version: 'reading-record-v3.4',
      skill_version: 'skill-v2',
      status: 'SUCCESS',
      source_revision: '66fd3ea2bc8190aa1122334455667788',
      generated_at: '2026-12-10T22:56:12Z',
      boundary: 'AI_DRAFT_NOT_FACT_CHECKED · 位于 /Users/example/tmp/out.json',
      reading_acceptance: {
        status: 'DRAFT_READY',
        structure: 'PASS',
        limitations: ['DESCRIPTION_ONLY_NOT_TRANSCRIBED'],
      },
      evidence_repairs: [{ original_id: 'E99', resolved_id: 'E1' }],
      text: '总结句',
      core_question: '核心研究问题',
      source_thesis_parts: [{ text: '核心主张内容', support_status: 'SOURCE-SUPPORTED', evidence: [{ id: 'E1', quote: '原文引用片段' }] }],
      steps: [{ id: 'step1', parts: [{ text: '推导一步', support_status: 'AI-INFERRED', evidence: [{ id: 'E1', quote: '原文引用片段' }] }], depends_on: [], assumptions: [] }],
      competing_explanations: [],
      reversal_conditions: [],
      observations: [],
      key_assumptions: [],
    };

    const dirtyRefresh = {
      brief: {
        id: '20261212-235600',
        status: 'PARTIAL',
        stage: 'SCREEN',
        updated_at: '2026-12-10T22:56:12Z',
        recommendation_updated_at: '2026-12-10T22:56:12Z',
        counts: { pending: 1, running: 0, done: 3, reused: 1, skipped: 0, failed: 1 },
        sources: [
          { name: '测试公众号', status: 'INCOMPLETE_CONTENT', http_status: 403, message: 'Feed returned no articles after 2026-12-01' },
          { name: '正常播客', status: 'SUCCESS_WITH_NEW_ITEMS', message: 'SUCCESS_WITH_NEW_ITEMS' },
        ],
        failures: [
          { stage: 'ATTACH', message: 'RSS fetch/parse failed: ValueError at /Users/example/cache/feed.xml' },
        ],
        tasks: [
          {
            id: 'task_1',
            title: '测试文章',
            source: '测试公众号',
            stage: 'QUICK',
            status: 'FAILED',
            reason: 'INCOMPLETE_CONTENT',
            failed_config: { model: 'gemini-4-hydrogen-low' },
          },
        ],
        excluded: { ARCHIVE: 4, ARTICLE_OUTSIDE_48H: 2 },
      },
      last_rss: {
        status: 'PARTIAL',
        finished_at: '2026-12-10T22:56:12Z',
        sources: [{ name: '测试公众号', status: 'INCOMPLETE_CONTENT', received: 0, unchanged: 0, excluded: { ARCHIVE: 3 }, message: 'Feed returned no articles' }],
      },
      latest: {
        id: 'job_20261212_66fd3ea2bc8190aa11223344',
        status: 'PARTIAL',
        model_calls: [{ type: 'QUICK', config: { model: 'gemini-4-hydrogen-low' }, execution: { usage: { input_tokens: 1200, output_tokens: 340 } } }],
        failures: [{ message: 'urlopen error at /Users/example/data/run.log' }],
      },
    };

    const cases = [
      ['BriefProgress', React.createElement(mod.BriefProgress, { refresh: dirtyRefresh })],
      ['ReaderOverviewStatus', React.createElement(mod.ReaderOverviewStatus, { item: dirtyItem, pick: true, recommendation: 'D1 方向 · AI_DRAFT_NOT_FACT_CHECKED' })],
      ['PodcastProcessing', React.createElement(mod.PodcastProcessing, { item: dirtyItem, job: { id: 'pj1', status: 'PARTIAL', quality: { status: 'PASS' } }, jobs: [{ id: 'pj1', status: 'PARTIAL', phase: 'ATTACH' }] })],
      ['PodcastReaderStatus', React.createElement(mod.PodcastReaderStatus, { item: dirtyItem, jobs: [{ id: 'pj1', status: 'PARTIAL', phase: 'SCREEN' }] })],
      ['FocusFacts', React.createElement(mod.FocusFacts, { entry: { facts: { source_name: '测试来源', published_at: '2026-12-10T10:00:00Z', window: 'PODCAST_21_DAYS', coverage: 'DESCRIPTION_ONLY', limitations: ['DESCRIPTION_ONLY_NOT_TRANSCRIBED', '/Users/example/test'] }, limitation_note: 'quick-v0.1-2026-10-22' } })],
      ['FocusDiagnostics', React.createElement(mod.FocusDiagnostics, {
        all: [],
        livePicks: [],
        fb: {
          record: {
            selection_id: 'sel-1',
            as_of: '2026-12-10T22:56:12Z',
            origin: { prospective: true, kind: 'MODEL_RUN', note: 'No automated recommendation; workspace review owns this judgment.' },
            pool: { count: 10 },
            selection: {
              rescues: 1,
              count: 1,
              top: [{ item_key: 'item-dirty-1', facts: { title: '文章甲' }, role: 'PRIORITY', basis: 'GENERIC', focus_links: [{ relation: 'ADVANCES', target: 'Q2', text: '组织边界问题' }] }],
              additional: [],
              log: [{ action: 'ADD_RESCUE', title: '文章甲', reason: 'D1 方向相关', target: 'Q2' }],
            },
            baseline_as_of: ['item-dirty-1'],
          },
          records: [],
          research_focus: {
            version_status: 'PILOT_BASELINE',
            provenance: { user_decision: 'No automated recommendation; workspace review owns this judgment.' },
            questions: [{ id: 'Q2', text: '组织边界问题', status: 'ACTIVE' }],
            leads: [{ id: 'QT1', text: '长期线索', status: 'ACTIVE' }],
            proposals: [],
          },
        },
      })],
      ['DeepDiveBar', React.createElement(mod.DeepDiveBar, { deep: dirtyAnalysis, versions: [dirtyAnalysis], onSave: () => {}, onRestore: () => {}, onSelect: () => {} })],
      ['DeepRunForm', React.createElement(mod.DeepRunForm, { question: '', onQuestion: () => {}, background: '', onBackground: () => {}, suggestions: [{ id: 'Q2', text: '组织边界问题' }], rfQuestionId: '', onSuggestion: () => {}, model: 'gpt-6-luna', contract: 'deep', onContract: () => {}, onSettings: () => {}, onStart: () => {} })],
      ['FrameworkLinks', React.createElement(mod.FrameworkLinks, {
        id: 'method:a1:m1',
        data: {
          nodes: [
            { id: 'method:a1:m1', name: '方法甲', item: 'item-1', method_id: 'M04', state: 'SAVED' },
            { id: 'method:a2:m2', name: '方法乙', item: 'item-2', method_id: 'M05', state: 'CANDIDATE' },
          ],
          assessments: [{ framework: { id: 'method:a1:m1' }, role: 'CENTRAL', binding_valid: true, value: '核心价值', overlap: '无重叠', limits: '仅限参考', transfer: '可迁移' }],
          relationships: [{
            id: 'rel_1',
            type: 'DEEPENS',
            a: { id: 'method:a1:m1' },
            b: { id: 'method:a2:m2' },
            binding_valid: true,
            demonstration: true,
            semantic_status: 'AI_DRAFT_NOT_FACT_CHECKED',
            reason: '机制互补',
            limits: '边界不同',
            direction_rationale: '由甲推及乙',
            conditions: '同类情境',
            provenance: 'e227-editorial-transfer-v1 · /Users/example/run.json',
            epistemic_status: 'AI_INFERRED',
            relation_version: 'connection-semantic-v1',
            quality: { binding_valid: true, disposition: 'RECOMMENDED', summary: '互补', relation_version: 'connection-semantic-v1' },
            evidence: [{ node_id: 'method:a2:m2', paragraph_id: 'p0012', quote: '原文引用内容' }],
            issues: [],
          }],
        },
      })],
      ['EditorialDeep', React.createElement(mod.EditorialDeep, { analysis: { ...dirtyAnalysis, status: 'READ_ONLY_NOT_ADOPTED', private_disposition: 'READ_ONLY_NOT_ADOPTED', execution: { usage: { input_tokens: 100, output_tokens: 50 } }, diagnostic: { message: 'FAILED at /Users/example/eval.json' }, methods: [], sections: [] }, item: dirtyItem })],
      ['MethodCard', React.createElement(mod.MethodCard, { m: { id: 'M04', name: '双轨控制方法', framework_type: 'OPERATIONAL', origin_type: 'SOURCE_DERIVED', inputs: ['团队授权边界'], steps: [{ action: '步骤一', choice: '先校验', evidence: [{ id: 'p0012', quote: '原文段落内容' }] }], boundaries: ['仅适合内部试验'], evidence: [{ paragraph_id: 'p0012', quote: '原文段落内容' }] }, index: 0 })],
      ['ArticleSourceStatus', React.createElement(mod.ArticleSourceStatus, { item: dirtyItem })],
      ['ReadingStatus', React.createElement(mod.ReadingStatus, { analysis: dirtyAnalysis })],
      ['DeepProgress', React.createElement(mod.DeepProgress, { job: { id: 'dj1', status: 'ERROR', phase: 'DEEP', message: 'FAILED · /Users/example/run.log', usage: { prompt_tokens: 500, completion_tokens: 120 }, result: { diagnostic: { message: 'INCOMPLETE_CONTENT at daily-brief-reader-v4' } } } })],
      ['ArgumentV2', React.createElement(mod.ArgumentV2, { analysis: dirtyAnalysis, item: dirtyItem })],
      ['BookMap', React.createElement(mod.BookMap, { csrf: 'csrf', activeEdition: 'deadbeef0123456789abcdef01234567' })],
      ['StandingList', React.createElement(mod.StandingList, { atlas: { anchors: [{ id: 'A1', text: '上位问题' }], questions: [{ id: 'Q2', anchor: 'A1', text: '为什么团队会失控？', origin: 'RF_SUGGESTED', sources: [] }] } })],
      ['Settings', React.createElement(mod.Settings, {
        data: { refresh: dirtyRefresh, csrf: 'token', podcast_jobs: [{ id: 'pj_66fd3ea2bc8190aa', title: '测试节目', status: 'PARTIAL', phase: 'ATTACH' }] },
        settings: {
          sources: [],
          window: { from: '2026-11-21', to: '2026-12-12' },
          asr: { engine: 'whisper.cpp', model: 'large-v3-turbo-q5_0', model_present: true },
          models: [{ id: 'deepseek', label: 'DeepSeek', availability: 'configured', generation: true, cached: false, authorization_check: { status: 'CONFIGURED_NOT_INFERENCE_VERIFIED', checked_at: '2026-12-10T22:56:12Z' } }],
          stage_models: { screening: 'luna', quick: 'luna', focus: 'luna', cards: 'luna', attach: 'luna', deep: 'luna' },
          skeleton_model: 'luna',
          model_matrix: { models: [{ id: 'deepseek' }], cells: [{ model: 'deepseek', stage: 'deep', status: 'CONFIGURED_NOT_INFERENCE_VERIFIED', reason: 'CONFIGURED_NOT_INFERENCE_VERIFIED at /Users/example/key' }], authorization: {} },
        },
        focus: null,
      })],
    ];

    const outputs = [];
    for (const [name, element] of cases) {
      let html;
      try {
        html = renderToStaticMarkup(element);
      } catch (err) {
        err.message = `[${name}] ${err.message}`;
        throw err;
      }
      const text = visibleText(html);
      assertCleanText(name, text);
      outputs.push([name, text]);
    }

    const joined = outputs.map(([, t]) => t).join('\n');
    assert.match(joined, /依据节目简介/);
    assert.match(joined, /AI 解读，未核实/);
    assert.match(joined, /模型：Luna 6/);
    assert.match(joined, /源站未返回内容/);
    assert.match(joined, /本机语音转文字/);
  } finally {
    fs.rmSync(tmpFile, { force: true });
  }
});

test('podcast transcript and 读透 each render one short provenance marker', async () => {
  const { mod, tmpFile } = await loadFoldComponents();
  try {
    const item = {
      kind: 'episode',
      title: '示例节目',
      _transcript_status: { valid: true },
      _speakers: { codes: ['a'], speakers: [{ key: 'a', name: '主持人', share: 1 }] },
      transcript: { segments: [{ id: 's1', text: '一段转录', start_ms: 0, end_ms: 1000 }], tail_exclusion: {} },
    };
    const record = {
      production: true,
      contract: 'podcast-v5',
      sections: [{ id: 'S1', heading: '主线', paragraphs: [{ text: '一段解读', source_paragraphs: ['P001'] }] }],
      solutions: [{ solution: '一个解法', sections: ['S1'] }],
    };
    const renderTab = (tab, ...children) => visibleText(renderToStaticMarkup(
      React.createElement(React.Fragment, null, React.createElement(mod.ReaderLimit, { item, tab }), ...children),
    ));
    const transcript = renderTab('transcript',
      React.createElement(mod.SpeakerLegend, { item }),
      React.createElement(mod.PodcastTranscript, { item }),
    );
    const deep = renderTab('deep', React.createElement(mod.DutouView, { item, record }));
    assert.equal(transcript.match(/机器转录/g)?.length, 1);
    assert.match(transcript, /机器转录 · 主持人 100%/);
    const noSpeakers = { ...item, _speakers: undefined };
    assert.equal(visibleText(renderToStaticMarkup(React.createElement(mod.SpeakerLegend, { item: noSpeakers }))), '机器转录');
    assert.equal(deep.match(/AI 解读/g)?.length, 1);
    assert.doesNotMatch(deep, /机器转录|引用原文|全文 \d+ 段/);
    assert.doesNotMatch(transcript + deep, /未经|末尾隔离片段/);
  } finally {
    fs.rmSync(tmpFile, { force: true });
  }
});
