"""Small versioned Candidate overlay; frozen v2 and legacy validators stay intact."""
VERSION='claim-calibration-v1'
ROUND='deepseek-calibration-20261021'
GUIDANCE='''重建所有主要来源命题：事实声称、因果、预测、价值判断、建议。source_thesis_parts逐项标明类型，并在同一项说明该命题的证据充分性；作者确实声称不等于已验证。不要因为一个预测未获证明就宣告整篇不可分析。
只深入解释一个最影响判断的缺口：具体行动者采取什么动作，通过什么中间过程，在什么条件下产生什么可观察结果，收益/损失归谁。命名变量不是解释；无重大缺口时说明来源已有机制，不强造新颖性。
顶层adequacy仅表示能否交付有来源约束的公开论证；可重建主要论证且形成3至6组说明时用SUFFICIENT，不表示预测或外部事实成立。无法形成公开论证时INSUFFICIENT且steps=[]。逐命题的不确定性写在source_thesis_parts和boundary，禁止事后更改状态以强制通过。
每条确认/反转观察必须先命名具体假说，再写支持或反驳方向及理由。反转条件只放会削弱该假说的观察，不放其实现条件。区分国家总量、产业、企业利润、境内就业与居民收入。一个单位收益不证明另一个单位收益。
Framework、novelty和类比均可不产出；NONE时所有框架字段除boundary外为空，decision_rules=[]。沿用验证器：若选择PROPOSED则完整满足既有契约；没有真实跨域选择价值时用NONE。novelty_delta可明确“没有新增，价值在忠实重建/检验”。不画强制箭头。至少保留可竞争解释、限制和可区分观察。避免同义重复。
'''
EDITORIAL='''逐项分开attention_value（为何值得注意，即使Quick足够）、editorial_priority（本批HIGH/MEDIUM/LOW）、reading_depth（QUICK/DEEP）。三者不互相代替，不凑前三；遵守既有最多4项和来源/主题配额。Quick可以值得推荐。保存/感兴趣绝不表示读过、赞同或相信。每篇reason/comparison基于本篇来源，统一处理自述、预测、未核实和跨域迁移的证据门槛。不将硬件、非AI、短期商业机制先验降级；不把技术潜力当近期商业兑现。历史答案、已生成推荐和个人Shared Content不进入本次请求。'''
def editorial_schema(schema):
 import copy
 out=copy.deepcopy(schema)
 for d in out['properties']['decisions']['properties'].values():
  p=d['properties'];p.update(attention_value={'type':'string','minLength':1},editorial_priority={'type':'string','enum':['HIGH','MEDIUM','LOW']},reading_depth={'type':'string','enum':['QUICK','DEEP']})
  d['required']+=['attention_value','editorial_priority','reading_depth']
 return out

def config(choice):
 if choice not in ('deepseek','luna'):raise ValueError('Explicit provider required; Sol requires separate approval')
 return {'provider':'deepseek' if choice=='deepseek' else 'codex-account','model':'deepseek-flash' if choice=='deepseek' else 'gpt-6-luna','effort':'high' if choice=='deepseek' else 'medium','method':VERSION,'round':ROUND}
