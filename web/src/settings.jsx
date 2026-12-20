import { QUESTION_EXAMPLE, PROFILE_EXAMPLE, WECHAT_RSS_NOTE } from './first-run.js';
import SourceSubscription from './source-subscription.jsx';
import {YdsSettings} from './youdianyisi.jsx';
import React,{useEffect,useState} from 'react';
import {toast} from './toast.jsx';
import {API_SERVICES,modelLabel,UPDATE_STAGES,diagnosticStatusLabel,rowValue,sourceStatusLine,SYNC_OK,syncDay,describeDefaultModel,modelChannelReadiness,NO_MODEL_CHANNEL,noChannelGuide,defaultModelPayload,channelCatalog,settingsColumnSummaries} from './model-settings.js';
import BriefProgress from './refresh-status.jsx';
import {SourceMark} from './source-identity.jsx';
import {CollectionDivider} from './workspace-shell.jsx';
import {STORAGE_RULES,formatBytes,buildStorageRows,previewSummary,obsidianPreviewSummary,obsidianExportResult} from './storage.js';
import {isAgentTest} from './agent-mode.js';
import {humanModelName,humanStatus,humanStage,humanUsage,humanMessage} from './plain-codes.js';

const PANELS=[
 ['sources','来源'],
 ['focus','关注'],
 ['models','模型'],
 ['data','数据'],
];
const currentPanel=()=>{const value=new URLSearchParams(location.search).get('pi_settings');return PANELS.some(([id])=>id===value)?value:'sources'};
const blank={kind:'podcast',name:'',url:'',enabled:true};
const stamp=value=>value?new Date(value).toLocaleString('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false}):'暂无记录';
const ok=status=>SYNC_OK.includes(status);

const COLS=[
 {key:'screen',label:'初筛与速览',stages:['screening','quick']},
 {key:'focus',label:'选推荐',stages:['focus']},
 {key:'cards',label:'有意思在哪',stages:['cards']},
 {key:'attach',label:'挂到网上',stages:['attach']},
 {key:'deep',label:'读透',stages:['deep']},
 {key:'skeleton',label:'全书骨架',stages:['skeleton']},
];
const WORST=['MISSING_AUTHORIZATION','DISABLED_HERE','UNSUPPORTED','MISSING_ADAPTER','IMPLEMENTED_UNVERIFIED','VERIFIED'];
const MODEL_IDS=['hydrogen','luna','sol61','deepseek','api'];
const UPDATE_ONLY_STAGES=['screening','quick','focus','cards'];
const STAGE_ROWS=[
 {key:'update',stages:UPDATE_ONLY_STAGES,label:'点更新今日时',when:'点击更新今日',note:'初筛、选推荐、写速览、有意思在哪'},
 {key:'attach',stages:['attach'],label:'挂到网上',when:'更新今日或手动挂接',note:'把有意思的点挂入你关心的问题网络'},
 {key:'deep',stages:['deep'],label:'读透',when:'你点击时',note:'文章、播客与书的单章精读分析；开始前仍会由你确认'},
 {key:'skeleton',stages:['skeleton'],label:'全书骨架',when:'导入书籍时自动',note:'导入书籍后提取作者路标段落，每本书 1 次调用'},
];
const CLEANABLE_META={
 podcast_audio:'已完成转录的本地录音，需要时可重新下载',
 image_cache:'超出 100 MB 上限的旧配图缓存',
 feed_snapshots:'保留最近 3 次，清理更早的原始抓取快照',
 refresh_records:'只保留每轮最终结果回执，清理过程快照',
 model_runs:'30 天前且不再用于重试的明细压缩归档',
};

const worstCell=cs=>{
 if(!cs.length)return null;
 const rank=s=>{const i=WORST.indexOf(s);return i===-1?0:i};
 const c=cs.reduce((a,b)=>rank(b.status)<rank(a.status)?b:a);
 return {...c,runs:Math.min(...cs.map(x=>x.runs||0))};
};

export function Heading({eyebrow,title,children,action}){
 return <header className="pi-pane-head">
  <div>{eyebrow&&<small>{eyebrow}</small>}<h2>{title}</h2>{children&&<p className="pi-pane-desc">{children}</p>}</div>
  {action}
 </header>;
}

export function GroupHead({title,description,action}){
 return <div className="settings-group-head">
  <div><h3>{title}</h3>{description&&<p className="settings-group-desc">{description}</p>}</div>
  {action&&<div className="settings-group-action">{action}</div>}
 </div>;
}

export function ApiKeyGroup({settings,locked,request}){
 const [draft,setDraft]=useState(''),[editing,setEditing]=useState(false),[confirmRemove,setConfirmRemove]=useState(false);
 const ds=settings?.model_keys?.deepseek||{set:false,last4:''};
 const showInput=!ds.set||editing;
 async function saveKey(e){
  e.preventDefault();
  if(!draft.trim())return;
  const out=await request('/api/model-key',{provider:'deepseek',key:draft});
  if(out){setDraft('');setEditing(false);setConfirmRemove(false)}
 }
 async function removeKey(){
  const out=await request('/api/model-key',{provider:'deepseek',remove:true});
  if(out){setDraft('');setEditing(false);setConfirmRemove(false)}
 }
 return <section className="settings-group api-key-group" aria-label="你的 API Key">
  <GroupHead title="DeepSeek API Key" description={isAgentTest()?'测试模式：不会写入真实 Key':undefined}/>
  <div className="settings-row">
   <div className="settings-row-info">
    <strong>DeepSeek</strong>
    {ds.set&&!editing?<small>已设置 · 末尾 {ds.last4}</small>:<small>只存在这台电脑上，不会上传，也不会显示出来。</small>}
   </div>
   {showInput?<form className="settings-row-control" onSubmit={saveKey}>
    <input type="password" autoComplete="off" aria-label="DeepSeek API Key" placeholder="输入 DeepSeek API Key" value={draft} disabled={locked} onChange={e=>setDraft(e.target.value)}/>
    <button type="submit" className="settings-primary" disabled={locked||!draft.trim()}>保存</button>
    {ds.set&&editing&&<button type="button" disabled={locked} onClick={()=>{setEditing(false);setDraft('')}}>取消</button>}
   </form>:confirmRemove?<div className="settings-row-control" role="region" aria-label="确认移除 DeepSeek API Key">
    <span className="api-key-confirm-text">确认移除？</span>
    <button type="button" className="settings-primary" disabled={locked} onClick={removeKey}>确认移除</button>
    <button type="button" disabled={locked} onClick={()=>setConfirmRemove(false)}>取消</button>
   </div>:<div className="settings-row-control api-key-actions">
    <div className="api-key-controls">
     <button type="button" disabled={locked} onClick={()=>request('/api/model-validate',{model:'deepseek'})}>检查 Key 是否可用</button>
     <button type="button" disabled={locked} onClick={()=>{setEditing(true);setConfirmRemove(false);setDraft('')}}>更换</button>
     <button type="button" disabled={locked} onClick={()=>setConfirmRemove(true)}>移除</button>
    </div>
    <small className="api-key-validate-note">只查询模型目录，不生成内容，不计费。</small>
   </div>}
  </div>
 </section>;
}

export function ConfiguredApiModel({settings,locked,request}){
 const saved=settings?.api_model;
 const service=saved?.service||'openai';
 const [fields,setFields]=useState({service,base_url:saved?.base_url||'',model:saved?.model||''});
 const [draft,setDraft]=useState(''),[editing,setEditing]=useState(false),[confirmRemove,setConfirmRemove]=useState(false);
 const key=settings?.model_keys?.api;
 const preset=API_SERVICES[fields.service].baseUrl;
 const baseUrl=preset||fields.base_url;
 const dirty=fields.service!==service||baseUrl!==saved?.base_url||fields.model!==saved?.model;
 useEffect(()=>{setFields({service,base_url:saved?.base_url||'',model:saved?.model||''})},[service,saved?.base_url,saved?.model]);
 const change=(name,value)=>setFields(prev=>({...prev,[name]:value}));
 async function saveModel(e){
  e.preventDefault();
  const out=await request('/api/settings',{action:'api_model',...fields,base_url:baseUrl});
  if(out?.settings?.api_model)setFields(out.settings.api_model);
 }
 async function saveKey(e){
  e.preventDefault();
  if(await request('/api/model-key',{provider:'api',key:draft})){setDraft('');setEditing(false)}
 }
 async function removeKey(){
  if(await request('/api/model-key',{provider:'api',remove:true})){setConfirmRemove(false);setDraft('');setEditing(false)}
 }
 const keyForm=!key?.set||editing?<form className="settings-row-control" onSubmit={saveKey}>
  <input type="password" aria-label="API 模型 Key" autoComplete="off" maxLength={4096} required placeholder="输入 API Key" value={draft} disabled={locked} onChange={e=>setDraft(e.target.value)}/>
  <button type="submit" className="settings-primary" disabled={locked||!draft}>保存</button>
  {key?.set&&editing&&<button type="button" disabled={locked} onClick={()=>{setEditing(false);setDraft('')}}>取消</button>}
 </form>:confirmRemove?<div className="settings-row-control" role="region" aria-label="确认移除 API 模型 Key">
  <span className="api-key-confirm-text">确认移除？</span>
  <button type="button" className="settings-primary" disabled={locked} onClick={removeKey}>确认移除</button>
  <button type="button" disabled={locked} onClick={()=>setConfirmRemove(false)}>取消</button>
 </div>:<div className="settings-row-control">
  <button type="button" disabled={locked} onClick={()=>{setEditing(true);setConfirmRemove(false);setDraft('')}}>更换</button>
  <button type="button" disabled={locked} onClick={()=>setConfirmRemove(true)}>移除</button>
 </div>;
 return <section className="settings-group" aria-label="另一个 API 模型">
  <GroupHead title="其他 API 模型" description="OpenAI 兼容格式；按服务商计费。"/>
  <form className="settings-form-rows" onSubmit={saveModel}>
   <div className="settings-row">
    <div className="settings-row-info"><strong>服务</strong></div>
    <div className="settings-row-control"><select aria-label="服务" value={fields.service} disabled={locked} onChange={e=>setFields({...fields,service:e.target.value,base_url:fields.service==='other'?fields.base_url:''})}>
     {Object.entries(API_SERVICES).map(([id,opt])=><option key={id} value={id}>{opt.label}</option>)}
    </select></div>
   </div>
   <div className="settings-row">
    <div className="settings-row-info"><strong>地址</strong>{preset&&<small>按所选服务自动填写</small>}</div>
    <div className="settings-row-control"><input type="url" aria-label="地址" required maxLength={2048} value={baseUrl} readOnly={Boolean(preset)} disabled={locked} placeholder="https://…/v1" onChange={e=>change('base_url',e.target.value)}/></div>
   </div>
   <div className="settings-row">
    <div className="settings-row-info"><strong>模型名</strong>{fields.service==='other'&&fields.model.trim()?<small>未验证</small>:<small>填服务商给的模型名</small>}</div>
    <div className="settings-row-control"><input aria-label="模型名" required maxLength={200} value={fields.model} disabled={locked} placeholder="例如 gpt-4.1-mini" onChange={e=>change('model',e.target.value)}/>
     <button type="submit" className="settings-primary" disabled={locked||!dirty||!baseUrl||!fields.model.trim()}>保存</button></div>
   </div>
  </form>
  <div className="settings-row">
   <div className="settings-row-info"><strong>Key</strong><small>{key?.set?'已设置 · 末尾 '+key.last4:'只存在这台电脑上，不会上传，也不会显示出来。'}</small></div>
   {keyForm}
  </div>
 </section>;
}

function SourcesPanel({settings,data,receipts,locked,running,request,onReload}){
 const [managedId,setManagedId]=useState(null);
 const [showEditor,setShowEditor]=useState(false);
 const [showSync,setShowSync]=useState(false);
 const [source,setSource]=useState(blank);
 const [token,setToken]=useState('');
 const [episode,setEpisode]=useState('');

 const rows=settings?.sources||[];
 const active=rows.filter(s=>!s.removed);
 const archived=rows.filter(s=>s.removed);
 const healthByName=new Map((receipts?.last_rss?.sources||[]).map(h=>[h.name,h]));
 const finishedAt=receipts?.last_rss?.finished_at||receipts?.last_rss?.started_at;

 const issueSources=active.filter(r=>{const h=healthByName.get(r.name);return h&&!ok(h.status)});
 const normalSources=active.filter(r=>{const h=healthByName.get(r.name);return !h||ok(h.status)});
 const lastSyncText=finishedAt?syncDay(finishedAt)+' '+new Date(finishedAt).toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit',hour12:false}):'暂无';

 function openEdit(row){
  setSource(row);
  setShowEditor(true);
  setShowSync(false);
 }

 function renderSourceRow(row,isIssue){
  const health=healthByName.get(row.name);
  const expanded=managedId===row.id;
  const dotClass=!row.enabled?'dot is-muted':isIssue?(health?.status==='INCOMPLETE_CONTENT'?'dot is-warn':'dot is-danger'):'dot';
  const statusClass=isIssue?(health?.status==='INCOMPLETE_CONTENT'?'pi-source-status is-warn':'pi-source-status is-danger'):'pi-source-status';
  const statusLine=!row.enabled?'已停用同步（历史内容仍可在资料库阅读）':!data?'正在读取同步记录':sourceStatusLine(health,finishedAt);
  return <React.Fragment key={row.id}>
   <div className={'pi-source-row'+(isIssue?' is-issue':'')}>
    <div className="pi-source-name">
     <span className={dotClass} aria-hidden="true"/>
     <span className="pi-source-title">{row.name}</span>
     <span className="pi-source-kind">{row.kind==='podcast'?'播客':row.kind==='rss'?'文章 RSS':'公众号'}</span>
    </div>
    <div className={statusClass} title={statusLine}>{statusLine}</div>
    <div>
     <button type="button" className={'pi-btn pi-btn-sm'+(expanded?' pi-btn-soft':'')} onClick={()=>setManagedId(expanded?null:row.id)}>
      {expanded?'收起 ▴':'管理'}
     </button>
    </div>
   </div>
   {expanded&&<div className="pi-manage-drawer" role="region" aria-label={'管理 '+row.name}>
    <div className="pi-kv-grid">
     <div><span>订阅地址</span><strong>{row.url}</strong></div>
     <div><span>节目身份</span><strong>{row.podcast_id?'节目身份已验证':row.kind==='wechat'?'公众号身份由 RSS 地址限定':row.kind==='rss'?'文章 RSS 订阅地址':'尚无节目身份验证记录'}</strong></div>
     <div><span>最近同步结果</span><strong>{health?`${sourceStatusLine(health,finishedAt)} · 接收 ${health.received||0} 条`:'尚无同步记录'}</strong></div>
    </div>
    <div className="pi-manage-actions">
     <div className="pi-actions">
      <button type="button" className="pi-btn pi-btn-sm pi-btn-primary" disabled={locked} onClick={()=>openEdit(row)}>编辑地址或名称</button>
      <button type="button" className="pi-btn pi-btn-sm" disabled={locked||running} onClick={()=>request('/api/settings',{...row,enabled:!row.enabled})}>
       {row.enabled?'停用同步（保留历史可见）':'启用同步'}
      </button>
     </div>
     <button type="button" className="pi-btn pi-btn-sm pi-btn-danger" disabled={locked||running} onClick={async()=>{if(await request('/api/settings',{id:row.id,action:'remove'}))setManagedId(null)}}>
      归档并移除订阅
     </button>
    </div>
    <div className="pi-manage-note">停用仅暂停抓取，历史内容仍可在资料库阅读；归档会隐藏发现入口，已保存与收藏的条目不会删除，随时可恢复。</div>
   </div>}
  </React.Fragment>;
 }

 return <section id="settings-panel-sources" role="tabpanel" aria-labelledby="settings-tab-sources">
  <Heading eyebrow="设置 / 来源" title="订阅来源与同步状态"/>
  <div className="pi-summary-bar">
   <div>
    <strong>{settings?`已订阅 ${active.length} 个来源`:'正在读取本地来源…'}</strong>
    {settings&&<small>{normalSources.length} 个正常 · {issueSources.length} 个需要处理 · {archived.length} 个已归档</small>}
   </div>
   <div className="pi-actions">
    <button type="button" className="pi-btn pi-btn-soft" onClick={()=>{setShowSync(v=>!v);setShowEditor(false)}}>同步设置与单集导入</button>
    <button type="button" className="pi-btn pi-btn-primary" onClick={()=>{setSource(blank);setShowEditor(v=>!v);setShowSync(false)}}>+ 添加来源</button>
   </div>
  </div>

  {showEditor&&!source.id&&source.kind==='podcast'&&<section className="pi-card" id="settings-source-editor" aria-label="添加来源">
   <GroupHead title="添加来源"/>
   <SourceSubscription csrf={data?.csrf} sources={rows} onSaved={onReload}/>
   <p className="wizard-note">{WECHAT_RSS_NOTE}</p>
  </section>}
  {showEditor&&(source.id||source.kind==='wechat'||source.kind==='rss')&&<section className="pi-card" id="settings-source-editor" aria-label={source.id?'编辑来源':'添加来源'}>
   <GroupHead title={source.id?'编辑来源':'添加来源'} description="保存不会联网；验证只读取 RSS XML，不导入内容。新增节目只在 21 个自然日内同步元数据。"/>
   <form className="settings-form-rows" onSubmit={async e=>{e.preventDefault();if(await request('/api/settings',source)){setSource(blank);setShowEditor(false)}}}>
    <div className="settings-row">
     <div className="settings-row-info"><strong>来源类型</strong></div>
     <div className="settings-row-control"><select aria-label="来源类型" value={source.kind} disabled={Boolean(source.id)} onChange={e=>setSource({...blank,kind:e.target.value})}><option value="podcast">播客节目 RSS</option><option value="rss">文章 RSS</option><option value="wechat">微信公众号 RSS</option></select></div>
    </div>
    <div className="settings-row">
     <div className="settings-row-info"><strong>来源名称</strong></div>
     <div className="settings-row-control"><input required maxLength={160} aria-label="来源名称" value={source.name} onChange={e=>setSource({...source,name:e.target.value})}/></div>
    </div>
    <div className="settings-row">
     <div className="settings-row-info"><strong>订阅地址</strong><small>{source.kind==='wechat'?'填写已配置的微信订阅服务地址，不含凭据或查询参数。':source.kind==='rss'?'仅公开 HTTPS 的 RSS 2.0 或 Atom 地址，不含凭据或查询参数。':'仅公开 HTTPS，无凭据或查询参数。单集请使用单集导入。'}</small></div>
     <div className="settings-row-control"><input required type="url" aria-label="订阅地址" value={source.url} onChange={e=>setSource({...source,url:e.target.value})} placeholder="https://example.com/show/rss"/></div>
    </div>
    <div className="settings-actions">
     <button type="submit" className="pi-btn pi-btn-primary" disabled={locked||running}>保存来源</button>
     <button type="button" className="pi-btn" disabled={locked} onClick={async()=>{const v=await request('/api/source-validate',source);if(v?.status==='VALID'&&v.podcast_id)setSource(s=>({...s,podcast_id:v.podcast_id}))}}>验证地址</button>
     <button type="button" className="pi-btn" onClick={()=>{setSource(blank);setShowEditor(false)}}>取消</button>
    </div>
   </form>
  </section>}

  {showSync&&<section className="pi-card" aria-label="同步设置与单集导入">
   <GroupHead title="同步设置与单集导入" description={`播客窗口：${settings?.window?.from||'—'} 至 ${settings?.window?.to||'—'}，21 个自然日（含首尾）；无日期不自动导入，不回填旧集。`}/>
   <div className="settings-form-rows">
    <div className="settings-row">
     <div className="settings-row-info"><strong>本机订阅凭据</strong><small>{settings?.wechat_secret_present?'已配置（值隐藏）':'尚未配置'}</small></div>
     <div className="settings-row-control"/>
    </div>
    <div className="settings-row">
     <div className="settings-row-info"><strong>本次微信订阅口令（不保存）</strong></div>
     <div className="settings-row-control"><input type="password" autoComplete="off" aria-label="微信订阅口令" value={token} onChange={e=>setToken(e.target.value)}/></div>
    </div>
    <div className="settings-row">
     <div className="settings-row-info"><strong>本机转录</strong><small>{settings?.asr?.engine==='whisper.cpp'?'本机 Whisper 引擎':(settings?.asr?.engine||'未配置')} · {humanModelName(settings?.asr?.model)} · {settings?.asr?.model_present?'模型文件已就绪，运行时校验':'模型未就绪'}</small></div>
     <div className="settings-row-control"/>
    </div>
    <div className="settings-row">
     <div className="settings-row-info"><strong>导入一条历史单集简介</strong><small>仅支持小宇宙单集链接，不订阅整档节目、不下载音频、不启动转录。</small></div>
     <div className="settings-row-control">
      <input type="url" aria-label="历史单集链接" placeholder="https://www.xiaoyuzhoufm.com/episode/…" value={episode} onChange={e=>setEpisode(e.target.value)}/>
      <button type="button" className="pi-btn" disabled={locked||!episode||running} onClick={()=>request('/api/episode-import',{url:episode})}>仅导入这一集简介</button>
     </div>
    </div>
   </div>
  </section>}

  {issueSources.length>0&&<div>
   <div className="pi-section-title"><span>需要处理 · {issueSources.length}</span><span>上次更新 {lastSyncText}</span></div>
   <div className="pi-source-list">{issueSources.map(r=>renderSourceRow(r,true))}</div>
  </div>}

  <div>
   <div className="pi-section-title"><span>正常订阅 · {normalSources.length}</span><span>停用或归档均保留历史原文与收藏</span></div>
   <div className="pi-source-list">
    {normalSources.length>0?normalSources.map(r=>renderSourceRow(r,false)):<div className="pi-source-empty">暂无正常订阅来源</div>}
   </div>
  </div>

  <details className="pi-disclosure">
   <summary className="pi-disclosure-head">
    <span>已归档来源 · {settings?archived.length:'—'}{archived.length>0?`（${archived.map(a=>a.name).slice(0,2).join('、')}${archived.length>2?' 等':''}）`:''}</span>
    <span className="pi-disclosure-arrow"/>
   </summary>
   <div className="pi-disclosure-body">
    {archived.length>0?<div className="pi-source-list">
     {archived.map(row=><div key={row.id} className="pi-source-row">
      <div className="pi-source-name"><SourceMark label={row.name} url={(data?.items||[]).find(x=>x._subscription_id===row.id)?._channel_logo}/><span className="pi-source-title">{row.name}</span><span className="pi-source-kind">{row.kind==='podcast'?'播客':row.kind==='rss'?'文章 RSS':'公众号'}</span></div>
      <div className="pi-source-status">已归档 · 历史已隐藏，收藏保留</div>
      <div><button type="button" className="pi-btn pi-btn-sm" disabled={locked||running} onClick={()=>request('/api/settings',{...row,enabled:false})}>恢复来源</button></div>
     </div>)}
    </div>:<p className="pi-muted-note">暂无归档来源。恢复后先保持停用；历史重新可见，再由你决定是否启用同步。</p>}
   </div>
  </details>
 </section>;
}

function FocusPanel({settings,locked,request}){
 const rf=settings?.research_focus;
 const directions=rf?.directions||[];
 const activeQuestions=(rf?.questions||[]).filter(q=>!q.archived);
 const dirName=id=>directions.find(d=>d.id===id)?.name||'未分类';
 const atLimit=activeQuestions.length>=12;

 const [editingId,setEditingId]=useState(null),[editText,setEditText]=useState(''),[editDir,setEditDir]=useState(''),[editNewDir,setEditNewDir]=useState('');
 const [confirmArchive,setConfirmArchive]=useState(null);
 const [newText,setNewText]=useState(''),[newDir,setNewDir]=useState(()=>directions[0]?.id||'__new__'),[newDirName,setNewDirName]=useState('');
 const [profile,setProfile]=useState(rf?.reader_profile||'');

 useEffect(()=>{setProfile(rf?.reader_profile||'')},[rf?.reader_profile]);
 useEffect(()=>{if(newDir!=='__new__'&&!directions.some(d=>d.id===newDir))setNewDir(directions[0]?.id||'__new__')},[directions.length]);

 function startEdit(q){setConfirmArchive(null);setEditingId(q.id);setEditText(q.text);setEditDir(q.direction||directions[0]?.id||'__new__');setEditNewDir('')}
 function cancelEdit(){setEditingId(null);setEditText('');setEditDir('');setEditNewDir('')}
 async function saveEdit(e,id){
  e.preventDefault();if(!editText.trim())return;
  const body={action:'edit_question',id,text:editText.trim()};
  if(editDir==='__new__')body.new_direction=editNewDir.trim();else body.direction_id=editDir;
  if(await request('/api/research-focus',body))cancelEdit();
 }
 async function archiveQuestion(id){if(await request('/api/research-focus',{action:'archive_question',id}))setConfirmArchive(null)}
 async function addQuestion(e){
  e.preventDefault();if(!newText.trim()||atLimit)return;
  const body={action:'add_question',text:newText.trim()};
  if(newDir==='__new__')body.new_direction=newDirName.trim();else body.direction_id=newDir;
  if(await request('/api/research-focus',body)){setNewText('');setNewDirName('')}
 }
 async function saveProfile(e){e.preventDefault();await request('/api/research-focus',{action:'profile',reader_profile:profile})}

 return <section id="settings-panel-focus" role="tabpanel" aria-labelledby="settings-tab-focus">
  <Heading eyebrow="设置 / 关注" title="关心的问题与关注方向"/>

  <section className="pi-focus-section" aria-label="你关心的问题">
   <div>
    <h3 className="pi-focus-h3">你关心的问题</h3>
    <p className="pi-focus-desc">写下你长期在琢磨的问题。更新今日与读透时，会优先留意能推进这些问题的文章与论据（最多 12 个）。</p>
   </div>
   {activeQuestions.length>0&&<div className="pi-card" style={{padding:'6px 16px'}}>
    {activeQuestions.map(q=>editingId===q.id?<form key={q.id} className="settings-row focus-question-edit" onSubmit={e=>saveEdit(e,q.id)}>
     <div className="settings-row-info focus-edit-fields">
      <input className="pi-input" required maxLength={240} aria-label="编辑问题" value={editText} disabled={locked} onChange={e=>setEditText(e.target.value)}/>
      <div className="focus-edit-dir">
       <select className="pi-select" aria-label="编辑问题方向" value={editDir} disabled={locked} onChange={e=>setEditDir(e.target.value)}>{directions.map(d=><option key={d.id} value={d.id}>{d.name}</option>)}<option value="__new__">新方向…</option></select>
       {editDir==='__new__'&&<input className="pi-input" required maxLength={60} aria-label="新方向名称" placeholder="输入新方向名称" value={editNewDir} disabled={locked} onChange={e=>setEditNewDir(e.target.value)}/>}
      </div>
     </div>
     <div className="settings-row-control">
      <button type="submit" className="pi-btn pi-btn-sm pi-btn-primary" disabled={locked||!editText.trim()||(editDir==='__new__'&&!editNewDir.trim())}>保存</button>
      <button type="button" className="pi-btn pi-btn-sm" disabled={locked} onClick={cancelEdit}>取消</button>
     </div>
    </form>:<div key={q.id} className="settings-row">
     <div className="settings-row-info"><strong>{q.text}</strong><small>{dirName(q.direction)}</small></div>
     {confirmArchive===q.id?<div className="settings-row-control" role="region" aria-label="确认归档问题">
      <span className="api-key-confirm-text">确认归档？</span>
      <button type="button" className="pi-btn pi-btn-sm pi-btn-primary" disabled={locked} onClick={()=>archiveQuestion(q.id)}>确认归档</button>
      <button type="button" className="pi-btn pi-btn-sm" disabled={locked} onClick={()=>setConfirmArchive(null)}>取消</button>
     </div>:<div className="settings-row-control">
      <button type="button" className="pi-btn pi-btn-sm" disabled={locked} onClick={()=>startEdit(q)}>编辑</button>
      <button type="button" className="pi-btn pi-btn-sm" disabled={locked} onClick={()=>{setEditingId(null);setConfirmArchive(q.id)}}>归档</button>
     </div>}
    </div>)}
   </div>}

   <form className="pi-empty-focus" onSubmit={addQuestion}>
    <div className="pi-empty-focus-tip">{activeQuestions.length===0?'还没有添加问题。可以从一个你最近反复思考的问题开始：':atLimit?'已达到 12 个问题上限，可先归档不再关注的问题。':`继续添加关心的问题（当前 ${activeQuestions.length} / 12）：`}</div>
    <div className="pi-inline-form">
     <input className="pi-input" required maxLength={240} aria-label="新问题" placeholder={QUESTION_EXAMPLE} value={newText} disabled={locked||atLimit} onChange={e=>setNewText(e.target.value)}/>
     <select className="pi-select pi-focus-dir-select" aria-label="问题方向" value={newDir} disabled={locked||atLimit} onChange={e=>setNewDir(e.target.value)}>
      {directions.map(d=><option key={d.id} value={d.id}>归类：{d.name}</option>)}
      <option value="__new__">新方向…</option>
     </select>
     <button type="submit" className="pi-btn pi-btn-primary" disabled={locked||atLimit||!newText.trim()||(newDir==='__new__'&&!newDirName.trim())}>添加问题</button>
    </div>
    {newDir==='__new__'&&<div className="pi-inline-form">
     <input className="pi-input" required maxLength={60} aria-label="新方向名称" placeholder="输入新方向名称（例如：组织与激励）" value={newDirName} disabled={locked||atLimit} onChange={e=>setNewDirName(e.target.value)}/>
    </div>}
   </form>
  </section>

  <form className="pi-focus-section pi-focus-profile" onSubmit={saveProfile}>
   <div className="pi-focus-profile-head">
    <div>
     <h3 className="pi-focus-h3">一句话说你关注什么</h3>
     <p className="pi-focus-desc">选推荐时会参考这句话。你可以随时修改（最多 120 字 · 当前 {profile.length} / 120）。</p>
    </div>
    <button type="submit" className="pi-btn pi-btn-sm" disabled={locked||profile.length>120}>保存修改</button>
   </div>
   <textarea className="pi-profile-quote" maxLength={120} rows={3} aria-label="一句话说你关注什么" placeholder={PROFILE_EXAMPLE} value={profile} disabled={locked} onChange={e=>setProfile(e.target.value)}/>
  </form>
 </section>;
}

function ModelsPanel({settings,data,locked,request,onReload}){
 const [yds,setYds]=useState(null);
 const [editingCap,setEditingCap]=useState(false);
 const [capDraft,setCapDraft]=useState('');
 const [checking,setChecking]=useState(false);
 const [apiEditorMode,setApiEditorMode]=useState(null); // null | 'deepseek' | 'other'
 const [inlineProvider,setInlineProvider]=useState('deepseek');
 const [inlineKey,setInlineKey]=useState('');
 const [inlineModel,setInlineModel]=useState('');
 const [inlineBaseUrl,setInlineBaseUrl]=useState('');

 const csrf=data?.csrf;
 useEffect(()=>{
  let live=true;
  fetch('/api/youdianyisi/settings').then(r=>r.ok?r.json():null).then(o=>{
   if(live&&o){setYds(o);setCapDraft(String(o.daily_token_cap||300000))}
  }).catch(()=>{});
  return()=>{live=false};
 },[settings]);

 async function saveCap(e){
  e.preventDefault();
  const n=Number(String(capDraft).replace(/,/g,'').trim());
  if(!csrf||!Number.isInteger(n)||n<0||n>10000000)return;
  try{
   const r=await fetch('/api/youdianyisi/settings',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':csrf},body:JSON.stringify({daily_token_cap:n})});
   const o=await r.json();if(!r.ok)throw Error(o.error);
   setYds(o);setEditingCap(false);toast('已更新每日上限');
  }catch(err){toast(err.message)}
 }

 async function recheckChannels(){
  setChecking(true);
  try{await onReload()}finally{setChecking(false)}
 }

 async function saveInlineApiKey(e){
  e.preventDefault();
  if(!inlineKey.trim())return;
  if(inlineProvider==='deepseek'){
   const out=await request('/api/model-key',{provider:'deepseek',key:inlineKey});
   if(out){setInlineKey('')}
  }else{
   const baseUrl=API_SERVICES[inlineProvider]?.baseUrl||inlineBaseUrl;
   if(!baseUrl||!inlineModel.trim())return;
   const savedCfg=await request('/api/settings',{action:'api_model',service:inlineProvider,base_url:baseUrl,model:inlineModel.trim()});
   if(savedCfg){
    const out=await request('/api/model-key',{provider:'api',key:inlineKey});
    if(out){setInlineKey('')}
   }
  }
 }

 const codexCat=channelCatalog(settings,'codex');
 const agyCat=channelCatalog(settings,'antigravity');
 const codexAuth=settings?.manual_deep_models?.luna;
 const readiness=modelChannelReadiness(settings);
 const codexReady=readiness.codex;
 const codexNotInstalled=codexAuth?.status==='CLI_NOT_INSTALLED';

 const quota=settings?.gemini_quota;
 const agyReady=readiness.antigravity;
 const agyNotInstalled=quota?.message==='未安装 Antigravity。';
 const hasQuotaNums=quota?.five_hour_remaining!=null&&quota?.weekly_remaining!=null;

 const ds=settings?.model_keys?.deepseek||{set:false,last4:''};
 const apiKey=settings?.model_keys?.api||{set:false,last4:''};
 const apiCfg=settings?.api_model||{};
 const apiSet=Boolean(apiKey.set&&apiCfg.model);
 const anyApiSet=Boolean(ds.set||apiSet);
 const hasAnyChannel=Object.values(readiness).some(Boolean);

 const def=describeDefaultModel(settings);
 const stageModels=settings?.stage_models||{};
 const matrix=settings?.model_matrix;
 const apiLabel=apiCfg.model||matrix?.models?.find(x=>x.id==='api')?.label||'API 模型';
 const cell=(model,stage)=>{
  const candidates=matrix?.cells?.filter(c=>rowValue(c.model)===model&&c.stage===stage)||[];
  return candidates.find(c=>c.status==='VERIFIED')||candidates.find(c=>c.status==='IMPLEMENTED_UNVERIFIED')||candidates[0];
 };
 const usable=c=>c&&['VERIFIED','IMPLEMENTED_UNVERIFIED'].includes(c.status);

 const stageDisplay=id=>{
  if(id==='hydrogen')return agyCat.unconfirmed?'Gemini 4（Antigravity · 未确认）':'Gemini 4（Antigravity）';
  if(id==='luna')return codexCat.unconfirmed?'Luna 6（Codex · 未确认）':'Luna 6（Codex）';
  if(id==='sol61')return codexCat.unconfirmed?'Sol 6.2（Codex · 未确认）':'Sol 6.2（Codex）';
  if(id==='deepseek')return 'DeepSeek（API Key）';
  if(id==='api')return `${apiLabel}（API Key）`;
  return modelLabel(id,apiLabel);
 };

 const {usedModels,channels}=def;
 const codexUsed=channels.has('codex');
 const agyUsed=channels.has('antigravity');

 const selectableIds=[];
 if(agyReady||usedModels.has('hydrogen'))selectableIds.push('hydrogen');
 if(codexReady||usedModels.has('luna'))selectableIds.push('luna');
 if(codexReady||usedModels.has('sol61'))selectableIds.push('sol61');
 if(ds.set||usedModels.has('deepseek'))selectableIds.push('deepseek');
 if(apiSet||usedModels.has('api'))selectableIds.push('api');

 const rowChoices=row=>{
  const cur=row.key==='skeleton'?rowValue(settings?.skeleton_model):rowValue(stageModels[row.stages[0]]);
  const fromMatrix=MODEL_IDS.filter(id=>matrix?.models?.some(x=>rowValue(x.id)===id)&&row.stages.every(s=>usable(cell(id,s))));
  const merged=[...new Set([...fromMatrix,...selectableIds,...(cur?[cur]:[])])];
  return merged;
 };

 const codexModelText=codexCat.models.map(m=>m.label).join(' · ')+(codexCat.unconfirmed?'（未确认）':'');
 const channelGuide=noChannelGuide(settings);
 const lastUpdate=settings?.last_update;
 const diagModels=MODEL_IDS.flatMap(id=>{
  const model=matrix?.models?.find(x=>rowValue(x.id)===id);
  return model?[{...model,id}]:[];
 });

 const codexCard=<article key="codex" className={'pi-card'+(codexUsed&&codexReady?' is-selected':'')}>
     <div className="pi-card-row">
      <div className="pi-card-info">
       <div className="pi-card-head">
        <strong>Codex（GPT）</strong>
        <span className={'pi-badge'+(codexReady?'':' is-muted')}>{codexReady?'已登录':codexNotInstalled?'未安装或未登录':'未登录'}</span>
        {codexReady&&codexUsed&&<span className="pi-badge is-muted">环节使用中</span>}
       </div>
       <div className="pi-card-meta">
        {codexReady
         ?`使用你本机的 ChatGPT / Codex 订阅额度，无需额外填写 API Key · 可用模型：${codexModelText}`
         :'使用你自己的 ChatGPT / Codex 订阅额度，不额外计费。'}
       </div>
       {!codexReady&&<div className="pi-card-sub">{codexNotInstalled?'怎么配：如果你有 ChatGPT 订阅，可安装 Codex CLI 并登录后点右侧「重新检测」；没有也可以直接用 API Key。':'怎么配：在本机 Codex CLI 完成一次登录后，点右侧「重新检测」。'}</div>}
      </div>
      <div className="pi-card-side">
       {codexReady
        ?<span className="pi-card-side-note">已关联本机客户端</span>
        :<button type="button" className="pi-btn pi-btn-sm" disabled={checking} onClick={recheckChannels}>{checking?'检测中…':'重新检测'}</button>}
      </div>
     </div>
    </article>;

 const agyCard=<article key="agy" className={'pi-card'+(agyUsed&&agyReady?' is-selected':'')}>
     <div className="pi-card-row">
      <div className="pi-card-info">
       <div className="pi-card-head">
        <strong>Antigravity（Gemini）</strong>
        <span className={'pi-badge'+(agyReady?'':' is-muted')}>{agyReady?'已登录':agyNotInstalled?'未安装':'未登录'}</span>
        {agyReady&&agyUsed&&<span className="pi-badge">环节使用中</span>}
       </div>
       <div className="pi-card-meta">
        {agyReady
         ?<>使用你本机的 Google AI Pro 额度{hasQuotaNums&&<>（5 小时内剩 <strong>{quota.five_hour_remaining}%</strong> · 本周剩 <strong>{quota.weekly_remaining}%</strong>）</>}</>
         :(quota?.message&&quota.message!=='未安装 Antigravity。'&&quota.message!=='请先登录 Antigravity。'?quota.message:'使用你自己的 Google AI 订阅额度，无需另填 API Key。')}
       </div>
       {!agyReady&&<div className="pi-card-sub">{agyNotInstalled?'怎么配：如果你有 Google AI 订阅，可安装 Antigravity 客户端并登录后点右侧「重新检测」；没有也可以直接用 API Key。':'怎么配：在 Antigravity 客户端登录 Google 账号后，点右侧「重新检测」。'}</div>}
      </div>
      <div className="pi-card-side">
       {agyReady
        ?<span className="pi-card-side-accent">已关联本机客户端</span>
        :<button type="button" className="pi-btn pi-btn-sm" disabled={checking} onClick={recheckChannels}>{checking?'检测中…':'重新检测'}</button>}
      </div>
     </div>
    </article>;

 const apiCard=<article key="api" className={'pi-card'+(usedModels.has('deepseek')||usedModels.has('api')?' is-selected':'')}>
     {anyApiSet?<>
      <div className="pi-card-row">
       <div className="pi-card-info">
        <div className="pi-card-head">
         <strong>API Key</strong>
         {ds.set&&<span className="pi-badge">DeepSeek 已填</span>}
         {apiSet&&<span className="pi-badge">{apiCfg.model} 已填</span>}
        </div>
        <div className="pi-card-meta">
         按服务商 Token 计费，Key 仅保存在这台电脑 · DeepSeek：{ds.set?`已设置（末尾 ${ds.last4}）`:'未设置'} · 其他 API：{apiSet?`${API_SERVICES[apiCfg.service]?.label||'自定义'} / ${apiCfg.model}`:'未配置'}
        </div>
       </div>
       <div className="pi-card-side pi-actions">
        {ds.set&&<button type="button" className="pi-btn pi-btn-sm" disabled={locked} onClick={()=>request('/api/model-validate',{model:'deepseek'})}>检查可用</button>}
        <button type="button" className="pi-btn pi-btn-sm" disabled={locked} onClick={()=>setApiEditorMode(m=>m==='deepseek'?null:'deepseek')}>{ds.set?'更换':'填写 DeepSeek'}</button>
        <button type="button" className="pi-btn pi-btn-sm" disabled={locked} onClick={()=>setApiEditorMode(m=>m==='other'?null:'other')}>{apiSet?'管理其他 API':'添加其他 API'}</button>
       </div>
      </div>
      {apiEditorMode==='deepseek'&&<div className="pi-card-drawer"><ApiKeyGroup settings={settings} locked={locked} request={request}/></div>}
      {apiEditorMode==='other'&&<div className="pi-card-drawer"><ConfiguredApiModel settings={settings} locked={locked} request={request}/></div>}
     </>:<div className="pi-card-row" style={{alignItems:'flex-end'}}>
      <div className="pi-card-info" style={{flex:1}}>
       <div className="pi-card-head"><strong>API Key</strong>{channelGuide?.neitherInstalled&&<span className="pi-badge">推荐</span>}<span className="pi-badge is-muted">未填写</span></div>
       <div className="pi-card-meta">按服务商 Token 计费，Key 仅保存在你自己的电脑上。支持 DeepSeek、OpenAI、Gemini API 及兼容服务。</div>
       <form className="pi-inline-form" style={{marginTop:'8px'}} onSubmit={saveInlineApiKey}>
        <select className="pi-select" style={{minWidth:'140px',height:'34px'}} aria-label="选择 API 服务" value={inlineProvider} disabled={locked} onChange={e=>setInlineProvider(e.target.value)}>
         <option value="deepseek">DeepSeek</option>
         <option value="openai">OpenAI</option>
         <option value="gemini">Gemini API</option>
         <option value="other">其他兼容 API</option>
        </select>
        {inlineProvider!=='deepseek'&&<input className="pi-input" style={{maxWidth:'170px'}} aria-label="模型名" placeholder="模型名（如 gpt-4.1-mini）" value={inlineModel} disabled={locked} onChange={e=>setInlineModel(e.target.value)}/>}
        {inlineProvider==='other'&&<input className="pi-input" style={{maxWidth:'200px'}} type="url" aria-label="服务地址" placeholder="https://…/v1" value={inlineBaseUrl} disabled={locked} onChange={e=>setInlineBaseUrl(e.target.value)}/>}
        <input className="pi-input" type="password" autoComplete="off" aria-label="粘贴 API Key" placeholder="粘贴 API Key（仅存本机）" value={inlineKey} disabled={locked} onChange={e=>setInlineKey(e.target.value)}/>
        <button type="submit" className="pi-btn pi-btn-sm pi-btn-primary" disabled={locked||!inlineKey.trim()||(inlineProvider!=='deepseek'&&!inlineModel.trim())}>保存 Key</button>
       </form>
      </div>
     </div>}
    </article>;

 return <section id="settings-panel-models" role="tabpanel" aria-labelledby="settings-tab-models">
  <Heading eyebrow="设置 / 模型" title="模型通道与默认配置"/>

  <div className="pi-summary-bar">
   <div>
    <strong>{lastUpdate?`上次更新已用 ${lastUpdate.tokens.toLocaleString('en-US')} Token`:`今日已用 ${(yds?.spend_today||0).toLocaleString('en-US')} Token`}</strong>
    <small>
     每日上限：{yds?.daily_token_cap?`${yds.daily_token_cap.toLocaleString('en-US')} Token`:'未设（建议 300,000，可改）'} · {hasAnyChannel?'打开已有内容不消耗额度':'配置任意一种通道后即可开始生成分析'}
    </small>
    {editingCap&&<form className="pi-inline-form" style={{marginTop:'10px'}} onSubmit={saveCap}>
     <input className="pi-input" inputMode="numeric" aria-label="每日 Token 上限" value={capDraft} onChange={e=>setCapDraft(e.target.value)} style={{maxWidth:'180px'}}/>
     <button type="submit" className="pi-btn pi-btn-sm pi-btn-primary" disabled={!csrf}>保存上限</button>
     <button type="button" className="pi-btn pi-btn-sm" onClick={()=>setEditingCap(false)}>取消</button>
    </form>}
   </div>
   <div className="pi-actions">
    <button type="button" className="pi-btn pi-btn-sm" onClick={()=>setEditingCap(v=>!v)}>{yds?.daily_token_cap?'调整每日上限':'设置每日上限'}</button>
   </div>
  </div>

  <div>
   <div className="pi-section-title">
    <span>{hasAnyChannel?'你有哪几种模型通道':'选择并配置至少一种模型通道'}</span>
    <span>{hasAnyChannel?'各自独立计费或走本机订阅额度，互不自动回退':'各自独立计费，Key 仅保存在你自己的电脑上'}</span>
   </div>
   {channelGuide&&<p className="pi-manage-note" role="note" style={{margin:'0 0 10px'}}>{channelGuide.text}</p>}
   <div className="pi-channel-list">
    {channelGuide?.neitherInstalled?[apiCard,codexCard,agyCard]:[codexCard,agyCard,apiCard]}
   </div>
  </div>

  <div className={'pi-default-box'+(hasAnyChannel?'':' is-empty')}>
   <div>
    <strong>默认用哪个模型</strong>
    <small>{hasAnyChannel?def.description:NO_MODEL_CHANNEL}</small>
   </div>
   <select className="pi-select" aria-label="默认模型" disabled={locked||!hasAnyChannel||!selectableIds.length}
    value={def.choice}
    onChange={e=>{const val=e.target.value;if(val&&val!=='mix')request('/api/settings',defaultModelPayload(val))}}>
    {!def.choice&&<option value="">请先配置至少一种通道</option>}
    {def.mixed&&<option value="mix">各环节不同 · 见高级</option>}
    {selectableIds.map(id=><option key={id} value={id}>{stageDisplay(id)}</option>)}
   </select>
  </div>

  <details className="pi-disclosure">
   <summary className="pi-disclosure-head">
    <span>高级：按环节分别指定模型与可用性检查</span>
    <span className="pi-disclosure-arrow"/>
   </summary>
   <div className="pi-disclosure-body">
    <div>
     <div className="pi-section-title" style={{marginBottom:'6px'}}><span>按环节分别指定模型</span><span>不改时保持已有配置；各通道互不自动回退</span></div>
     <table className="pi-table">
      <thead><tr><th>环节</th><th>何时运行</th><th style={{width:'240px'}}>当前使用模型</th></tr></thead>
      <tbody>
       {STAGE_ROWS.map(row=>{
        const cur=row.key==='skeleton'?rowValue(settings?.skeleton_model):rowValue(stageModels[row.stages[0]]);
        const opts=rowChoices(row);
        return <tr key={row.key}>
         <td>
          <strong>{row.label}</strong><br/>
          <span className="pi-table-note">{row.note}</span>
          {row.key==='update'&&<div style={{marginTop:'4px'}}><YdsSettings csrf={csrf}/></div>}
         </td>
         <td>{row.when}</td>
         <td>
          <select className="pi-select" style={{width:'100%',height:'32px'}} aria-label={row.label+' 模型'} disabled={locked||!opts.length} value={opts.includes(cur)?cur:''}
           onChange={e=>{const id=e.target.value;request('/api/settings',row.key==='skeleton'?{action:'model',skeleton_model:id}:{action:'model',...Object.fromEntries(row.stages.map(s=>[s+'_model',id]))})}}>
           {!opts.includes(cur)&&<option value="" disabled>暂无可用模型</option>}
           {opts.map(id=><option key={id} value={id}>{stageDisplay(id)}</option>)}
          </select>
         </td>
        </tr>;
       })}
      </tbody>
     </table>
    </div>

    <div>
     <div className="pi-section-title" style={{marginBottom:'6px'}}><span>本机可用性检查</span><span>PDF/EPUB 文本与封面解析在本机完成，不消耗模型额度</span></div>
     {diagModels.length>0?<table className="pi-table">
      <thead><tr><th>模型</th>{COLS.map(c=><th key={c.key}>{c.label}</th>)}</tr></thead>
      <tbody>
       {diagModels.map(x=><tr key={x.id}>
        <td><strong>{modelLabel(x.id,x.label)}</strong></td>
        {COLS.map(col=>{
         const c=worstCell(col.stages.map(st=>cell(x.id,st)).filter(Boolean));
         const lbl=c?diagnosticStatusLabel(c.status):'不可用';
         const badgeCls=lbl==='可用'?'pi-badge':lbl==='未验证'?'pi-badge is-warn':'pi-badge is-danger';
         const reason=lbl==='不可用'&&c?.reason?humanMessage(c.reason):undefined;
         return <td key={col.key} title={reason}><span className={badgeCls}>{lbl}</span></td>;
        })}
       </tr>)}
      </tbody>
     </table>:<p className="pi-muted-note">配置至少一种通道后，此处会显示各环节的可用性状态。</p>}
    </div>
   </div>
  </details>
 </section>;
}

function DataPanel({settings,storage,loadingStorage,onLoadStorage,onSetStorage,csrf,running,busy,onChanged}){
 const [err,setErr]=useState(''),[notice,setNotice]=useState('');
 const [cleanPreviewOpen,setCleanPreviewOpen]=useState(false);
 const [cleanPreviews,setCleanPreviews]=useState({});
 const [selectedCats,setSelectedCats]=useState({});
 const [cleaning,setCleaning]=useState(false);
 const [singlePreview,setSinglePreview]=useState(null);
 const [exportPath,setExportPath]=useState(settings?.obsidian_export_path||'');
 const [exportPreview,setExportPreview]=useState(null),[exportBusy,setExportBusy]=useState(false),[exportErr,setExportErr]=useState(''),[exportNotice,setExportNotice]=useState('');

 useEffect(()=>{if(settings?.obsidian_export_path&&!exportPath)setExportPath(settings.obsidian_export_path)},[settings?.obsidian_export_path]);

 const rows=buildStorageRows(storage?.categories);
 const cleanableRows=rows.filter(r=>r.cleanable&&Number(r.cleanable_bytes??r.bytes)>0);
 const cleanableBytes=storage?.cleanable_bytes!=null?Number(storage.cleanable_bytes)||0:cleanableRows.reduce((s,r)=>s+(Number(r.cleanable_bytes??r.bytes)||0),0);
 const rules=storage?.rules||{};

 async function openCleanPreview(){
  if(!csrf||cleaning||running)return;
  setErr('');setNotice('');setCleaning(true);
  try{
   const cats=cleanableRows.map(r=>r.id);
   const results={};
   const checks={};
   for(const cat of cats){
    const r=await fetch('/api/storage/clean',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':csrf},body:JSON.stringify({category:cat,confirm:false})});
    const out=await r.json();
    if(r.ok){results[cat]=out;checks[cat]=Number(out.files||0)>0}
   }
   setCleanPreviews(results);
   setSelectedCats(checks);
   setCleanPreviewOpen(true);
  }catch(e){setErr(e.message)}finally{setCleaning(false)}
 }

 async function confirmBatchClean(){
  if(!csrf||cleaning||running)return;
  setErr('');setCleaning(true);
  try{
   let latestStorage=storage;
   let freed=0;
   for(const row of cleanableRows){
    if(!selectedCats[row.id])continue;
    const p=cleanPreviews[row.id];
    if(!p||!p.files)continue;
    const r=await fetch('/api/storage/clean',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':csrf},body:JSON.stringify({category:row.id,confirm:true,preview_id:p.preview_id})});
    const out=await r.json();
    if(!r.ok)throw Error(out.error||'清理失败');
    if(out.storage)latestStorage=out.storage;
    freed+=Number(p.bytes||0);
   }
   if(latestStorage)onSetStorage(latestStorage);
   setCleanPreviewOpen(false);
   const msg=`已完成清理，释放约 ${formatBytes(freed)}`;
   setNotice(msg);toast(msg);
   await onChanged?.();
  }catch(e){setErr(e.message)}finally{setCleaning(false)}
 }

 async function askSinglePreview(category){
  if(!csrf||cleaning||running)return;
  setErr('');setNotice('');setCleaning(true);
  try{
   const r=await fetch('/api/storage/clean',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':csrf},body:JSON.stringify({category,confirm:false})});
   const out=await r.json();if(!r.ok)throw Error(out.error||'预览失败');
   setSinglePreview(out);
  }catch(e){setErr(e.message)}finally{setCleaning(false)}
 }

 async function confirmSingleClean(category){
  if(!csrf||cleaning||running)return;
  setErr('');setCleaning(true);
  try{
   const r=await fetch('/api/storage/clean',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':csrf},body:JSON.stringify({category,confirm:true,preview_id:singlePreview?.preview_id})});
   const out=await r.json();if(!r.ok)throw Error(out.error||'清理失败');
   if(out.storage)onSetStorage(out.storage);
   setSinglePreview(null);setNotice(out.preview_text||'已完成清理');toast(out.preview_text||'已完成清理');
   await onChanged?.();
  }catch(e){setErr(e.message)}finally{setCleaning(false)}
 }

 async function toggleRule(key,value){
  if(!csrf||cleaning||running)return;
  setErr('');
  try{
   const r=await fetch('/api/settings',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':csrf},body:JSON.stringify({action:'storage_rules',[key]:value})});
   const out=await r.json();if(!r.ok)throw Error(out.error||'保存失败');
   onSetStorage(s=>s?{...s,rules:out.settings?.storage_rules||s.rules}:s);
   toast('已保存自动清理设置');
  }catch(e){setErr(e.message)}
 }

 async function configureDatabase(payload){
  setCleaning(true);setErr('');setNotice('');
  try{
   const r=await fetch('/api/storage/database',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':csrf},body:JSON.stringify(payload)});
   const out=await r.json();if(!r.ok)throw Error(out.error||'保存存储设置失败');
   onSetStorage(s=>({...s,...out}));
   await onChanged?.();
   await onLoadStorage(false);
   if(payload.action==='rebuild')setNotice('索引已重建。');
  }catch(e){setErr(e.message)}finally{setCleaning(false)}
 }

 const databaseState=storage?.storage_backend==='sqlite'?{
  current:'本地数据库 · 已同步',
  recovering:'本地数据库 · 正在恢复同步',
  missing:'本地数据库尚未建立，已改回读本地文件',
  stale:'有改动尚未同步，已改回读本地文件',
  unavailable:'本地数据库暂不可用，已改回读本地文件',
 }[storage.database_state]:'本地文件 · 正在读取';
 const databaseDisabled=!storage||!csrf||loadingStorage||cleaning||running||busy;

 const selectedPreviewBytes=cleanableRows.reduce((sum,row)=>{
  if(!selectedCats[row.id])return sum;
  const p=cleanPreviews[row.id];
  return sum+Number(p?.bytes ?? row.bytes ?? 0);
 },0);

 return <section id="settings-panel-data" role="tabpanel" aria-labelledby="settings-tab-data">
  <Heading eyebrow="设置 / 数据" title="本机占用与导出"/>
  {err&&<p className="settings-warning" role="alert">{err}</p>}
  {notice&&<p className="storage-result" role="status">{notice}</p>}

  {!cleanPreviewOpen?<div className="pi-summary-bar" style={{padding:'18px 20px'}}>
   <div>
    <strong style={{fontSize:'16px'}}>{storage?`本机共占用 ${formatBytes(storage.total_bytes)}（${storage.total_files.toLocaleString('en-US')} 个文件）`:loadingStorage?'正在统计本机占用…':'暂未读取本机占用'}</strong>
    <div className="pi-summary-sub">{cleanableBytes>0?<>其中约 <strong>{formatBytes(cleanableBytes)}</strong> 为可安全清理的中间文件（不删原文、转录与收藏）。</>:'当前没有可清理的旧文件（近期快照、100 MB 内图片缓存与 30 天内记录会自动保留）。'}</div>
   </div>
   <div className="pi-actions">
    <button type="button" className="pi-btn pi-btn-primary" disabled={!csrf||!storage||cleaning||running||cleanableBytes<=0||cleanableRows.length===0} onClick={openCleanPreview}>
     {cleaning?'正在计算…':'预览并清理'}
    </button>
   </div>
  </div>:<div className="pi-preview-box" role="region" aria-label="清理预览">
   <div className="pi-preview-head">
    <div>
     <strong style={{fontSize:'15px'}}>清理预览：预计释放约 {formatBytes(selectedPreviewBytes)}</strong>
     <div className="pi-summary-sub">以下项目可安全清理，不会删除原文、播客转录、读透记录、收藏与问题网络。</div>
    </div>
    <div className="pi-actions">
     <button type="button" className="pi-btn" disabled={cleaning} onClick={()=>setCleanPreviewOpen(false)}>取消</button>
     <button type="button" className="pi-btn pi-btn-primary" disabled={!csrf||cleaning||running||selectedPreviewBytes<=0} onClick={confirmBatchClean}>确认清理</button>
    </div>
   </div>
   <table className="pi-table pi-preview-table">
    <thead><tr><th>勾选</th><th>类别</th><th>清理说明</th><th className="num">涉及文件</th><th className="num">预计释放</th></tr></thead>
    <tbody>
     {cleanableRows.map(row=>{
      const p=cleanPreviews[row.id];
      const files=Number(p?.files??row.files??0);
      const bytes=Number(p?.bytes??row.bytes??0);
      return <tr key={row.id}>
       <td><input type="checkbox" aria-label={'选择清理 '+row.name} checked={Boolean(selectedCats[row.id])} disabled={files<=0} onChange={e=>setSelectedCats(prev=>({...prev,[row.id]:e.target.checked}))}/></td>
       <td><strong>{row.name}</strong></td>
       <td>{CLEANABLE_META[row.id]||row.description}</td>
       <td className="num">{files.toLocaleString('en-US')} 个</td>
       <td className="num">{formatBytes(bytes)}</td>
      </tr>;
     })}
    </tbody>
   </table>
  </div>}

  <section className="pi-card obsidian-export" aria-label="导出到 Obsidian">
   <div>
    <h3 className="pi-focus-h3">导出到 Obsidian</h3>
    <p className="pi-focus-desc">将已保存条目、读透笔记与问题网络单向导出为 Markdown 文件；不消耗模型额度，不覆盖你自己的笔记。</p>
    {isAgentTest()&&<small className="obsidian-test-note">当前为测试模式，仅可导出到当前工作树内的文件夹。</small>}
   </div>
   <div className="pi-inline-form">
    <input className="pi-input" type="text" aria-label="Obsidian 导出文件夹路径" placeholder="填写或粘贴 Obsidian 仓库子文件夹路径，例如：~/Documents/Obsidian/有点意思" value={exportPath} disabled={exportBusy||running} onChange={e=>{setExportPath(e.target.value);setExportPreview(null);setExportErr('')}}/>
    <button type="button" className="pi-btn" disabled={!csrf||running||exportBusy||!exportPath.trim()} onClick={async()=>{
     setExportErr('');setExportNotice('');setExportBusy(true);
     try{
      const r=await fetch('/api/obsidian/preview',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':csrf},body:JSON.stringify({path:exportPath})});
      const out=await r.json();if(!r.ok)throw Error(out.error||'预览失败');
      setExportPreview(out);
     }catch(e){setExportErr(e.message);setExportPreview(null)}finally{setExportBusy(false)}
    }}>预览改动</button>
    <button type="button" className="pi-btn pi-btn-primary" disabled={!csrf||running||exportBusy||!exportPath.trim()} onClick={async()=>{
     setExportErr('');setExportNotice('');setExportBusy(true);
     try{
      const r=await fetch('/api/obsidian/export',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':csrf},body:JSON.stringify({path:exportPath})});
      const out=await r.json();if(!r.ok)throw Error(out.error||'导出失败');
      const msg=obsidianExportResult(out);
      setExportPreview(null);setExportNotice(msg);toast(msg);
      await onChanged?.();
     }catch(e){setExportErr(e.message)}finally{setExportBusy(false)}
    }}>导出</button>
   </div>
   {exportErr&&<p className="settings-warning" role="alert">{exportErr}</p>}
   {exportNotice&&<p className="storage-result" role="status">{exportNotice}</p>}
   {exportPreview&&<div className="storage-preview" role="region" aria-label="Obsidian 导出预览">
    <p>{obsidianPreviewSummary(exportPreview)}</p>
    <div className="storage-preview-actions">
     <button type="button" className="pi-btn pi-btn-primary" disabled={!csrf||running||exportBusy} onClick={async()=>{
      setExportErr('');setExportBusy(true);
      try{
       const r=await fetch('/api/obsidian/export',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':csrf},body:JSON.stringify({path:exportPath})});
       const out=await r.json();if(!r.ok)throw Error(out.error||'导出失败');
       const msg=obsidianExportResult(out);
       setExportPreview(null);setExportNotice(msg);toast(msg);
       await onChanged?.();
      }catch(e){setExportErr(e.message)}finally{setExportBusy(false)}
     }}>确认导出</button>
     <button type="button" className="pi-btn" disabled={exportBusy} onClick={()=>setExportPreview(null)}>取消</button>
    </div>
   </div>}
  </section>

  <details className="pi-disclosure">
   <summary className="pi-disclosure-head">
    <span>高级：存储方式、自动清理规则与按类清理</span>
    <span className="pi-disclosure-arrow"/>
   </summary>
   <div className="pi-disclosure-body" style={{gap:'16px'}}>
    <div className="pi-data-db-row">
     <div><strong>资料库读取方式</strong> <span className="pi-badge" style={{marginLeft:'6px'}}>{databaseState}</span></div>
     <div className="pi-actions">
      <select className="pi-select" style={{minWidth:'140px',height:'30px',fontSize:'12px'}} aria-label="资料库读取方式" value={storage?.storage_backend||'json'} disabled={databaseDisabled} onChange={e=>configureDatabase({storage_backend:e.target.value})}>
       <option value="sqlite">本地数据库</option>
       <option value="json">本地文件</option>
      </select>
      <button type="button" className="pi-btn pi-btn-sm" disabled={databaseDisabled} onClick={()=>configureDatabase({action:'rebuild'})}>重建索引</button>
     </div>
    </div>

    <div>
     <div className="pi-section-title" style={{marginBottom:'6px'}}><span>自动清理规则</span><span>在每次更新后自动执行</span></div>
     <div className="pi-rules-grid">
      {STORAGE_RULES.map(rule=>{
       const needsConfirmation=rule.key==='auto_prune_library_text'&&!storage?.library_retention_confirmed;
       return <label key={rule.key} className="storage-toggle"><input type="checkbox" checked={rules[rule.key]===true} disabled={!storage||!csrf||cleaning||running||needsConfirmation} onChange={e=>toggleRule(rule.key,e.target.checked)}/><span>{rule.label}{needsConfirmation&&storage?'（首次确认清理后开启）':''}</span></label>;
      })}
     </div>
    </div>

    <div>
     <div className="pi-section-title" style={{marginBottom:'6px'}}>
      <span>按类占用明细（{storage?`共 ${formatBytes(storage.total_bytes)} · ${storage.total_files.toLocaleString('en-US')} 个文件`:'未读取'}）</span>
      <button type="button" className="pi-btn pi-btn-sm" disabled={loadingStorage||cleaning} onClick={()=>onLoadStorage(true)}>重新统计</button>
     </div>
     {rows.length>0&&<table className="pi-table" style={{fontSize:'12px'}}>
      <thead><tr><th>类别</th><th>说明</th><th className="num">文件数</th><th className="num">占用</th><th className="num">操作</th></tr></thead>
      <tbody>
       {rows.map(row=>{
        const active=singlePreview?.category===row.id;
        return <React.Fragment key={row.id}>
         <tr>
          <td><strong>{row.name}</strong></td>
          <td>{row.description}</td>
          <td className="num">{row.id==='library_text'?'—':row.files.toLocaleString('en-US')}</td>
          <td className="num">{row.id==='library_text'?'—':row.sizeLabel}</td>
          <td className="num">
           {row.cleanable
            ?<button type="button" className="pi-btn pi-btn-sm" disabled={!csrf||busy||cleaning||running} onClick={()=>active?setSinglePreview(null):askSinglePreview(row.id)}>{active?'收起':row.id==='model_runs'?'压缩':'清理'}</button>
            :<span className="pi-muted-note">保留</span>}
          </td>
         </tr>
         {active&&<tr>
          <td colSpan={5}>
           <div className="storage-preview" role="region" aria-label={row.name+' 清理预览'}>
            <p>{previewSummary(singlePreview)}</p>
            <div className="storage-preview-actions">
             {singlePreview.files>0&&<button type="button" className="pi-btn pi-btn-sm pi-btn-primary" disabled={!csrf||cleaning||running} onClick={()=>confirmSingleClean(row.id)}>确认清理</button>}
             <button type="button" className="pi-btn pi-btn-sm" disabled={cleaning} onClick={()=>setSinglePreview(null)}>取消</button>
            </div>
           </div>
          </td>
         </tr>}
        </React.Fragment>;
       })}
      </tbody>
     </table>}
    </div>
   </div>
  </details>
 </section>;
}

export default function Settings({data,settings,onReload,initialPanel=null}){
 const [panel,setPanel]=useState(()=>initialPanel||currentPanel());
 useEffect(()=>{if(initialPanel&&PANELS.some(([id])=>id===initialPanel))setPanel(initialPanel)},[initialPanel]);
 const [result,setResult]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 const [storage,setStorage]=useState(null),[loadingStorage,setLoadingStorage]=useState(false);
 const receipts=data?.refresh,locked=busy||!data?.csrf||!settings,running=receipts?.running;

 async function loadStorage(refresh=false){
  setLoadingStorage(true);
  try{
   const r=await fetch('/api/storage'+(refresh?'?refresh=1':''));
   if(r.ok){const out=await r.json();setStorage(out)}
  }catch{}finally{setLoadingStorage(false)}
 }
 useEffect(()=>{loadStorage(false)},[]);

 async function request(endpoint,body){
  if(!data?.csrf||!settings){setError('正在读取本地数据，请稍候再试');return}
  setBusy(true);setError('');setResult(null);
  try{
   const r=await fetch(endpoint,{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':data.csrf},body:JSON.stringify(body)});
   const out=await r.json();if(!r.ok)throw Error(out.error);
   setResult(out);await onReload();return out;
  }catch(e){setError(e.message)}finally{setBusy(false)}
 }

 function selectPanel(id){
  setPanel(id);setError('');setResult(null);
  const url=new URL(location.href);url.searchParams.set('pi_settings',id);url.searchParams.delete('pi_tab');
  history.replaceState(history.state,'',url);
  document.querySelector('.settings-page')?.scrollTo(0,0);
 }

 useEffect(()=>{if(result)toast((result.message||({SAVED:'已保存',REMOVED:'来源已归档'}[result.status]||'已完成'))+(result.title?' · '+result.title:''))},[result]);
 useEffect(()=>{
  const restore=()=>{setPanel(currentPanel())};
  window.addEventListener('popstate',restore);return()=>window.removeEventListener('popstate',restore);
 },[]);
 useEffect(()=>{
  const url=new URL(location.href);let changed=false;
  if(!url.searchParams.has('pi_settings')||!PANELS.some(([id])=>id===url.searchParams.get('pi_settings'))){url.searchParams.set('pi_settings',panel);changed=true}
  if(url.searchParams.has('pi_tab')){url.searchParams.delete('pi_tab');changed=true}
  if(changed)history.replaceState(history.state,'',url);
 },[]);

 const summaries=settingsColumnSummaries({settings,data,storage,formatBytes});

 return <div className="workspace-grid settings-workspace">
  <section className="collection-panel" aria-label="设置分栏">
   <header className="collection-heading">
    <small>本机工作区</small>
    <h1>设置</h1>
    <p>管理订阅来源、关注问题、模型通道与本机存储。</p>
   </header>
   <nav className="settings-menu pi-col-list" role="tablist" aria-orientation="vertical" aria-label="设置分区">
    {PANELS.map(([id,label],index)=>{
     const info=summaries[id];
     return <button className={'collection-card pi-col-item '+(panel===id?'is-selected':'')} key={id} id={'settings-tab-'+id} role="tab" tabIndex={panel===id?0:-1} aria-selected={panel===id} aria-controls={'settings-panel-'+id} onClick={()=>selectPanel(id)} onKeyDown={event=>{
      const next=event.key==='ArrowDown'?(index+1)%PANELS.length:event.key==='ArrowUp'?(index+PANELS.length-1)%PANELS.length:event.key==='Home'?0:event.key==='End'?PANELS.length-1:null;
      if(next===null)return;event.preventDefault();selectPanel(PANELS[next][0]);document.getElementById('settings-tab-'+PANELS[next][0])?.focus();
     }}>
      <span className="pi-col-item-head"><strong>{label}</strong>{info.warn&&<span className="pi-col-dot" title="需要处理"/>}</span>
      <p className={info.warn&&info.warnCount>0?'is-warn-text':''}>{info.summary}</p>
     </button>;
    })}
   </nav>
  </section>
  <CollectionDivider/>
  <div className="settings-page">
   <section className="settings-panel pi-reader-measure" aria-label="Settings">
    {error&&<p className="settings-notice" role="alert">{error}</p>}
    {panel==='sources'&&<SourcesPanel settings={settings} data={data} receipts={receipts} locked={locked} running={running} request={request} onReload={onReload}/>}
    {panel==='focus'&&<FocusPanel settings={settings} locked={locked} request={request}/>}
    {panel==='models'&&<ModelsPanel settings={settings} data={data} locked={locked} request={request} onReload={onReload}/>}
    {panel==='data'&&<DataPanel settings={settings} storage={storage} loadingStorage={loadingStorage} onLoadStorage={loadStorage} onSetStorage={setStorage} csrf={data?.csrf} running={running} busy={busy} onChanged={onReload}/>}
   </section>
  </div>
 </div>;
}
