export function subscriptionAddress(value) {
  return value.trim().replace(/\/+$/, '');
}

export function parseOpml(text, subscribed, parser = new DOMParser()) {
  if (/<!\s*(DOCTYPE|ENTITY)\b/i.test(text)) throw Error('订阅清单包含不支持的内容。');
  const doc = parser.parseFromString(text, 'application/xml');
  if (doc.documentElement?.localName.toLowerCase() !== 'opml' || doc.querySelector('parsererror')) {
    throw Error('无法读取这份 OPML 订阅清单。');
  }
  const outlines = [...doc.querySelectorAll('body outline')].filter(node =>
    node.hasAttribute('xmlUrl') || ['rss', 'atom'].includes(node.getAttribute('type')?.toLowerCase()));
  if (!outlines.length) throw Error('清单里没有订阅。');
  if (outlines.length > 500) throw Error('清单最多支持 500 条订阅，请分成几份导入。');
  const seen = new Set();
  return outlines.map(node => {
    const url = node.getAttribute('xmlUrl')?.trim() || '';
    const name = (node.getAttribute('title')?.trim() || node.getAttribute('text')?.trim() || '').slice(0, 160);
    const key = subscriptionAddress(url);
    const existing = subscribed.has(key);
    const duplicate = Boolean(key) && seen.has(key);
    if (key) seen.add(key);
    let issue = '';
    try {
      const parsed = new URL(url);
      if (parsed.protocol !== 'https:' || parsed.username || parsed.password || parsed.port ||
          parsed.search || parsed.hash || /\s/.test(url)) throw Error();
    } catch {
      issue = '需要公开的 HTTPS 订阅地址。';
    }
    return { url, name, existing, duplicate, issue, selected: !existing && !duplicate };
  });
}
