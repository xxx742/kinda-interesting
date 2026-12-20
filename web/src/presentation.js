// The library and the net share one presentation queue. Observe a pending revision only
// near the viewport. A completed request with no image is a valid result, not a retry.
import {useEffect,useRef} from 'react';
export function observePresentation(el,key,revision){
 if(!el||!key)return;
 let active=true;
 const observer=new IntersectionObserver(rows=>{
  if(!active||!rows.some(r=>r.isIntersecting))return;
  active=false;observer.disconnect();
  window.dispatchEvent(new CustomEvent('presentation-needed',{detail:{key,revision}}));
 },{rootMargin:'100px'});
 observer.observe(el);
 return ()=>{active=false;observer.disconnect()};
}
export function usePresentationSlot(pending){
 const slot=useRef(null),key=pending?.key,revision=pending?.revision;
 useEffect(()=>observePresentation(slot.current,key,revision),[key,revision]);
 return slot;
}
export function pendingPresentation(item){
 return item?._presentation_pending?{key:item._key,revision:item._revision}:null;
}
