import React from 'react';
import './viz.css';
// 有点意思 v2 · shared visual layer (batch A). The eight shared glyphs, the three tag kinds and the two card kinds from the
// approved prototype (frame v1). Pure presentation: every shape is drawn from data passed in, nothing here fetches or calls a model.
// Colour = layer: accent = net, dd = 读透 · 论证, warm = 读透 · 解法 / 方法 (see viz.css).

/** Logo 点: 'dot' = variant C (口 is a filled ink-green circle, current); 'ring' = variant E. Change this one constant to swap. */
export const LOGO_MARK='dot';
const STROKES=['M46 6 L46 38','M47 19 L78 26','M17 82 L9 95','M38 84 L35 96','M60 84 L64 96','M80 82 L90 94'];
export function Dian({mark=LOGO_MARK}){
 return <svg className="vz-dian" viewBox="0 0 100 100" role="img" aria-label="点"><g className="st">{STROKES.map(d=><path key={d} d={d}/>)}</g>
  {mark==='ring'?<circle cx="47" cy="59" r="14.5" className="ring"/>:<circle cx="47" cy="59" r="17" className="dot"/>}</svg>;
}

// ---- tags ----
/** status = thin outline (AI 解读 / 已核验依据 / 原文 / 机器转录); `ai` tints it green. */
export const StatusTag=({children,ai=false})=><span className={'vz-tag vz-tag-status'+(ai?' is-ai':'')}>{children}</span>;
/** position = pale-green fill (挂在「…」 / 在池里); `pool` greys it. */
export const PositionTag=({children,pool=false})=><span className={'vz-tag vz-tag-position'+(pool?' is-pool':'')}>{children}</span>;
/** type = unboxed bold (新机制 / 反直觉条件 / 思维方式). */
export const TypeTag=({children})=><span className="vz-tag vz-tag-type">{children}</span>;

// ---- cards ----
/** Document block: soft panel, left column label + status, right column content. rows = [{label,status,children}]. */
export function DocBlock({title,tag,rows=[],children}){
 return <section className="vz-doc">{(title||tag)&&<header>{title&&<h3>{title}</h3>}{tag}</header>}
  {rows.map((r,i)=><div className="vz-doc-row" key={i}><div className="vz-doc-label">{r.label}{r.status&&<small>{r.status}</small>}</div><div className="vz-doc-value">{r.children}</div></div>)}{children}</section>;
}
/** List row: no border, hover tint; pass className / onClick as for a button. */
export const ListRow=({className='',...p})=><button className={'vz-row '+className} {...p}/>;

// ---- glyph 1 + 2 · points: filled = in the net, hollow = in the pool ----
export const PointDot=({inNet=true})=><i className={'vz-point '+(inNet?'is-in':'is-pool')} aria-hidden="true"/>;
export const PointDots=({inNet=0,pool=0,waiting=0,label})=><span className="vz-points" role="img" aria-label={label||(inNet+' 个在网里，'+pool+' 个在池里'+(waiting?'，'+waiting+' 个等着挂进网':''))}>{Array.from({length:inNet},(_,i)=><PointDot key={'a'+i}/>)}{Array.from({length:pool},(_,i)=><PointDot key={'b'+i} inNet={false}/>)}{Array.from({length:waiting},(_,i)=><i key={'c'+i} className="vz-point is-wait" aria-hidden="true"/>)}</span>;

// ---- glyph 3 + 4 · question circle (core = filled, established = hollow; size = material count) and today-new halo ----
export const questionRadius=total=>5+4.6*Math.sqrt(Math.max(0,total||0)); // same size law as the 网 canvas
/** SVG <g> at (cx,cy): drop it inside any <svg>. `isNew` adds the dashed halo. */
export function QuestionCircle({cx,cy,total=1,status='established',isNew=false,r}){
 const rr=r??questionRadius(total);
 return <g>{isNew&&<NewHalo cx={cx} cy={cy} r={rr+5}/>}<circle cx={cx} cy={cy} r={rr} className={status==='core'?'vz-q-core':'vz-q-est'}/></g>;
}
export const NewHalo=({cx,cy,r,style})=><circle cx={cx} cy={cy} r={r} className="vz-halo" style={style}/>;

// ---- glyph 5 · count squares: items = [{kind:'a'|'b'|'c',n}] (a = solid, b = tinted, c = hollow) ----
export const CountSquares=({items=[],label})=><span className="vz-counts" role="img" aria-label={label}>{items.flatMap((it,i)=>Array.from({length:it.n||0},(_,j)=><i key={i+'-'+j} className={'vz-count is-'+it.kind}/>))}</span>;

// ---- glyph 6 · position track: total cells, marks = {cellIndex: 'net'|'dd'|'sol'} ----
export function PositionTrack({total,marks={},width=300,height=10,gap=.6,label,stretch=false}){
 const n=Math.max(1,total),cw=width/n,cells=[];
 for(let i=0;i<n;i++)cells.push(<rect key={i} className={marks[i]||'c'} x={+(i*cw).toFixed(2)} y="0" width={+Math.max(cw-gap,.8).toFixed(2)} height={height}/>);
 return <svg className="vz-track" viewBox={`0 0 ${width} ${height}`} width={width} height={height} preserveAspectRatio={stretch?'none':undefined} role="img" aria-label={label||('共 '+n+' 段')}>{cells}</svg>;
}

// ---- glyph 7 · evidence bar: wraps source paragraphs the open interpretation relies on ----
export const EvidenceBar=({children,className='',...p})=><div className={'vz-evidence '+className} {...p}>{children}</div>;

// ---- glyph 8 · minimap: blocks = [{at,len,kind,x?,w?}] in 0..1 of the whole text (x/w = a lane of the bar, default the full width); viewport = {at,len}; onJump(fraction) ----
export function Minimap({blocks=[],viewport=null,height=240,width=22,onJump,label='全文缩略'}){
 const y=f=>+(f*height).toFixed(1);
 return <svg className="vz-minimap" viewBox={`0 0 ${width} ${height}`} width={width} height={height} role="img" aria-label={label}
  onClick={onJump?e=>{const b=e.currentTarget.getBoundingClientRect();onJump(Math.min(1,Math.max(0,(e.clientY-b.top)/b.height)))}:undefined}>
  <rect className="c" x="0" y="0" width={width} height={height}/>
  {blocks.map((b,i)=><rect key={i} className={b.kind||'net'} x={b.x??0} y={y(b.at)} width={b.w??width} height={Math.max(2,y(b.len||0))}/>)}
  {viewport&&<rect className="vp" x="-1" y={y(viewport.at)} width={width+2} height={Math.max(4,y(viewport.len))}/>}</svg>;
}
