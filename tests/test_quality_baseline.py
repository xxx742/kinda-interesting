"""Synthetic metadata boundary checks; no claims about real publishers."""
from quality_baseline import source_identity

def test_original_repost_platform_and_author_are_separate():
    item={'source':{'name':'TEST_ONLY Repost','system':'WeChatRSS'},'content':{'text':'本文来自微信公众号：TEST_ONLY Original，作者：A\n\nBody\n\n作者: TEST_ONLY Repost'}}
    x=source_identity(item)
    assert x['original_publisher']=='TEST_ONLY Original'
    assert x['author']=='A' and x['reposting_publisher']=='TEST_ONLY Repost'
    assert x['acquisition_platform']=='WeChatRSS' and x['attribution_conflict']

def test_footer_is_never_promoted_to_original_author():
    x=source_identity({'source':{'name':'TEST_ONLY Repost','system':'WeChatRSS'},'content':{'text':'No attribution provided.\n'*100+'作者: TEST_ONLY Repost'}})
    assert x['author'] is None and x['original_publisher'] is None
