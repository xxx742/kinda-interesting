import insight_runtime as m

def test_trailing_source_disclaimer_clause_is_removed():
    t = '节目拟解读全员信。节目时间线另列出 CEO 管算力等议题，但这些是简介标出的讨论方向，不能据此当作已核实结论。'
    new, orig = m.strip_hedge_tail(t)
    assert new == '节目拟解读全员信。节目时间线另列出 CEO 管算力等议题。' and orig == t

def test_whole_disclaimer_sentence_and_semicolon_clause():
    assert m.strip_hedge_tail('A 讲了 X。但以上说法仍需外部核实。')[0] == 'A 讲了 X。'
    assert m.strip_hedge_tail('简介提出，职能化可降低边际成本；简介未给出调整后的实际成效。')[0] == '简介提出，职能化可降低边际成本。'
    assert m.strip_hedge_tail('它把参与冲动联系到焦虑，但这些因素之间的解释仍需数据核实。')[0] == '它把参与冲动联系到焦虑。'

def test_argument_judgements_and_content_about_verification_stay():
    for t in ['韩国增长尚不足以证明中国市场可复制，真正的考验是盈利能否建立。',
              '海淀改革被用来说明个性化可与应试并存，但案例不足以证明普遍可复制。',
              '代码审查最多两轮，并由主 Agent核实发现，让人保留最终决策权。',
              '方法是多模型独立出方案；代码审查按风险分级，并由主 Agent核实发现。']:
        assert m.strip_hedge_tail(t) == (t, '')

def test_never_shorter_than_minimum():
    t = '短句。但这些仍需核实。'
    assert m.strip_hedge_tail(t, 40) == (t, '')

def test_rule_is_in_the_reader_quick_prompt():
    src = open(m.__file__, encoding='utf-8').read()
    assert "'''+HEDGE_RULE_TEXT+'''" in src and '不能据此当作已核实结论' in m.HEDGE_RULE_TEXT

def test_plain_comma_clause_about_the_material_is_removed():
    assert m.strip_hedge_tail('幽默讽刺是主要表达方式，材料中的事实与观点未作系统核验。')[0] == '幽默讽刺是主要表达方式。'
    t = '作者主张把探索交给发散模型、独立核验交给挑剔模型，并先验证再改动。'
    assert m.strip_hedge_tail(t) == (t, '')
