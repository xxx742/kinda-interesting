"""12-09: 能学到什么 is written by the full-text pick Quick (learn), validated, and absent on old records is tolerated."""
import insight_runtime as ir

def test_rule_text():
    r=ir.READER_LEARN_RULE
    assert '能学到什么' in r and '核心论证' in r and '30–70个中文字' in r and '不要硬塞数字' in r and '空字符串' in r and '词元' not in r
    assert ir.READER_LEARN_REV=='r6-1219-learn'

def test_learn_validation():
    base={'quick_insight':'某段速览正文'*8,'reason':'一个具体的推荐理由，说明这篇文章提供了哪种特别视角和对照，以及它和常见看法的差别在哪里'}
    assert ir.reader_learn_error({**base}) == 'learn missing'
    assert ir.reader_learn_error({**base,'learn':'短'}) == 'learn length invalid'
    assert ir.reader_learn_error({**base,'learn':base['reason']}) == 'learn repeats Quick or reason'
    assert ir.reader_learn_error({**base,'learn':''}) is None   # r6: empty = no transferable mechanism
    ok='当培训机构把自习座位打包进课程时，单店自习室失去获客入口，服务升级也难以弥补需求转移。'
    assert ir.reader_learn_error({**base,'learn':ok}) is None

def test_old_v4_records_still_valid_without_learn():
    rec={'quick_insight':'这是一段足够长的速览正文，用来检验旧记录在没有新字段时依然有效，不被重新判为失败。'*2,'reason':'提供了一个具体的对照视角'}
    assert ir.reader_quick_error(rec,separate=True) is None
