// 有点意思 v2 · 网: one client-side cache of GET /api/youdianyisi/net2 (stored files only, no model). The 网 page, the Reader 速览 strip and the
// Deep Dive tags all read it, so it is fetched once per brief refresh (reloadKey) and never again while the app stays open.
import {useState,useEffect} from 'react';
let cache={key:undefined,promise:null,value:null};
export function loadNet2(reloadKey=''){
 if(cache.promise&&cache.key===reloadKey)return cache.promise;
 const entry={key:reloadKey,value:null,promise:null};
 entry.promise=fetch('/api/youdianyisi/net2').then(async r=>{const o=await r.json();if(!r.ok)throw Error(o.error||'读取失败');entry.value=o;return o}).catch(e=>{if(cache===entry)cache={key:undefined,promise:null,value:null};throw e});
 cache=entry;return entry.promise;
}
export const cachedNet2=(reloadKey='')=>cache.key===reloadKey?cache.value:null;
export function resetNet2Cache(){cache={key:undefined,promise:null,value:null}}
// enabled=false does not fetch (the Reader only needs it once an item is open)
export function useNet2(enabled=true,reloadKey=''){
 const [state,set]=useState(()=>({data:cachedNet2(reloadKey),error:''}));
 useEffect(()=>{
  if(!enabled)return;let live=true;
  const hit=cachedNet2(reloadKey);if(hit){set(s=>s.data===hit?s:{data:hit,error:''});return}
  loadNet2(reloadKey).then(d=>live&&set({data:d,error:''})).catch(e=>live&&set({data:null,error:e.message}));
  return()=>{live=false};
 },[enabled,reloadKey]);
 return state;
}

// The latest net2 already fetched (any reloadKey), or null; lets deep components such as the 原文 side note read it without fetching.
export const latestNet2=()=>cache.value;

// The most recent update run (new questions for the 今天新 halo, question counts per run day for the 网 growth chart): the `latest` field of
// GET /api/youdianyisi/today-band (stored attach records only, no model). Cached per reloadKey like net2; null while loading, when the server
// predates the field, or on error (the figures then simply draw no halo / no chart).
let lastRun={key:undefined,promise:null,value:null};
export function loadLatestRun(reloadKey=''){
 if(lastRun.promise&&lastRun.key===reloadKey)return lastRun.promise;
 const entry={key:reloadKey,value:null,promise:null};
 entry.promise=fetch('/api/youdianyisi/today-band').then(async r=>{const o=await r.json();if(!r.ok)throw Error(o.error||'读取失败');entry.value=o.latest?{...o.latest,new_points:o.day===o.latest.day&&o.counts?Number(o.counts.new_points):null}:null;return entry.value}).catch(()=>{entry.value=null;return null});
 lastRun=entry;return entry.promise;
}
export function useLatestRun(reloadKey=''){
 const [v,set]=useState(()=>lastRun.key===reloadKey?lastRun.value:null);
 useEffect(()=>{let live=true;loadLatestRun(reloadKey).then(x=>live&&set(x));return()=>{live=false}},[reloadKey]);
 return v;
}

// 12-11 W1 (在问题里看一篇): the 速览 and the one-sentence reason of every source in the net, GET /api/youdianyisi/net-reads (stored records only, no model).
// Separate from net2 on purpose: the library view carries no screening reason, and this keeps every library row and the net2 payload as small as they were.
// Cached per reloadKey like net2. null while loading or on error: the expanded card then shows only its buttons (never "no 速览", which would be a claim).
let reads={key:undefined,promise:null,value:null};
export function loadNetReads(reloadKey=''){
 if(reads.promise&&reads.key===reloadKey)return reads.promise;
 const entry={key:reloadKey,value:null,promise:null};
 entry.promise=fetch('/api/youdianyisi/net-reads').then(async r=>{const o=await r.json();if(!r.ok)throw Error(o.error||'读取失败');entry.value=o.reads||{};return entry.value}).catch(()=>{if(reads===entry)reads={key:undefined,promise:null,value:null};return null});
 reads=entry;return entry.promise;
}
export function useNetReads(enabled=true,reloadKey=''){
 const [v,set]=useState(()=>reads.key===reloadKey?reads.value:null);
 useEffect(()=>{if(!enabled)return;let live=true;loadNetReads(reloadKey).then(x=>live&&set(x));return()=>{live=false}},[enabled,reloadKey]);
 return v;
}
