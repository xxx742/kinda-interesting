// One place for the "today's model quota" wording. reason 'cap' = not enough left for the NEXT call (the common case: the cap is not
// literally spent); 'cap_exhausted' = today's cap is truly used up. `what` finishes the sentence for the context (挂网 / 读点).
export const capIsExhausted=reason=>reason==='cap_exhausted';
export const isCapReason=reason=>reason==='cap'||reason==='cap_exhausted';
export function capCopy(reason,what='挂网'){
 if(capIsExhausted(reason))return '今天的模型额度用完了';
 return `今天剩下的模型额度不够做下一步${what}`;
}
