// Settings · 模型: pure helpers (no React, no fetch) so the Update row mapping and the source status line are testable.
// 12-11 (user): one Update row sets all five Update stages; Luna 5.6 is retired from every selector (a stored luna56 reads as Luna 6).

export const canon = id => id === 'luna56' ? 'luna' : id;
export const UPDATE_STAGES = ['screening', 'focus', 'quick', 'cards', 'attach'];
// Gemini 4 is one entry for the user; inside it follows model_routes.AGY_DEFAULT (fast for screening, quick, cards).
export const GEMINI_SPLIT = {screening: 'hydrogen_low', focus: 'hydrogen', quick: 'hydrogen_low', cards: 'hydrogen_low', attach: 'hydrogen'};
export const NAME = {luna: 'Luna 6', sol61: 'Sol 6.2', hydrogen: 'Gemini 4', hydrogen_low: 'Gemini 4', deepseek: 'DeepSeek'};
export const API_SERVICES = {
  openai: {label: 'OpenAI', baseUrl: 'https://api.openai.com/v1'},
  gemini: {label: 'Gemini API', baseUrl: 'https://generativelanguage.googleapis.com/v1beta/openai'},
  other: {label: '其他 OpenAI 兼容', baseUrl: ''},
};
export const modelLabel = (id, apiLabel) => canon(id) === 'api' ? apiLabel || 'API 模型' : NAME[canon(id)] || '其他模型';
const ROUTE_LABEL = {VERIFIED:'已验证',IMPLEMENTED_UNVERIFIED:'已接通 · 未验证',MISSING_ADAPTER:'缺少适配器',MISSING_AUTHORIZATION:'缺少授权',UNSUPPORTED:'尚未接入',DISABLED_HERE:'本环境停用'};
export const modelRouteLabel = status => ROUTE_LABEL[status];
const STAGE_NAME = {screening: '初筛', focus: '选推荐', quick: '速览', cards: '卡片', attach: '挂接'};

// 'luna' | 'sol61' | 'deepseek' | 'hydrogen' | 'mix' for the five stored Update stages.
export function updateChoice(stageModels) {
  const v = UPDATE_STAGES.map(s => canon(stageModels?.[s]));
  if (UPDATE_STAGES.every((st, i) => v[i] === GEMINI_SPLIT[st])) return 'hydrogen';
  if (v[0] && v.every(x => x === v[0])) return v[0] === 'hydrogen_low' ? 'mix' : v[0];
  return 'mix';
}

// 「现在的组合：初筛到速览 Luna 6，卡片与挂接 Sol 6.2」 — adjacent stages on the same model are named together.
export function mixLabel(stageModels, apiLabel) {
  const runs = [];
  for (const s of UPDATE_STAGES) {
    const label = modelLabel(stageModels?.[s], apiLabel);
    const last = runs[runs.length - 1];
    if (last && last.label === label) last.stages.push(s); else runs.push({label, stages: [s]});
  }
  const name = st => st.length === 1 ? STAGE_NAME[st[0]] : st.length === 2 ? STAGE_NAME[st[0]] + '与' + STAGE_NAME[st[1]] : STAGE_NAME[st[0]] + '到' + STAGE_NAME[st[st.length - 1]];
  return '现在的组合：' + runs.map(r => name(r.stages) + ' ' + r.label).join('，');
}

// The /api/settings body for choosing one model on the Update row. The server checks every stage again.
export function updatePayload(choice) {
  const c = canon(choice);
  return {action: 'model', ...Object.fromEntries(UPDATE_STAGES.map(s => [s + '_model', c === 'hydrogen' ? GEMINI_SPLIT[s] : c]))};
}

