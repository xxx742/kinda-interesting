import React,{useState,useEffect} from 'react';
import './youdianyisi.css';
import {quoteLabel,pickLine,hasPoints,capValue,interestingPoints} from './youdianyisi.js';
import {episodeNetCopy} from './net-model.js';
// 有点意思: the 今日 band lives in today-band.jsx; cards under 为何推荐 (one line), in the Reader 速览 (section), and the settings block.
// Every GET here reads stored files; nothing on this page calls a model.
export async function getJSON(url){const r=await fetch(url);const o=await r.json();if(!r.ok)throw Error(o.error||'读取失败');return o}
export function useJSON(url,deps=[]){
 const [state,set]=useState({data:null,error:''});
 useEffect(()=>{let live=true;if(!url){set({data:null,error:''});return}getJSON(url).then(d=>live&&set({data:d,error:''})).catch(e=>live&&set({data:null,error:e.message}));return()=>{live=false}},[url,...deps]);
 return state;
}
const KIND_TAG={'新机制':'新机制','思维方式':'思维方式','反直觉条件':'反直觉条件','点子':'点子'};
export const AiTag=({children='AI 解读'})=><span className="yds-ai" title="AI 的解读，不是作者原话，也不是你的判断">{children}</span>;

// Daily Brief pick card: one quiet line under 为何推荐; the whole card already opens the Reader.
export function PickLine({card}){
 const t=pickLine(card);
 if(!hasPoints(card)||!t)return null;
 return <span className="yds-pickline"><b>有意思在哪</b>{t}</span>;
}

// Reader 速览: the visible points of this source.
export function InterestSection({itemKey,reloadKey,kind,transcribed=true}){
 const [tick,setTick]=useState(0);
 const {data}=useJSON(itemKey?'/api/youdianyisi/cards?key='+encodeURIComponent(itemKey):null,[reloadKey,tick]);
 const running=data?.dutou?.state==='RUNNING';
 // 读透 → 网: while an episode's points are being made, re-read the stored files now and then (GET only; nothing here calls a model).
 useEffect(()=>{if(!running)return;const t=setTimeout(()=>setTick(n=>n+1),6000);return()=>clearTimeout(t)},[running,tick]);
 const card=data?.card,points=interestingPoints(card?.points);
 if(!points.length){
  const line=kind==='episode'&&data?episodeNetCopy(transcribed,data.dutou):null;
  return line?<p className="nstrip-line" aria-label="这一集还没进网"><b>这一集还没进网</b> · {line}</p>:null;
 }
 return <section className="yds-reader" aria-label="有意思在哪">
  <h3 data-toc-label="有意思在哪" data-reading-section="有意思在哪">有意思在哪 <AiTag/>{card.origin==='RESEARCH_IMPORT'&&<span className="yds-import">研究导入</span>}</h3>
  <ul>{points.map(p=><li key={p.sid}>
   <div className="yds-card-meta"><span className="yds-kind">{KIND_TAG[p.kind]||p.kind}</span></div>
   <p className="yds-point">{p.this_source}</p>
   {((p.who||[]).length>0||p.exchange)&&<p className="yds-who">{[(p.who||[]).join(' · '),p.exchange].filter(Boolean).join(' — ')}</p>}
   <p className="yds-basis"><b>凭什么</b>{p.basis}</p>
   <blockquote className="yds-quote"><small>{quoteLabel(kind)}</small>{p.quote}</blockquote>
  </li>)}</ul>
 </section>;
}

function useYdsSettings(csrf){
 const [v,setV]=useState(null),[err,setErr]=useState(''),[cap,setCap]=useState('');
 const load=()=>getJSON('/api/youdianyisi/settings').then(o=>{setV(o);setCap(String(o.daily_token_cap))}).catch(e=>setErr(e.message));
 useEffect(()=>{load()},[]);
 async function save(body){
  setErr('');
  try{const r=await fetch('/api/youdianyisi/settings',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-CSRF':csrf},body:JSON.stringify(body)});const o=await r.json();if(!r.ok)throw Error(o.error);setV(o);setCap(String(o.daily_token_cap))}
  catch(e){setErr(e.message)}
 }
 return {v,err,cap,setCap,save};
}

// 设置 · 模型 · Update row (12-11): switch for 有意思在哪 + 挂接 (both flags together).
export function YdsSettings({csrf,showCap=false}){
 const {v,err,cap,setCap,save}=useYdsSettings(csrf);
 if(!v)return <div className="yds-settings" aria-label="有意思在哪">{err?<p role="alert">{err}</p>:<p role="status">正在读取…</p>}</div>;
 const n=capValue(cap),dirty=n!==null&&n!==v.daily_token_cap,both=v.cards_enabled&&v.attach_enabled;
 return <div className="yds-settings" aria-label="有意思在哪">
  <label className="yds-toggle"><input type="checkbox" checked={both} disabled={!csrf} onChange={e=>save({cards_enabled:e.target.checked,attach_enabled:e.target.checked})}/> 生成“有意思在哪”并挂到网上</label>
  {showCap&&<><div className="yds-cap"><label>每日 Token 上限 <input inputMode="numeric" aria-label="每日 Token 上限" value={cap} onChange={e=>setCap(e.target.value)}/></label><button disabled={!csrf||!dirty} onClick={()=>save({daily_token_cap:n})}>保存</button></div>
  <p className="yds-spend">今天已用 {v.spend_today.toLocaleString('en-US')} Token。</p></>}
  {err&&<p className="settings-notice" role="alert">{err}</p>}
 </div>;
}

// 设置 · 模型 · 用量与上限: daily Token cap and today's spend (read only, from the ledger).
export function YdsTokenCap({csrf}){
 const {v,err,cap,setCap,save}=useYdsSettings(csrf);
 if(!v)return <div className="yds-settings" aria-label="每日 Token 上限">{err?<p role="alert">{err}</p>:<p role="status">正在读取…</p>}</div>;
 const n=capValue(cap),dirty=n!==null&&n!==v.daily_token_cap;
 return <div className="yds-settings" aria-label="每日 Token 上限">
  <div className="settings-row">
   <div className="settings-row-info">
    <strong>每日 Token 上限</strong>
    <small>今天已用 {v.spend_today.toLocaleString('en-US')} Token。</small>
   </div>
   <div className="settings-row-control">
    <input inputMode="numeric" aria-label="每日 Token 上限" value={cap} onChange={e=>setCap(e.target.value)}/>
    <button type="button" disabled={!csrf||!dirty} onClick={()=>save({daily_token_cap:n})}>保存</button>
   </div>
  </div>
  {err&&<p className="settings-notice" role="alert">{err}</p>}
 </div>;
}
