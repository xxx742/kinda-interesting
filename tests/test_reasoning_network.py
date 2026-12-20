"""Synthetic source-neutral endpoint and semantic gate regressions."""
import copy,json,unittest
import test_framework_knowledge as fixtures
from test_book_intake import epub
from book_intake import parse
from framework_knowledge import catalog,endpoint,relation_id,project,VERSION,digest
from source_locations import revision,catalog as spans

class ReasoningTest(fixtures.KnowledgeTests):
 def test_book_article_podcast_evidence_interface(self):
  _,books=parse(epub());book=books[0];book.update(_key='book:'+book['id'],_revision=revision(book),_analyses=[])
  nodes=catalog([book],[]);n=next(iter(nodes.values()));self.assertEqual(n['kind'],'BOOK_CHAPTER');self.assertFalse(n['user_confirmed']);self.assertTrue(spans(book))
  for kind in ['article','episode','book']:
   i=copy.deepcopy(book);i['kind']=kind;self.assertTrue(spans(i));self.assertNotEqual(revision(i),revision(book)) if kind!='book' else None
  edge=copy.deepcopy(self.edge);edge.update(id=relation_id(n['id'],self.a['id'],'DEEPENS'),a=endpoint(n),b=endpoint(self.a));e=book['evidence'][0];l=e['locator'];edge['evidence']=[{'node_id':n['id'],'source_revision':n['source_revision'],'content_sha256':book['content']['sha256'],'paragraph_id':e['id'],'start':l['start'],'end':l['end'],'quote':book['content']['text'][l['start']:l['end']]},edge['evidence'][0]]
  (self.root/'framework-relations/book.json').write_text(json.dumps({'schema_version':VERSION,'relationships':[edge]}));v=project([book],self.saved,self.root);self.assertTrue(v['relationships'][0]['binding_valid'])
  changed=copy.deepcopy(book);changed['book']['edition_sha256']='changed';changed['_revision']=revision(changed);v=project([changed],self.saved,self.root);self.assertFalse(v['relationships'][0]['binding_valid'])
 def test_ambiguous_and_rejected_cannot_recommend(self):
  for status in ['AMBIGUOUS_EVIDENCE','REJECTED']:
   self.edge['semantic_status']=status;self.quality_review();v=self.run_view();self.assertTrue(v['diagnostics']);self.assertNotIn('quality',v['relationships'][0]);self.assertTrue(v['relationships'][0]['binding_valid'])
 def test_offline_fixture_cannot_claim_independent_review_or_adoption(self):
  self.edge.update(demonstration='OFFLINE_INSPECTED_V1',adoption_state='ADOPTED',independent_review='PENDING');v=self.run_view();self.assertTrue(v['diagnostics']);self.assertFalse(v['relationships'])
if __name__=='__main__':unittest.main()
