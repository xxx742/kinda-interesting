// Reader Deep Dive workflow states. Pure functions: reading them never calls a model or starts a job.

// Publisher durations arrive as "mm:ss", "h:mm:ss" or "mm:ss.mmm"; a bare number is ambiguous and stays unknown.
export function durationMinutes(text) {
  if (typeof text !== 'string' || !text.includes(':')) return null;
  const parts = text.split(':').map(Number);
  if (parts.some(n => !Number.isFinite(n))) return null;
  return parts.length === 3 ? parts[0] * 60 + parts[1] + parts[2] / 60 : parts.length === 2 ? parts[0] + parts[1] / 60 : null;
}

export const ASR_MAX_MINUTES = 240;
export const ASR_VERIFIED_MINUTES = 75;

// What the Reader can truthfully say about transcription for one episode. Mirrors podcast_jobs.start limits; the
// server still measures the real audio and remains the authority.
export function transcriptionState(item, job, {operational = true} = {}) {
  if (item?.kind !== 'episode') return null;
  if (item._transcript_status?.valid) return {state: 'TRANSCRIPT_AVAILABLE', label: '转录可用 · 机器转录，未逐字核实'};
  if (job?.status === 'RUNNING') return {state: 'PENDING', label: '正在转录', detail: job.phase};
  const audio = item.podcast?.audio_url || item.audio?.sha256;
  if (!audio) return {state: 'BLOCKED', label: '无法转录', detail: '来源没有真实音频地址；只能阅读发布方简介。'};
  if (item._audio_available === false) return {state: 'BLOCKED', label: '音频不可用', detail: '音频地址无法读取；未尝试下载或转录。'};
  const minutes = durationMinutes(item.podcast?.duration);
  if (minutes !== null && minutes > ASR_MAX_MINUTES) return {state: 'BLOCKED', label: '超出转录上限', detail: `发布方标注时长 ${item.podcast.duration}，超过 ${ASR_MAX_MINUTES} 分钟（4 小时）。这么长的节目在本机转录要超过 1 小时，所以这一集不转录。`};
  if (!operational) return {state: 'BLOCKED', label: '当前模式不支持转录', detail: '只读模式下不提交转录任务。'};
  if (['ERROR', 'INTERRUPTED', 'DRAFT_READY'].includes(job?.status)) return {state: 'FAILED', label: '上次转录未完成', detail: job.phase, action: 'retry'};
  if (job?.status === 'BUSY') return {state: 'PENDING', label: '本机正忙', detail: job.phase, action: 'retry'};
  if (item.transcript) return {state: 'FAILED', label: '已有转录未通过校验', detail: '现有转录不完整或未通过机器检查，不能作为完整节目证据。', action: 'retry'};
  return {state: 'DESCRIPTION_ONLY', label: '仅有发布方简介', detail: minutes === null ? '' : '', action: 'start'};
}

// Saved / unsaved / archived / historical-unreviewed: a description of retention, never of truth.
export function retentionState(deep, savedRow) {
  if (!deep) return null;
  if (savedRow?._archived) return {state: 'ARCHIVED', label: '已保存 · 已归档'};
  if (savedRow) return {state: 'SAVED', label: '已保存'};
  if (deep.historical_import) return {state: 'HISTORICAL', label: '历史导入 · 未保存'};
  return {state: 'UNSAVED', label: '未保存'};
}

export const UNSAVEABLE = ['REJECTED', 'FAILED', 'READ_ONLY_NOT_ADOPTED'];

// One label per analysis version, shared by the primary bar and the advanced version list.
// User-facing names only: internal record types and identifiers stay unchanged in stored analyses and diagnostics.
const CONTEXT = {USER_PROVIDED_CONTEXT: '含你的背景'};
export function versionLabel(a) {
  const kind = a.schema_version === 'shared-intelligence-v2' ? '共享研究 v2' : a.schema_version === 'shared-intelligence-v1' ? '共享研究' : a.experiment_version === 'e227-editorial-transfer-v1' ? (a.execution?.requested?.e227_slot === 3 ? 'E227 修订试点' : 'E227 首稿（未采用）') : a.analysis_strategy === 'e255-editorial-v1' ? 'E255 编辑试点' : a.analysis_strategy === 'two-stage-interview-v1' ? '两阶段试点' : a.schema_version === 'deep-intelligence-v2' ? '论证 v2 试点' : a.schema_version === 'deep-reader-v2' ? 'Deep v2 r' + (a.guidance_revision || '2.0') : '';
  const objective = a.thinking_task ? [a.thinking_task.objective === 'open_discovery' ? '开放研究' : '带问题研究', CONTEXT[a.thinking_task.context_status]].filter(Boolean).join(' · ') : '';
  const task = objective || (a.skill_version?.includes('v3') ? '早期 Skill v3' : a.skill_version?.includes('v2') ? '早期 Skill v2' : kind ? '' : '早期分析');
  const model=a.model || a.execution?.requested?.model;
  const label={'gpt-5.6-luna':'Luna 6','gpt-6-luna':'Luna 6','gpt-6.1-sol':'Sol 6.2','gpt-6.2-sol':'Sol 6.2'}[model] || geminiModelName(model);
  if (a.test_fixture || a.provider === 'fixture') return ['测试夹具 · 不是模型', kind].filter(Boolean).join(' · ');
  return [kind, task, label].filter(Boolean).join(' · ');
}

