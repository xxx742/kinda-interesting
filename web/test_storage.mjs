import test from 'node:test';
import assert from 'node:assert/strict';
import {listExcerpt, prunedReader} from './src/library.js';
import {STORAGE_RULES, formatBytes, buildStorageRows, previewSummary, obsidianPreviewSummary, obsidianExportResult} from './src/storage.js';

test('formatBytes formats zero, KB, MB, and GB cleanly', () => {
  assert.equal(formatBytes(0), '0 B');
  assert.equal(formatBytes(-5), '0 B');
  assert.equal(formatBytes(512), '1 KB');
  assert.equal(formatBytes(1024 * 50), '50 KB');
  assert.equal(formatBytes(1024 * 1024 * 2.5), '2.5 MB');
  assert.equal(formatBytes(1024 * 1024 * 150), '150 MB');
  assert.equal(formatBytes(1024 * 1024 * 1024 * 1.72), '1.72 GB');
});

test('buildStorageRows preserves cleanable flags and formats labels', () => {
  const rows = buildStorageRows([
    {id: 'content', name: '原文与读透', description: '正文与记录', bytes: 10485760, files: 1200, cleanable: false},
    {id: 'image_cache', name: '图片缓存', description: '缓存图片', bytes: 5242880, files: 42, cleanable: true},
  ]);
  assert.equal(rows.length, 2);
  assert.equal(rows[0].sizeLabel, '10 MB');
  assert.equal(rows[0].countLabel, '1,200 个文件');
  assert.equal(rows[0].cleanable, false);
  assert.equal(rows[1].sizeLabel, '5.0 MB');
  assert.equal(rows[1].cleanable, true);
});

test('previewSummary uses server text or formats recovery note cleanly', () => {
  assert.equal(previewSummary(null), '');
  assert.equal(previewSummary({preview_text: '将删除 3 个文件，共 12 MB；可以重新下载'}), '将删除 3 个文件，共 12 MB；可以重新下载');
  assert.equal(previewSummary({files: 0, bytes: 0, recoverable: false}), '当前没有可清理的文件');
  assert.equal(previewSummary({files: 4, bytes: 2 * 1024 * 1024, recoverable: true}), '将删除 4 个文件，共 2.0 MB；可以重新下载');
  assert.equal(previewSummary({files: 2, bytes: 1024 * 1024, recoverable: false}), '将删除 2 个文件，共 1.0 MB；不可恢复');
});

test('STORAGE_RULES covers all 6 automatic rules in plain Chinese', () => {
  assert.equal(STORAGE_RULES.length, 6);
  for (const r of STORAGE_RULES) {
    assert.ok(r.key && r.label);
    assert.doesNotMatch(r.label, /[0-9a-f]{16}|\/|_/);
  }
});

test('a pruned reader shows a retained overview and original link', () => {
  assert.equal(prunedReader({title:'Intact'}), null);
  const item={retention:{tier:'30', original_url:'https://example.test/item'}, retention_quick:'保留的速览'};
  assert.deepEqual(prunedReader(item), {
    note:'全文已按保留规则清理，可打开原文',
    summary:'保留的速览',
    url:'https://example.test/item',
  });
  assert.equal(listExcerpt(item), '保留的速览');
});

test('obsidianPreviewSummary and obsidianExportResult format counts in plain Chinese', () => {
  assert.equal(obsidianPreviewSummary(null), '');
  assert.equal(obsidianPreviewSummary({create: 3, update: 1, untouched: 2, remove: 0}), '将新建 3 个文件、更新 1 个、保留 2 个未改动');
  assert.equal(obsidianPreviewSummary({create: 0, update: 0, untouched: 5, remove: 1}), '将新建 0 个文件、更新 0 个、保留 5 个未改动、移出 1 个已不存在的条目');
  assert.equal(obsidianExportResult({created: 4, updated: 2, untouched: 1, removed: 0}), '已导出：新建 4 个、更新 2 个、未改动 1 个');
  assert.equal(obsidianExportResult({created: 0, updated: 1, untouched: 3, removed: 2}), '已导出：新建 0 个、更新 1 个、未改动 3 个、移出 2 个已不存在的条目');
});
