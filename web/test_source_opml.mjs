import assert from 'node:assert/strict';
import test from 'node:test';
import { parseOpml } from './src/source-opml.js';

const text = '<opml><body><outline text="folder"><outline xmlUrl="https://example.org/a"/></outline></body></opml>';
const outline = attributes => ({
  hasAttribute: key => Object.hasOwn(attributes, key),
  getAttribute: key => attributes[key] ?? null,
});
function parsed(outlines) {
  return {
    parseFromString(input, mime) {
      assert.equal(input, text);
      assert.equal(mime, 'application/xml');
      return {
        documentElement: { localName: 'opml' },
        querySelector: () => null,
        querySelectorAll(selector) {
          assert.equal(selector, 'body outline');
          return outlines.map(outline);
        },
      };
    },
  };
}

test('OPML plans nested feeds, excludes duplicate and subscribed rows, and flags invalid entries', () => {
  const rows = parseOpml(text, new Set(['https://example.org/already']), parsed([
    { text: '新闻分类' },
    { text: '嵌套订阅', xmlUrl: 'https://example.org/a' },
    { title: '重复订阅', xmlUrl: 'https://example.org/a/' },
    { title: '旧订阅', xmlUrl: 'https://example.org/already/' },
    { type: 'rss', text: '坏地址', xmlUrl: 'http://example.org/b' },
    { type: 'atom', text: '缺地址' },
  ]));
  assert.deepEqual(rows.map(row => [row.name, row.selected, row.duplicate, row.existing, Boolean(row.issue)]), [
    ['嵌套订阅', true, false, false, false],
    ['重复订阅', false, true, false, false],
    ['旧订阅', false, false, true, false],
    ['坏地址', true, false, false, true],
    ['缺地址', true, false, false, true],
  ]);
});

test('OPML rejects declarations and missing subscriptions', () => {
  assert.throws(() => parseOpml('<!DOCTYPE opml><opml/>', new Set(), parsed([])), /不支持/);
  assert.throws(() => parseOpml(text, new Set(), parsed([{ text: '只有文件夹' }])), /没有订阅/);
});
