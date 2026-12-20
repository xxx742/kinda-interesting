export const QUESTION_EXAMPLE = '例如：有了 AI，小团队怎么分工更省时间？';
export const PROFILE_EXAMPLE = '例如：我想多看看 AI 怎么用在工作上，以及小公司怎么找到客户。';

export const EXAMPLE_PODCASTS = [
  { id: 'podcast-d48458cebe315b53', podcast_id: '61358d971c5d56efe5bcb5d2', name: '乱翻书', url: 'https://feed.xyzfm.space/yxuruh3f9mc4' },
  { id: 'podcast-457f88148ef05ba7', podcast_id: '6013f9f58e2f7ee375cf4216', name: '知行小酒馆', url: 'https://feed.xyzfm.space/j8yp8gxkmgqr' },
  { id: 'podcast-a5a51c231ba1a81d', podcast_id: '6388760f22567e8ea6ad070f', name: '面基', url: 'https://feed.xyzfm.space/6hpdgggtxpxb' },
];

export const EXAMPLE_ARTICLES = [
  { id: 'rss-noahpinion', name: 'Noahpinion', url: 'https://www.noahpinion.blog/feed' },
  { id: 'rss-notboring', name: 'Not Boring', url: 'https://www.notboring.co/feed' },
];

export const WECHAT_RSS_NOTE = '公众号没有官方 RSS，可用第三方工具生成 RSS 地址后粘贴进来。';

export const WIZARD_STEPS = [
  ['sources', '订阅来源'],
  ['models', '模型'],
  ['focus', '关注'],
  ['start', '开始'],
];

export function isFirstRunPreview(search = '') {
  try {
    return new URLSearchParams(search).get('pi_first_run') === '1';
  } catch {
    return false;
  }
}

export function shouldShowWizard({ settings, data, retainedCount = 0, bookCount = 0, agentTest = false, search = '' }) {
  if (!settings || !data) return false;
  if (settings.onboarded === true) return false;
  if (retainedCount > 0 || bookCount > 0) return false;
  if (agentTest && !isFirstRunPreview(search)) return false;
  return true;
}
