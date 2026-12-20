export const STORAGE_RULES = [
  {key: 'auto_prune_library_text', label: '每次更新后，按保留规则清理资料库旧全文'},
  {key: 'auto_clean_podcast_audio', label: '播客完成转录并采用后，自动清理本地音频文件（保留转录与下载链接）'},
  {key: 'auto_cap_image_cache', label: '每次更新后，把图片缓存保持在 100 MB 以内（保留最近看过的）'},
  {key: 'auto_prune_snapshots', label: '每次更新后，只保留最近 3 次更新的订阅源快照'},
  {key: 'auto_clean_refresh_steps', label: '每次更新完成后，只保留最终回执，清理中间过程快照'},
  {key: 'auto_compress_model_runs', label: '30 天前且不再用于重试的模型调用记录自动压缩归档（不动用量账本）'},
];

export function formatBytes(bytes) {
  const n = Number(bytes);
  if (!Number.isFinite(n) || n <= 0) return '0 B';
  const kb = n / 1024;
  if (kb < 1024) return `${Math.max(1, Math.round(kb))} KB`;
  const mb = kb / 1024;
  if (mb < 1024) return `${mb >= 10 ? mb.toFixed(0) : mb.toFixed(1)} MB`;
  const gb = mb / 1024;
  return `${gb.toFixed(2)} GB`;
}

export function buildStorageRows(categories = []) {
  return (Array.isArray(categories) ? categories : []).map(c => ({
    ...c,
    sizeLabel: formatBytes(c.bytes),
    countLabel: `${Number(c.files || 0).toLocaleString('en-US')} 个文件`,
  }));
}

export function previewSummary(preview) {
  if (!preview || typeof preview !== 'object') return '';
  if (preview.preview_text) return preview.preview_text;
  const count = Number(preview.files || 0);
  if (count <= 0) return '当前没有可清理的文件';
  const note = preview.recovery_note || (preview.recoverable ? '可以重新下载' : '不可恢复');
  return `将删除 ${count} 个文件，共 ${formatBytes(preview.bytes)}；${note}`;
}

export function obsidianPreviewSummary(preview) {
  if (!preview || typeof preview !== 'object') return '';
  const c = Number(preview.create || 0);
  const u = Number(preview.update || 0);
  const k = Number(preview.untouched || 0);
  const r = Number(preview.remove || 0);
  const base = `将新建 ${c} 个文件、更新 ${u} 个、保留 ${k} 个未改动`;
  return r > 0 ? `${base}、移出 ${r} 个已不存在的条目` : base;
}

export function obsidianExportResult(result) {
  if (!result || typeof result !== 'object') return '';
  const c = Number(result.created || 0);
  const u = Number(result.updated || 0);
  const k = Number(result.untouched || 0);
  const r = Number(result.removed || 0);
  const base = `已导出：新建 ${c} 个、更新 ${u} 个、未改动 ${k} 个`;
  return r > 0 ? `${base}、移出 ${r} 个已不存在的条目` : base;
}