export function newestVersion(versions) {
  return [...versions].sort((a, b) => (b.generated_at || '').localeCompare(a.generated_at || ''))[0];
}

// The default version to open: the newest analysis on a current research contract, so a later pilot record does
// not silently replace it; otherwise the newest usable version. This is a default, never a statement of truth.
export const CURRENT_CONTRACTS = ['shared-intelligence-v2', 'shared-intelligence-v1', 'deep-reader-v2'];
export const isShared = a => ['shared-intelligence-v1', 'shared-intelligence-v2'].includes(a?.schema_version);
export function preferredVersion(versions) {
  const usable = versions.filter(a => !UNSAVEABLE.includes(a.status));
  const current = usable.filter(a => CURRENT_CONTRACTS.includes(a.schema_version));
  return newestVersion(current.length ? current : usable.length ? usable : versions);
}

// Every new Deep Dive runs one contract. A question is an input to it: it never changes the contract, and neither
// does the model. Older contracts stay readable; nothing here can start one.
export const CONTRACT = 'shared-intelligence-v2';
// 12-11: Luna 5.6 is retired from the selectors; a stored luna56 is read as Luna 6, and the fast Gemini entry shows as Gemini 4.
export const MODELS = [['luna', 'Luna 6'], ['sol61', 'Sol 6.2'], ['hydrogen', 'Gemini 4'], ['hydrogen_low', 'Gemini 4']];
export const isGeminiChoice = id => id === 'hydrogen' || id === 'hydrogen_low';
export const geminiModelName = model => ({'gemini-4-hydrogen-medium':'Gemini 4 Hydrogen','gemini-4-hydrogen-low':'Gemini 4 Hydrogen · 快'})[model];
export const modelName = id => (MODELS.find(m => m[0] === (id === 'luna56' ? 'luna' : id)) || [id, id === 'deepseek' ? 'DeepSeek Flash' : id === 'api' ? 'API 模型' : id])[1];
// Models whose research output has not yet been compared with Luna 5.6 on this library. That is said once, under the
// selector, in reader terms; option labels stay plain so it is not confused with the access check ("尚未验证").
export const QUALITY_UNREVIEWED = ['luna', 'sol61', 'hydrogen', 'hydrogen_low'];
export function modelOption(id, label, state) {
  if (['ACCESS_DENIED', 'UNAVAILABLE'].includes(state)) return {id, label: label + ' · 不可用', disabled: true, note: ''};
  return {id, label, disabled: false, note: QUALITY_UNREVIEWED.includes(id) ? label + ' 还没有和 Luna 5.6 在你的内容上对比过分析质量，结果请按候选看待。' : ''};
}
// The model is not part of the request: the server reads it from Settings, so label and call cannot disagree.
export function runRequest({question = '', background = '', rfQuestionId = null}) {
  const q = question.trim();
  return {
    contract: CONTRACT, reading_pilot: true, new_attempt: true,
    thinking_objective: q ? 'decision_focus' : 'open_discovery',
    decision_context: q ? {decision_question: q, ...(background.trim() ? {relevant_background: background} : {})} : {},
    ...(q && rfQuestionId ? {rf_question_id: rfQuestionId} : {}),
  };
}

// What a Reader opens with: the newest successful v2 or otherwise-adopted record. Older pilot candidates wait to be chosen.
export function openingVersion(versions = []) {
  const rows = versions.filter(a => a.schema_version === 'shared-intelligence-v2' ? !UNSAVEABLE.includes(a.status) : a.status !== 'REJECTED' && a.pilot_status !== 'CANDIDATE');
  return [...rows].sort((a, b) => (b.generated_at || '').localeCompare(a.generated_at || ''))[0] || null;
}

// The single primary action for the Deep Dive tab.
export function deepEntry({item, deep, versions, transcription}) {
  if (deep) return 'VIEWING';
  if (versions.length) return 'OPEN_EXISTING';
  if (item?.kind === 'episode' && transcription?.state !== 'TRANSCRIPT_AVAILABLE') return 'TRANSCRIBE_FIRST';
  return 'START';
}

// Generation facts shown only inside the collapsed technical diagnostics.
export function generationRecord(a) {
  return {provider: a.provider, model: a.model, requested_model: a.execution?.requested?.model || a.model, returned_model: a.returned_model || a.execution?.returned_model || null, effort: a.effort, effective_model: a.execution?.effective_model || 'UNKNOWN_NOT_RECORDED', contract: a.method_version || a.prompt_version, guidance_revision: a.guidance_revision, framework_selection: a.private_method_disposition, usage: a.execution?.usage, acceptance: a.acceptance_layers};
}
