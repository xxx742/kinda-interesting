import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {installAgentMode, HEADER} from './src/agent-mode.js';

const reader = readFileSync(new URL('./src/main.jsx', import.meta.url), 'utf8');
const lists = readFileSync(new URL('./src/viz-lists.jsx', import.meta.url), 'utf8');

test('速览 offers inline confirmation, optional note and both undo entrances', () => {
 assert.match(reader, /<InterestFeedback[^\n]+retraction=\{retracted\?<span className="retract-reader-mark">[^\n]+撤销退回<\/button><\/span>:<RetractSource/);
 assert.match(reader, /从精选与推荐中移除，这篇的点从网上拿掉，可撤销/);
 const input = reader.match(/<input[^>]+placeholder="为什么退回（可不填）"[^>]+>/)?.[0];
 assert.ok(input);
 assert.doesNotMatch(input, /\brequired\b/);
 assert.match(reader, /onRetract\(note\)/);
 assert.match(reader, /undo:\(\)=>changeRetraction\(key,'undo','',out.undo\)/);
 assert.match(reader, />撤销退回<\/button>/);
});

test('visible recommendations and card mounts follow the retraction state', () => {
 assert.match(reader, /focusRows\(focusBrief\)\.filter\(row=>!retractedKeys\.has\(row.item_key\)\)/);
 assert.match(reader, /\.filter\(p=>p.item&&!retractedKeys\.has\(p.item_key\)\)/);
 assert.match(reader, /interest=\{!retracted&&<PointsDoc/);
 assert.match(reader, /retracted_sources\|\|\[\],retractionTick/);
 assert.match(lists, /retracted&&<small[^>]+>已退回/);
 assert.match(lists, /!retracted&&<PointsLine/);
});

test('the existing test-mode fetch marks retraction reads and writes', async () => {
 const calls = [];
 const data = new Map();
 const win = {
  location:{href:'http://127.0.0.1:4437/?pi_agent_test=1',origin:'http://127.0.0.1:4437'},
  localStorage:{setItem:(k,v)=>data.set(k,v),getItem:k=>data.get(k)},
  history:{replaceState(){}}, Request, Headers,
  fetch:async (url, init)=>calls.push({url, init}),
 };
 assert.equal(installAgentMode(win), true);
 const route = reader.match(/fetch\('(\/api\/youdianyisi\/retract)'/)?.[1];
 assert.ok(route);
 await win.fetch(route, {method:'POST'});
 await win.fetch('/api/youdianyisi/net2');
 assert.deepEqual(calls.map(c=>new Headers(c.init.headers).get(HEADER)), ['1','1']);
});
