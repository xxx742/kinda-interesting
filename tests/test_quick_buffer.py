from paths import APP_ROOT
"""12-09: the prompt still asks for ≤220 Chinese characters; acceptance allows up to 250."""
import insight_runtime as rt
def _rec(n):return {'quick_insight':'这'*(n-1)+'。','reason':'提供了一个具体的对照案例可以参考'}
def test_prompt_still_asks_220():
    src=(APP_ROOT / 'insight_runtime.py').read_text(encoding='utf-8')
    assert 'quick_insight最多220中文字' in src and '最多220字' in src
def test_accepts_up_to_250():
    assert rt.QUICK_ACCEPT_MAX==250
    assert 'ceiling' not in (rt.reader_quick_error(_rec(240)) or '')
    assert 'ceiling' not in (rt.reader_quick_error(_rec(250)) or '')
def test_rejects_over_250():
    assert rt.reader_quick_error(_rec(251))=='Chinese Quick exceeds 250 character ceiling'
