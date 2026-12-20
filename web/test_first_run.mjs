import assert from 'node:assert/strict';
import test from 'node:test';
import { shouldShowWizard, isFirstRunPreview, EXAMPLE_PODCASTS, EXAMPLE_ARTICLES, WECHAT_RSS_NOTE } from './src/first-run.js';
import { SETTINGS_TABS, settingsTabFromSearch } from './src/model-settings.js';

test('wizard is not shown when library has retained content or books', () => {
  const settings = { onboarded: false };
  const data = { items: [] };
  assert.equal(shouldShowWizard({ settings, data, retainedCount: 1, bookCount: 0 }), false);
  assert.equal(shouldShowWizard({ settings, data, retainedCount: 0, bookCount: 1 }), false);
  assert.equal(shouldShowWizard({ settings, data, retainedCount: 5, bookCount: 0, search: '?pi_first_run=1' }), false);
});

test('wizard is shown on an empty root without onboarded', () => {
  const settings = { onboarded: false };
  const data = { items: [] };
  assert.equal(shouldShowWizard({ settings, data, retainedCount: 0, bookCount: 0 }), true);
  assert.equal(shouldShowWizard({ settings: { onboarded: true }, data, retainedCount: 0, bookCount: 0 }), false);
});

test('wizard respects agent-test mode unless pi_first_run=1 is passed', () => {
  const settings = { onboarded: false };
  const data = { items: [] };
  assert.equal(shouldShowWizard({ settings, data, retainedCount: 0, bookCount: 0, agentTest: true }), false);
  assert.equal(isFirstRunPreview('?pi_first_run=1'), true);
  assert.equal(shouldShowWizard({ settings, data, retainedCount: 0, bookCount: 0, agentTest: true, search: '?pi_first_run=1' }), true);
});

test('example podcasts include the three expected shows', () => {
  assert.deepEqual(EXAMPLE_PODCASTS.map((p) => p.name), ['乱翻书', '知行小酒馆', '面基']);
});

test('example articles include Noahpinion and Not Boring with feed URLs, and WeChat note names no service', () => {
  assert.deepEqual(EXAMPLE_ARTICLES.map((a) => [a.name, a.url]), [
    ['Noahpinion', 'https://www.noahpinion.blog/feed'],
    ['Not Boring', 'https://www.notboring.co/feed'],
  ]);
  assert.equal(WECHAT_RSS_NOTE, '公众号没有官方 RSS，可用第三方工具生成 RSS 地址后粘贴进来。');
});

test('focus settings tabs include questions and profile', () => {
  assert.deepEqual(SETTINGS_TABS.focus.map(([id]) => id), ['questions', 'profile']);
  assert.equal(settingsTabFromSearch('focus', ''), 'questions');
  assert.equal(settingsTabFromSearch('focus', '?pi_tab=profile'), 'profile');
});