export const SETTINGS_TABS = {
  sources: [
    ['subscribed', '已订阅'],
    ['add', '添加来源'],
    ['sync', '同步与导入'],
  ],
  focus: [
    ['questions', '你关心的问题'],
    ['profile', '一句话说你关注什么'],
  ],
  models: [
    ['keys', 'Key 与用量'],
    ['stages', '各环节模型'],
    ['diagnostics', '诊断'],
  ],
  data: [
    ['updates', '更新记录'],
    ['storage', '存储'],
    ['export', '导出'],
  ],
};
export const MODEL_TABS = SETTINGS_TABS.models;
export function settingsTabFromSearch(panel, search) {
  const tabs = SETTINGS_TABS[panel];
  if (!tabs) return '';
  const value = new URLSearchParams(search || '').get('pi_tab');
  return tabs.some(([id]) => id === value) ? value : tabs[0][0];
}
export function diagnosticStatusLabel(status) {
  if (status === 'VERIFIED') return '可用';
  if (status === 'IMPLEMENTED_UNVERIFIED') return '未验证';
  return '不可用';
}

// A select value for a single-stage row (读透, 问题深入, 全书骨架): luna56 -> luna, the fast Gemini entry -> Gemini 4.
export const rowValue = id => ({luna56: 'luna', hydrogen_low: 'hydrogen'})[id] || id;

// 「12/11 同步 · 新 30 条」 — one short Chinese line per source; no status codes, no English, no URL.
const FAILED_TEXT = {INCOMPLETE_CONTENT: '源站没返回文章', AUTH_REQUIRED: '需要来源凭据', SOURCE_REFUSED: '源站拒绝访问，每次更新仍会试一次', SOURCE_UNAVAILABLE: '连不上源站', FAILED: '同步没完成'};
export const SYNC_OK = ['SUCCESS', 'SUCCESS_WITH_NEW_ITEMS', 'SUCCESS_NO_NEW_ITEMS'];
export function syncDay(value) {
  if (!value) return '';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return '';
  const parts = Object.fromEntries(new Intl.DateTimeFormat('en-GB', { month: 'numeric', day: 'numeric'}).formatToParts(d).map(p => [p.type, p.value]));
  return `${Number(parts.month)}/${Number(parts.day)}`;
}
export function sourceStatusLine(health, at) {
  const day = syncDay(at);
  const head = day ? day + ' 同步' : '已同步';
  if (!health) return '尚无同步记录';
  const status = health.status;
  const apple = typeof health.message === 'string' && health.message.includes('Apple');
  let tail;
  if (SYNC_OK.includes(status)) {
    const created = Number(health.created) || 0;
    tail = created > 0 ? `新 ${created} 条` : status === 'SUCCESS_WITH_NEW_ITEMS' ? '有新内容' : '没有新内容';
    if (apple) tail += ' · 经 Apple 播客目录获取';
  } else tail = FAILED_TEXT[status] || '状态未知';
  return head + ' · ' + tail;
}

export const NO_MODEL_CHANNEL = '还没有可用的模型通道：登录 Codex / Antigravity，或填写一个 API Key。';

const channelFor = id => ({luna:'codex', sol61:'codex', hydrogen:'antigravity', deepseek:'deepseek', api:'api'})[rowValue(id)];

export function modelChannelReadiness(settings) {
  const auth = settings?.model_matrix?.authorization;
  const codex = settings?.manual_deep_models;
  return {
    codex: Boolean(codex?.luna?.can_invoke || codex?.sol61?.can_invoke ||
      (codex?.luna?.can_invoke == null && codex?.luna?.auth === 'CHATGPT')),
    antigravity: Boolean(settings?.gemini_quota?.available),
    deepseek: Boolean(auth?.deepseek?.ok ?? settings?.model_keys?.deepseek?.set),
    api: Boolean(auth?.api?.ok ?? (settings?.model_keys?.api?.set && settings?.api_model?.model)),
  };
}

