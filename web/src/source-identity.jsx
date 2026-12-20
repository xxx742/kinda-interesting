import React,{useState} from 'react';
import {sourceLabel,publishedDay} from './library.js';

// One footprint for known, missing and failed identities; raw source data is untouched.
export function SourceMark({url,label,artwork=false}){
 const [failed,setFailed]=useState(null);
 return <span className={'source-mark'+(artwork?' source-mark-artwork':'')}>
  {url&&failed!==url?<img src={url} alt={label+' 标识'} referrerPolicy="no-referrer" onError={()=>setFailed(url)}/>:<span role="img" aria-label={label+' 标识暂不可用'}>{label?.trim().slice(0,1)||'文'}</span>}
 </span>;
}
export default function SourceIdentity({item,metadata=true}){
 const label=sourceLabel(item);
 if(item.kind==='book')return <span className="source-identity"><SourceMark label={label}/><span className="source-name">{label}<span className="source-meta"> · {item.book?.format==='pdf'?'PDF':'EPUB'}</span></span></span>;
 return <span className="source-identity"><SourceMark url={item._channel_logo||(item.kind==='episode'?item._podcast_artwork:null)} label={label}/><span className="source-name">{label}{metadata&&<span className="source-meta"> · {publishedDay(item.source.published_at)||'日期未提供'} · {item.kind==='book'?'EPUB':item.kind==='episode'?'Podcast':item.source?.system==='ArticleRSS'?'文章 RSS':'微信'}</span>}</span></span>;
}
