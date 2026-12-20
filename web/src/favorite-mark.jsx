import React from 'react';

export function FavoriteIcon(){
 return <svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor"
  strokeWidth="1.3" strokeLinejoin="round" aria-hidden="true">
  <path d="M8 1.8l1.9 3.9 4.3.6-3.1 3 .7 4.3L8 11.6l-3.8 2 .7-4.3-3.1-3 4.3-.6z"/>
 </svg>;
}

export default function FavoriteMark({favorite}){
 if(!favorite)return null;
 const label=favorite.agent_test?'已收藏 · 测试记录':'已收藏';
 return <span className="favorite-mark" role="img" aria-label={label} title={label}><FavoriteIcon/></span>;
}
