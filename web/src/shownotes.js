// Publisher show notes: one display rule for every show. Lines keep the publisher's order and words;
// only lines the publisher already marked as labels or timestamps are styled. No section is ever invented.
const BRACKET = /^【[^】]{1,20}】\s*[:：]?$/;
const EMOJI = /^\p{Extended_Pictographic}️?\s*([^。，,！？!?；;]{1,16})$/u;
const CAPS = /^[A-Z][A-Z &]{1,20}[:：]$/;
const STAMP = /^((?:\d{1,2}:)?\d{1,2}:\d{2})\s+(.+)$/;

export function showNoteBlocks(text) {
  return (text || '').split('\n').map(line => line.trim()).filter(Boolean).map(line => {
    if (line.length <= 24 && (BRACKET.test(line) || EMOJI.test(line) || CAPS.test(line))) return {type: 'heading', text: line};
    const stamp = line.match(STAMP);
    return stamp ? {type: 'time', stamp: stamp[1], text: stamp[2]} : {type: 'paragraph', text: line};
  });
}

// The introduction runs until the first label that follows some prose (a leading label such as 【本期简介】 belongs to it);
// everything after stays together as the publisher's notes.
export function splitShowNotes(text) {
  const blocks = showNoteBlocks(text);
  const cut = blocks.findIndex((b, i) => b.type === 'heading' && blocks.slice(0, i).some(x => x.type !== 'heading'));
  return cut < 0 ? {intro: blocks, notes: []} : {intro: blocks.slice(0, cut), notes: blocks.slice(cut)};
}
