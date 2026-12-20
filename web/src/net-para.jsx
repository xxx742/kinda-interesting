import React from 'react';
import {latestNet2} from './net-store.js';
import {paragraphMarks,noteText} from './net-locate.js';
// W3 #10: one 原文 paragraph. If the quote of one of this source's net answers / points sits in it, the paragraph is tinted,
// the quote gets its own background and a side note says which question it is an instance of. Otherwise it is the plain paragraph.
// render(text) draws a piece of text (the Reader's own search highlight); nothing here fetches or calls a model.
const cache=new WeakMap();
function marksFor(d,item){
 if(!d||!item)return null;let m=cache.get(item);
 if(!m||m.d!==d){m={d,marks:paragraphMarks(d,item)};cache.set(item,m)}return m.marks;
}
export default function NetParagraph({item,id,text,render}){
 const marks=marksFor(latestNet2(),item)?.get(id);
 if(!marks)return <p id={'original-'+id}>{render(text)}</p>;
 const term=marks.map(x=>x.term).find(Boolean),at=term?text.indexOf(term):-1;
 return <p id={'original-'+id} className="net-para" data-net-mark={marks.map(x=>x.mid).join(' ')}>
  {at>=0?<>{render(text.slice(0,at))}<span className="net-quote">{render(term)}</span>{render(text.slice(at+term.length))}</>:render(text)}
  <small className="net-para-note" role="note">{noteText(marks)}</small></p>;
}
