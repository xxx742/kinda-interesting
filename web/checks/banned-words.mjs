import { readFileSync } from 'node:fs';

const policy = JSON.parse(readFileSync(new URL('../banned-ui-words.json', import.meta.url), 'utf8'));
const rules = policy.words.map(rule => ({ ...rule, regex: new RegExp(rule.pattern, 'u') }));

export function bannedWords(text, { surface, file } = {}) {
  const clean = text.trim().replace(/\s+/gu, ' ');
  return rules.filter(({ word, regex }) => regex.test(clean) &&
    !policy.exceptions.some(exception => exception.text === clean && exception.word === word &&
      exception.surface === surface && (exception.file === undefined || exception.file === file)));
}
