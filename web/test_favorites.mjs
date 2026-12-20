import {test} from 'node:test';
import assert from 'node:assert/strict';
import {favoriteOrder,favoriteKindCounts,favoriteDayCounts} from './src/favorites.js';
import {groupSearchRows} from './src/library.js';
import {articleTriangle} from './src/net-favorite.js';
import {buildGraph,searchNet} from './src/net-model.js';

test('favorite records provide the nav count and list order, including empty state',()=>{
 const favorites={
  article:{item:'article',at:'2026-12-12T10:00:00+00:00'},
  chapter:{item:'chapter',at:'2026-12-12T11:00:00+00:00'},
  episode:{item:'episode',at:'2026-12-12T12:00:00+00:00'},
 };
 assert.equal(favoriteOrder({}).length,0);
 assert.equal(favoriteOrder(favorites).length,3);
 assert.deepEqual(favoriteOrder(favorites).map(r=>r.item),['episode','chapter','article']);
});

test('grouped search results keep favorites first and preserve within-group rank',()=>{
 const row=(item_key,score,favorite=false)=>({item_key,score,favorite});
 const grouped=groupSearchRows([row('a',90),row('b',30,true),row('d',50,true),row('c',80)]);
 assert.deepEqual(grouped.map(r=>r.item_key),['d','b','a','c']);
 const data={questions:[],materials:[],relations:[],articles:[
  {key:'a',title:'Match',mids:[]},{key:'b',title:'Match',mids:[]},{key:'c',title:'Match',mids:[]},
 ]};
 const result=searchNet(data,buildGraph(data),'Match',2,{c:true});
 assert.deepEqual(result.favorites.map(r=>r.id),['a:c']);
 assert.deepEqual(result.articles.map(r=>r.id),['a:a','a:b']);
 assert.equal(result.totals.articles,2);
});

test('gold triangle is larger in both themes and keeps the hover alpha',()=>{
 const base={fill:'#556168',radius:4.6,alpha:0.15};
 assert.deepEqual(articleTriangle(base),base);
 assert.deepEqual(articleTriangle({...base,favorite:true}),{fill:'#817500',radius:5.75,alpha:0.15});
 assert.deepEqual(articleTriangle({...base,favorite:true,dark:true,alpha:1}),{fill:'#f5dc45',radius:5.75,alpha:1});
});

test('favoriteKindCounts counts all, article, episode, and book from favorite records',()=>{
 assert.deepEqual(favoriteKindCounts({}),{all:0,article:0,episode:0,book:0});
 const favorites={
  a:{item:'a',kind:'article',at:'2026-12-12T10:00:00+00:00'},
  b:{item:'b',kind:'episode',at:'2026-12-12T11:00:00+00:00'},
  c:{item:'c',kind:'book',at:'2026-12-12T12:00:00+00:00'},
  d:{item:'d',kind:'article',at:'2026-12-11T12:00:00+00:00'},
 };
 assert.deepEqual(favoriteKindCounts(favorites),{all:4,article:2,episode:1,book:1});
 assert.deepEqual(favoriteKindCounts(Object.values(favorites)),{all:4,article:2,episode:1,book:1});
});

test('favoriteDayCounts buckets by favorited time in Paris time and ignores out-of-window days',()=>{
 const days=['2026-12-10','2026-12-11','2026-12-12'];
 // 2026-12-11T23:30:00Z is 2026-12-12 00:30 in Europe/Paris (UTC+1).
 const favorites={
  a:{item:'a',kind:'article',at:'2026-12-11T23:30:00+00:00'},
  b:{item:'b',kind:'episode',at:'2026-12-11T12:00:00+00:00'},
  c:{item:'c',kind:'book',at:'2026-12-12T15:00:00+00:00'},
  old:{item:'old',kind:'article',at:'2026-11-01T10:00:00+00:00'},
 };
 assert.deepEqual(favoriteDayCounts(favorites,days),[
  {day:'2026-12-10',article:0,episode:0,book:0},
  {day:'2026-12-11',article:0,episode:1,book:0},
  {day:'2026-12-12',article:1,episode:0,book:1},
 ]);
 assert.deepEqual(favoriteDayCounts({},days),[
  {day:'2026-12-10',article:0,episode:0,book:0},
  {day:'2026-12-11',article:0,episode:0,book:0},
  {day:'2026-12-12',article:0,episode:0,book:0},
 ]);
});
