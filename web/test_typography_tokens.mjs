// Font sizes come only from the :root scale (docs/TYPOGRAPHY_STANDARD.md §2a); components never write raw px sizes.
import test from 'node:test';import assert from 'node:assert/strict';import fs from 'node:fs';
const read=f=>fs.readFileSync(new URL('./src/'+f,import.meta.url),'utf8');
const editorial=read('editorial-workspace.css'),root=editorial.slice(0,editorial.indexOf('\n}\n',editorial.indexOf(':root {'))+3);
const components=[editorial.slice(root.length),read('reader-components.css')];
test('no raw pixel font size outside the root scale',()=>{
 for(const css of components){const raw=css.match(/font-size:\s*[0-9.]+px|font:\s*(?:\d{3}\s+)?[0-9.]+px/g)||[];assert.deepEqual(raw,[])}
});
test('every size token used is defined once in the scale',()=>{
 const defined=new Set([...root.matchAll(/--fs-(\d+):/g)].map(m=>m[1]));
 for(const css of components)for(const m of css.matchAll(/var\(--fs-(\d+)\)/g))assert.ok(defined.has(m[1]),'--fs-'+m[1]+' is not in the scale');
});
test('no raw line height outside the root scale (0 for glyph boxes is allowed)',()=>{
 for(const css of components){const raw=(css.match(/line-height:\s*[0-9.]+(?:px)?\s*[;}!]|font:[^;{}]*\/\s*[0-9.]+(?:px)?\s/g)||[]).filter(x=>!/line-height:\s*0\s*[;}!]/.test(x));assert.deepEqual(raw,[])}
 const defined=new Set([...root.matchAll(/--(lh-\d+|leading-[a-z]+):/g)].map(m=>m[1]));
 for(const css of components)for(const m of css.matchAll(/var\(--(lh-\d+|leading-[a-z]+)\)/g))assert.ok(defined.has(m[1]),m[1]+' is not in the scale');
});
