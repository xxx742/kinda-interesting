// Product flags for this version. Defaults are the shipped behaviour; code behind a flag is kept, not deleted.
// Override in the browser console with localStorage.setItem('pi-flag-<name>','1') (or '0') and reload.
function flag(name,fallback){try{const v=localStorage.getItem('pi-flag-'+name);if(v==='1')return true;if(v==='0')return false}catch{}return fallback}
// 有点意思 v1: the "这份分析如何？（可选）有用 / 难理解 / 实质错误" control is hidden (no rating chores).
export const SHOW_READING_RATING=flag('reading-rating',false);
