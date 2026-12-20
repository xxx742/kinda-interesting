/* Generic Markdown AST/HTML verification only. This is NOT Obsidian GUI QA. */
const fs=require('fs'),path=require('path'),assert=require('assert');
const {marked}=require(process.env.MARKED_MODULE||'marked');
const root=path.resolve(process.argv[2]);let files=0,frameworks=0,analyses=0,sources=0;
for(const kind of ['Framework','Analysis','Source']){
 for(const name of fs.readdirSync(path.join(root,'Library',kind),{recursive:true}).filter(n=>n.endsWith('.md'))){
  const raw=fs.readFileSync(path.join(root,'Library',kind,name),'utf8');
  const body=raw.slice(raw.indexOf('\n---\n')+5),tokens=marked.lexer(body),html=marked.parser(tokens);
  assert(tokens.some(t=>t.type==='heading'&&t.depth===1));assert(!/<script\b|<iframe\b|<img\b/i.test(html));
  assert(!/href=["'](?:javascript|file|obsidian):/i.test(html));
  if(kind==='Framework'){
   assert(tokens.some(t=>t.type==='table'));assert(html.includes('<strong>'));
   assert(body.includes('Related Frameworks'));assert(!body.includes('Argument Reconstruction'));frameworks++;
  }else if(kind==='Analysis'){
   assert(body.includes('AI 推断与关键假设'));assert(!body.includes('## 决策维度'));analyses++;
  }else{assert(body.includes('## 原始正文'));assert(!body.includes('SHA256'));sources++;}
  files++;
 }
}
console.log(JSON.stringify({status:'PASS',renderer:'marked generic Markdown; Obsidian GUI PENDING',files,frameworks,analyses,sources}));