export function updateAllowanceNote(settings) {
  const ready = modelChannelReadiness(settings);
  if (!Object.values(ready).some(Boolean)) return NO_MODEL_CHANNEL;
  const models = [...new Set(UPDATE_STAGES.map(s => settings?.stage_models?.[s]).filter(Boolean))];
  const auth = settings?.model_matrix?.authorization;
  if (!models.length || models.some(model => !(auth?.[model]?.ok ?? ready[channelFor(model)]))) {
    return '更新今日的模型尚未授权。请登录对应的本机工具或填写 API Key，并在设置 → 模型检查所选通道。';
  }
  const channels = [...new Set(models.map(channelFor))];
  if (channels.length === 1 && channels[0] === 'codex') return '已检测到本机登录的 Codex：更新今日会使用你的 ChatGPT 订阅额度，可以不填 Key。';
  if (channels.length === 1 && channels[0] === 'antigravity') return '已检测到本机登录的 Antigravity：更新今日会使用你的 Google AI 订阅额度，可以不填 Key。';
  const allowance = {codex:'你的 ChatGPT 订阅额度（Codex）', antigravity:'你的 Google AI 订阅额度（Antigravity）', deepseek:'DeepSeek API Key 所属账号的额度', api:'所配置 API Key 所属账号的额度'};
  return `更新今日会使用${channels.map(channel => allowance[channel]).join('、')}。`;
}

export function firstUpdateCostNote(settings) {
  if (!settings) return '';
  const ready = modelChannelReadiness(settings);
  const auth = settings?.model_matrix?.authorization;
  const stages = settings?.stage_models || {};
  const apiLabel = settings?.api_model?.model || settings?.model_matrix?.models?.find(m => m.id === 'api')?.label;
  const configured = UPDATE_STAGES.map(s => stages[s]).filter(Boolean);
  if (!Object.values(ready).some(Boolean) || !configured.length) {
    return '每 10 条新内容约 3 万 Token，长文会增加用量。还没有可用的模型通道，请先在设置 → 模型登录或填写 API Key。';
  }
  if (configured.some(id => !(auth?.[id]?.ok ?? ready[channelFor(id)]))) {
    return '每 10 条新内容约 3 万 Token，长文会增加用量。更新今日的模型尚未授权，请先在设置 → 模型完成配置。';
  }
  const names = [...new Set(configured.map(id => modelLabel(id, apiLabel)))].join('、');
  return `每 10 条新内容约 3 万 Token，长文会增加用量。文章内容、播客文字和研究关注会发给 ${names}。`;
}

export function noChannelGuide(settings) {
  const ready = modelChannelReadiness(settings);
  if (Object.values(ready).some(Boolean)) return null;
  const codexNotInstalled = settings?.manual_deep_models?.luna?.status === 'CLI_NOT_INSTALLED';
  const agyNotInstalled = settings?.gemini_quota?.message === '未安装 Antigravity。';
  if (codexNotInstalled && agyNotInstalled) {
    return {
      neitherInstalled: true,
      text: '这台电脑尚未检测到 Codex 或 Antigravity。最简单的方式是直接在下方「API Key」粘贴 DeepSeek、OpenAI 或 Gemini 的 API Key；如果已有 ChatGPT / Google AI 客户端，也可以安装并登录后点「重新检测」。',
    };
  }
  return {
    neitherInstalled: false,
    text: '这台电脑已有客户端但尚未登录：在 Codex 或 Antigravity 完成登录后点「重新检测」，也可以直接在下方粘贴 API Key。',
  };
}

export function describeDefaultModel(settings) {
  const stages = settings?.stage_models || {};
  const apiLabel = settings?.api_model?.model || settings?.model_matrix?.models?.find(x => x.id === 'api')?.label;
  const usedModels = new Set(Object.values(stages).map(rowValue).filter(Boolean));
  const channels = new Set([...usedModels].map(channelFor));
  const entries = [
    ['更新今日', UPDATE_STAGES.filter(s => s !== 'attach').map(s => stages[s])],
    ['挂到网上', [stages.attach]],
    ['读透', [stages.deep]],
    ['资料库关联', [stages.connections]],
    ['全书骨架', [settings?.skeleton_model || stages.deep]],
  ];
  const descriptions = entries.flatMap(([label, ids]) => {
    const models = [...new Set(ids.map(rowValue).filter(Boolean))];
    return models.length ? [`「${label}」使用 ${models.map(id => modelLabel(id, apiLabel)).join('、')}`] : [];
  });
  const skeleton = rowValue(settings?.skeleton_model);
  const choices = new Set([...usedModels, ...[skeleton].filter(Boolean)]);
  const mixed = choices.size > 1;
  const choice = mixed ? 'mix' : [...choices][0] || '';
  const label = mixed ? '各环节不同 · 见高级' : choice ? modelLabel(choice, apiLabel) : '请先配置至少一种通道';
  return { mixed, choice, label, usedModels, channels, description: descriptions.length ? descriptions.join('，') + '。' : NO_MODEL_CHANNEL };
}

