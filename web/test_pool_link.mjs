// 12-19: hovering a pool dot links it to its source article triangle when that article is drawn.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {poolSourceNode} from './src/net-engine-v2.js';
const a={t:'a',x:1,y:2,o:{key:'K1'}},b={t:'a',x:3,y:4,o:{key:'K2',work_key:'W'}},q={t:'q',x:0,y:0,o:{key:'K1'}};
const view={nodes:[q,a,b]};
assert.equal(poolSourceNode(view,{o:{key:'K1'}}),a);
assert.equal(poolSourceNode(view,{o:{key:'W'}}),b);
assert.equal(poolSourceNode(view,{o:{key:'none'}}),null);
assert.equal(poolSourceNode({nodes:[{...a,x:null}]},{o:{key:'K1'}}),null);
const src=readFileSync(new URL('./src/net-engine-v2.js',import.meta.url),'utf8');
assert.match(src,/setLineDash\(\[4\*inv,3\*inv\]\);ctx\.beginPath\(\);ctx\.moveTo\(poolHot\.x,poolHot\.y\)/);
assert.match(src,/这篇还没挂进网，图上没有它/);
console.log('pool link ok');
