// Reader navigation decisions. Pure functions over URL search strings and plain state; no DOM, fetch or storage.

// Versioned reference the current Reader selection was opened from. It never outlives that selection.
export const REFERENCE_KEYS=['pi_item','pi_node','pi_source_revision','pi_node_version'];
export function hasReference(search){return new URLSearchParams(search).has('pi_item')}
export function withoutReference(search){const p=new URLSearchParams(search);for(const k of REFERENCE_KEYS)p.delete(k);const s=p.toString();return s?'?'+s:''}

// Reference node the selection itself stands for; null when only the source item identifies it.
// A Saved analysis is never a reference target, so its node never matches a pi_node.
export function selectionNode(selection){return selection?.frameworkId?'saved:'+selection.frameworkId:selection?.savedId?'analysis:'+selection.savedId:null}

// hold: an inbound reference is still resolving, or failed and is shown as an explicit alert.
// Only then may the URL keep a reference while nothing is selected.
export function reconcileReference(search,selection,hold){
 const p=new URLSearchParams(search),item=p.get('pi_item');
 if(item===null)return {search,hold:false};
 const node=selectionNode(selection);
 if(selection&&item===selection.key&&(node===null||node===p.get('pi_node')))return {search,hold:false};
 if(!selection&&hold)return {search,hold:true};
 return {search:withoutReference(search),hold:false};
}

// A direct reference or Settings route on load wins over the previous session's view.
export function shouldRestoreSession(search){const p=new URLSearchParams(search);return !p.has('pi_item')&&!p.has('pi_settings')}

export function autoSelectAllowed({loaded,nav,hasSelection,activeBook,readerClosed,search}){
 return !!loaded&&nav!=='Settings'&&nav!=='Questions'&&!hasSelection&&!activeBook&&!readerClosed&&!hasReference(search);
}

// First entry of the visible collection; null when the collection is empty or a query owns the list.
export function autoSelectTarget({nav,collection,libraryCollection,briefCollection='picks',query='',picks=[],recent=[],frameworks=[],saved=[],bookMaps=[],matches=[]}){
 if(nav==='Daily Brief'){
  if(briefCollection==='recent')return recent[0]?{kind:'item',value:recent[0]}:null;
  return picks[0]?{kind:'item',value:picks[0].item}:null;
 }
 if(nav==='My Insights'){
  if(collection==='frameworks')return frameworks[0]?{kind:'framework',value:frameworks[0]}:null;
  if(collection==='saved')return saved[0]?{kind:'saved',value:saved[0]}:null;
  return null;
 }
 if(nav!=='All Articles'||query.trim())return null;
 if(libraryCollection==='books')return bookMaps[0]?{kind:'book',value:bookMaps[0].edition_sha256}:null;
 return matches[0]?{kind:'item',value:matches[0]}:null;
}

// 12-11 (user): the Reader never passes through the empty state or a full-panel loading text. While the next item's data is on its way
// (pendingRead) or the list is about to auto-select its first entry (awaitingSelect), the previous Reader stays visible, dimmed and inert.
// A read error is not held: it must show.
export function holdReader({pendingRead,awaitingSelect,hasPrevious,failed}){return !failed&&!!hasPrevious&&!!(pendingRead||awaitingSelect)}