export function defaultModelPayload(choice) {
  const c = canon(choice);
  const stageMap = Object.fromEntries(UPDATE_STAGES.map(s => [s + '_model', c === 'hydrogen' ? GEMINI_SPLIT[s] : c]));
  return { action: 'model', ...stageMap, deep_model: c, skeleton_model: c };
}

export function channelCatalog(settings, channel) {
  const cat = settings?.model_catalog?.[channel];
  if (cat && Array.isArray(cat.models) && cat.models.length > 0) {
    return { models: cat.models, unconfirmed: Boolean(cat.unconfirmed) };
  }
  if (channel === 'codex') {
    return {
      models: [
        { id: 'luna', slug: 'gpt-6-luna', label: 'Luna 6', confirmed: false },
        { id: 'sol61', slug: 'gpt-6.2-sol', label: 'Sol 6.2', confirmed: false },
      ],
      unconfirmed: true,
    };
  }
  if (channel === 'antigravity') {
    return {
      models: [{ id: 'hydrogen', slug: 'gemini-4-hydrogen-medium', label: 'Gemini 4', confirmed: false }],
      unconfirmed: true,
    };
  }
  return { models: [], unconfirmed: false };
}

export function settingsColumnSummaries({ settings, data, storage, formatBytes }) {
  const rows = settings?.sources || [];
  const active = rows.filter(s => !s.removed);
  const healthMap = new Map((data?.refresh?.last_rss?.sources || []).map(h => [h.name, h]));
  const issueCount = active.filter(r => {
    const h = healthMap.get(r.name);
    return h && !SYNC_OK.includes(h.status);
  }).length;
  const sourcesText = settings
    ? (issueCount > 0 ? `${active.length} 个在订 · ${issueCount} 个需要处理` : `${active.length} 个在订 · 全部正常`)
    : '正在读取…';

  const rf = settings?.research_focus;
  const qCount = (rf?.questions || []).filter(q => !q.archived).length;
  const hasProfile = Boolean((rf?.reader_profile || '').trim());
  const focusText = settings
    ? `${qCount > 0 ? `${qCount} 个关注问题` : '还没有问题'} · ${hasProfile ? '已设关注方向' : '未设关注方向'}`
    : '正在读取…';

  const ready = modelChannelReadiness(settings);
  const readyChannels = [ready.codex, ready.antigravity, ready.deepseek || ready.api].filter(Boolean).length;
  const def = describeDefaultModel(settings);
  const modelsText = !settings
    ? '正在读取…'
    : readyChannels === 0
      ? '未配置通道 · 需先登录或填 Key'
      : `${def.mixed ? '各环节不同' : '默认 ' + def.label} · ${readyChannels} 种通道已就绪`;

  let dataText = '点击查看本机占用与导出';
  if (storage && typeof formatBytes === 'function') {
    const cleanableBytes = storage.cleanable_bytes != null
      ? Number(storage.cleanable_bytes) || 0
      : (storage.categories || []).filter(c => c.cleanable).reduce((sum, c) => sum + (Number(c.cleanable_bytes ?? c.bytes) || 0), 0);
    dataText = cleanableBytes > 0
      ? `${formatBytes(storage.total_bytes)} · ${formatBytes(cleanableBytes)} 可清理`
      : `${formatBytes(storage.total_bytes)} · 暂无需清理`;
  }

  return {
    sources: { summary: sourcesText, warnCount: issueCount, warn: issueCount > 0 },
    focus: { summary: focusText, warn: false },
    models: { summary: modelsText, warn: Boolean(settings && readyChannels === 0) },
    data: { summary: dataText, warn: false },
  };
}
