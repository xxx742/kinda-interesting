// Evidence selection stays bounded in the DOM, while search reaches the entire source.
export function evidenceIndex(item) {
  const segments = new Map((item.transcript?.segments || []).map(s => [s.id, s]));
  let characters;
  const timestamp = ms => `${Math.floor(ms / 60000).toString().padStart(2, '0')}:${Math.floor(ms / 1000 % 60).toString().padStart(2, '0')}`;
  return item.evidence.map(e => {
    let text, label;
    if (e.kind === 'audio' || e.locator.segment_id) {
      if (e.kind === 'text') {
        characters ||= Array.from(item.content.text);
        text = characters.slice(e.locator.start, e.locator.end).join('');
      } else text = segments.get(e.locator.segment_id)?.text || '';
      label = `${timestamp(e.locator.start_ms)}–${timestamp(e.locator.end_ms)}`;
    } else {
      characters ||= Array.from(item.content.text);
      text = characters.slice(e.locator.start, e.locator.end).join('');
      label = `字符 ${e.locator.start}–${e.locator.end}`;
    }
    return {id: e.id, text, label};
  });
}
export function evidencePage(choices, query, page = 0, pageSize = 20) {
  const needle = query.trim().toLowerCase();
  const matches = needle ? choices.filter(e => `${e.text} ${e.label} ${e.id}`.toLowerCase().includes(needle)) : choices;
  const pages = Math.max(1, Math.ceil(matches.length / pageSize));
  const current = Math.min(Math.max(0, page), pages - 1);
  return {choices: matches.slice(current * pageSize, (current + 1) * pageSize), total: matches.length, pages, page: current};
}

// Full coverage is a server-validated contract; old labels alone are insufficient.
export function transcriptStatus(item) {
  if (item?._transcript_status?.valid) return {state: 'full', label: 'Full Transcript · ASR 未逐字核实'};
  if (item?.transcript) return {state: 'incomplete', label: 'Incomplete · 转录不完整或未通过校验'};
  return {state: 'description', label: 'Description-only · 仅节目简介'};
}
export function evidenceFor(item, id) {
  return (item._analysis_evidence || []).find(e => e.id === id) || item.evidence.find(e => e.id === id);
}
