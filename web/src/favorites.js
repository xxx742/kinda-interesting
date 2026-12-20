import {parisDay} from './viz-data.js';

export const NO_FAVORITES = Object.freeze({});

export function favoriteOrder(favorites) {
 return Object.values(favorites).sort((a,b)=>b.at.localeCompare(a.at)||a.item.localeCompare(b.item));
}

export function favoriteKindCounts(favorites) {
 const rows=Array.isArray(favorites)?favorites:Object.values(favorites||NO_FAVORITES);
 const counts={all:0,article:0,episode:0,book:0};
 for(const r of rows){
  counts.all++;
  if(r?.kind==='article'||r?.kind==='episode'||r?.kind==='book')counts[r.kind]++;
 }
 return counts;
}

/** Day -> {article,episode,book} counts for the given local days, from each favorite record's `at` timestamp. */
export function favoriteDayCounts(favorites,days) {
 const rows=Array.isArray(favorites)?favorites:Object.values(favorites||NO_FAVORITES);
 const idx=new Map(days.map(d=>[d,{article:0,episode:0,book:0}]));
 for(const r of rows){
  const c=idx.get(parisDay(r?.at));
  if(c&&(r.kind==='article'||r.kind==='episode'||r.kind==='book'))c[r.kind]++;
 }
 return days.map(d=>({day:d,...idx.get(d)}));
}
