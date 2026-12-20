import test from 'node:test';
import assert from 'node:assert/strict';
import {
  humanModelName,
  humanProvider,
  humanStatus,
  humanCoverage,
  humanSupportStatus,
  humanContract,
  humanStage,
  humanExclusion,
  humanTimestamp,
  humanUsage,
  humanMessage,
} from './src/plain-codes.js';

test('humanModelName maps internal ids, whisper models and unknown codes cleanly', () => {
  assert.equal(humanModelName('gpt-6-luna'), 'Luna 6');
  assert.equal(humanModelName('luna'), 'Luna 6');
  assert.equal(humanModelName('gpt-6.2-sol'), 'Sol 6.2');
  assert.equal(humanModelName('gpt-5.6-luna'), 'Luna 6');
  assert.equal(humanModelName('gemini-4-hydrogen-medium'), 'Gemini 4');
  assert.equal(humanModelName('gemini-4-hydrogen-low'), 'Gemini 4 · 快');
  assert.equal(humanModelName('deepseek-reasoner'), 'DeepSeek');
  assert.equal(humanModelName('large-v3-turbo-q5_0'), '本机语音转文字');
  assert.equal(humanModelName('whisper-large-v3'), '本机语音转文字');
  assert.equal(humanModelName('test-fixture'), '测试夹具（非模型）');
  assert.equal(humanModelName('unknown-model-v9'), '未记录');
  assert.equal(humanModelName(''), '');
});

test('humanProvider translates runtime providers to plain Chinese', () => {
  assert.equal(humanProvider('codex-cli'), '本机 Codex');
  assert.equal(humanProvider('agy-cli'), '本机 Antigravity');
  assert.equal(humanProvider('deepseek'), 'DeepSeek API');
  assert.equal(humanProvider('fixture'), '测试夹具');
});

test('humanStatus, humanCoverage and humanSupportStatus preserve meaning and knowledge states', () => {
  assert.equal(humanStatus('SUCCESS'), '已完成');
  assert.equal(humanStatus('PARTIAL'), '部分完成');
  assert.equal(humanStatus('SUCCESS_WITH_NEW_ITEMS'), '已同步 · 有新内容');
  assert.equal(humanStatus('INCOMPLETE_CONTENT'), '源站未返回内容');
  assert.equal(humanStatus('READ_ONLY_NOT_ADOPTED'), '只读 · 未采用');

  assert.equal(humanCoverage('DESCRIPTION_ONLY_NOT_TRANSCRIBED'), '依据节目简介');
  assert.equal(humanCoverage('DESCRIPTION_ONLY', {hasTranscript:true}), '依据节目简介');
  assert.equal(humanCoverage('DESCRIPTION_ONLY', {hasTranscript:false}), '只有节目简介，未转录');
  assert.equal(humanCoverage('ASR_UNREVIEWED_NOT_VERIFIED_SPEECH'), '机器转录，未逐字听校');
  assert.equal(humanCoverage('FULL_TEXT'), '全文');

  // Knowledge-state distinctions must remain distinct and unambiguous.
  assert.equal(humanSupportStatus('SOURCE-SUPPORTED'), '来源陈述 · 未独立核实');
  assert.equal(humanSupportStatus('AI-INFERRED'), 'AI 推断');
  assert.equal(humanSupportStatus('AI-CALCULATED'), 'AI 计算 · 基于来源数字');
  assert.equal(humanSupportStatus('AI_DRAFT_NOT_FACT_CHECKED'), 'AI 解读，未核实');
  assert.equal(humanSupportStatus('SAVED'), '已保存');
  assert.equal(humanSupportStatus('USER_CONFIRMED'), '你已确认');
});

test('humanContract, humanStage and humanExclusion strip internal version slugs and codes', () => {
  assert.equal(humanContract('daily-brief-reader-v4'), '速览');
  assert.equal(humanContract('quick-v0.1-2026-10-22'), '速览');
  assert.equal(humanContract('reading-record-v3.4'), '阅读记录');
  assert.equal(humanContract('shared-intelligence-v2'), '共享研究结构');
  assert.equal(humanContract('custom-probe-v2'), '既有分析格式');

  assert.equal(humanStage('SCREEN'), '初筛');
  assert.equal(humanStage('ATTACH'), '挂接');
  assert.equal(humanExclusion('ARCHIVE'), '超过归档窗口');
  assert.equal(humanExclusion('ARTICLE_OUTSIDE_48H'), '文章超过 48 小时窗口');
});

test('humanTimestamp and humanUsage format dates in Europe/Paris and token counts cleanly', () => {
  assert.equal(humanTimestamp('2026-12-10T22:56:12Z'), '12-10 23:56');
  assert.equal(humanTimestamp('2026-12-10T22:56:12Z', { withYear: true }), '2026-12-10 23:56');
  assert.equal(humanTimestamp('invalid'), '');

  assert.equal(humanUsage({ input_tokens: 1200, output_tokens: 340 }), '输入 1,200 / 输出 340 Token');
  assert.equal(humanUsage({ prompt_tokens: 500, completion_tokens: 120 }), '输入 500 / 输出 120 Token');
  assert.equal(humanUsage({}), '');
});

test('humanMessage rewrites known engineering messages and strips residual codes/paths/hashes', () => {
  assert.equal(humanMessage('Feed returned no articles after 2026-12-01'), '源站未返回文章');
  assert.equal(
    humanMessage('Publisher notes via Apple Podcasts directory, not analyzed.'),
    '仅通过 Apple 播客目录获取节目简介，尚未分析',
  );
  assert.equal(
    humanMessage('已批准的模型不可用或 SHA 不符：/Users/example/.cache/ggml-large-v3.bin'),
    '本机语音模型未就绪',
  );
  const mixed = humanMessage('D1 方向一致 · /Users/example/data/66fd3ea2bc8190aa11223344 · daily-brief-reader-v4 · AI_DRAFT_NOT_FACT_CHECKED');
  assert.doesNotMatch(mixed, /\/Users\//);
  assert.doesNotMatch(mixed, /[0-9a-f]{16,}/i);
  assert.doesNotMatch(mixed, /[A-Z_]{6,}/);
  assert.doesNotMatch(mixed, /-v[0-9]/);
  assert.match(mixed, /同方向一致/);
  assert.match(mixed, /AI 解读，未核实/);
});
