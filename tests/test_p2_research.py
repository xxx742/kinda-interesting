import hashlib,json
from pathlib import Path
import pytest
import net_research as r
import youdianyisi_net as net

def samples(root):
    members=[]
    for i in range(3):
        iid=f'issue-{i}';key='WeChatRSS:'+iid;record=f'wechat:G:{i}:1'
        p=root/'imports/wechat'/(iid+'.json');p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps({'id':iid,'kind':'article','source':{'system':'WeChatRSS','record_id':record}}))
        quote=f'有时会有第{i}个例子。';body='前段\n'+quote+'\n后段'
        f=root/'wechat/article-source'/('wechat-G-'+str(i)+'-1')/(hashlib.sha256(body.encode()).hexdigest()+'.txt');f.parent.mkdir(parents=True);f.write_text(body)
        members.append({'pid':f'N01-S0{i+1}','key':key,'title':iid,'domain':str(i%2),'role':'例证','condition':'有时','quote':quote,'source_path':str(f.relative_to(root))})
    return [{'mid':'N01','short_name':'条件不同','type':'认知与判断','kind':'其他','sentence':'s','question':'q','predicts':'p','distinguishing':'d','members':members}]

def test_offline_import_is_atomic_idempotent_and_outside_live_net(tmp_path):
    inp=samples(tmp_path); prepared=r.prepare(tmp_path,inp);out=tmp_path/'youdianyisi'/r.NAME
    assert not r.save(tmp_path,prepared)['written'] and not out.exists()
    assert r.save(tmp_path,prepared,True)['written'];stamp=out.stat().st_mtime_ns
    assert not r.save(tmp_path,r.prepare(tmp_path,inp),True)['written'] and out.stat().st_mtime_ns==stamp
    assert net.load(tmp_path)['mechanisms']==[] and r.public(tmp_path)[0]['qualified'] is False
    source=r.original(tmp_path,'N01','N01-S01');assert source['before']=='前段\n' and source['after']=='\n后段'
    inp[0]['members'][1]['quote']='必定如此'
    with pytest.raises(ValueError):r.save(tmp_path,r.prepare(tmp_path,inp),True)
    assert out.stat().st_mtime_ns==stamp

def test_key_binding_retraction_and_changed_capture(tmp_path):
    inp=samples(tmp_path);m=inp[0]['members'];temp=m[0]['source_path'];m[0]['source_path']=m[1]['source_path']
    with pytest.raises(ValueError):r.prepare(tmp_path,inp)
    m[0]['source_path']=temp;r.save(tmp_path,r.prepare(tmp_path,inp),True)
    (tmp_path/temp).write_text('前段不一样但仍有'+m[0]['quote'])
    with pytest.raises(ValueError):r.original(tmp_path,'N01',m[0]['pid'])
    net.st.write_json(net.net_path(tmp_path),{'mechanisms':[],'pool_pids':{},'source_retractions':{m[1]['key']:{'pids':[]}}})
    assert len(r.public(tmp_path)[0]['members'])==2
    with pytest.raises(ValueError):r.original(tmp_path,'N01',m[1]['pid'])

def test_import_rejects_duplicate_and_unapproved_path(tmp_path):
    inp=samples(tmp_path);m=inp[0]['members'];m[2]=dict(m[1],pid=m[2]['pid'])
    with pytest.raises(ValueError):r.prepare(tmp_path,inp)
    for path in ('../outside','/var/elsewhere','private-data/../k','library/credentials.json'):
        with pytest.raises(ValueError):r.local_relative(path)
