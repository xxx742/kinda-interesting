"""Offline Deep Reader v2 contract checks; all content is SYNTHETIC. No model call."""
import copy,hashlib,unittest
import deep_reader_v2 as d
import source_locations as sl
from thinking_objective import prepare

TEXT='TEST_ONLY synthetic: AI forecast 10000 units; humans forecast 1000. Actual sales were 11200. The team stocked 8000 after review.'
def atom(text,status='AI-INFERRED',refs=()):return {'text':text,'support_status':status,'evidence':[{'span_id':s} for s in refs]}
NONE_FRAMEWORK={'status':'NONE','origin':'NONE','name':'','decision_question':'','author_already_has':'','ai_adds':'','novelty_delta':'','dimensions':[],'relations':[],'choices':{'a':'','b':'','choose_a_when':'','choose_b_when':''},'signals':[],'different_domain':{'domain':'','application_hypothesis':'','causal_mapping':'','breaks_when':''},'boundary':'TEST_ONLY no transferable increment'}

class DeepReaderV2Test(unittest.TestCase):
 def setUp(self):
  self.item={'schema_version':'1.0','id':'synthetic','_key':'Test:synthetic','kind':'article','title':'TEST_ONLY','source':{'system':'Test','name':'TEST_ONLY','record_id':'TEST_ONLY','url':'https://example.com','published_at':None,'captured_at':'2026-10-29T00:00:00Z'},'content':{'text':TEXT,'sha256':hashlib.sha256(TEXT.encode()).hexdigest()},'evidence':[{'id':'p1','kind':'text','locator':{'start':0,'end':len(TEXT)}}]}
  self.mapping=d.source(self.item)[1]
 def wire(self,mode='SOURCE_LED'):
  steps=[{'id':f'step{n}','parts':[atom('TEST_ONLY step')],'assumptions':[],'depends_on':[f'step{n-1}'] if n>1 else []} for n in (1,2,3)]
  synthesis={'headline':'TEST_ONLY credibility comes from process control','body':[atom('TEST_ONLY forecast numbers','SOURCE-SUPPORTED',['S1'])],'evidence_reach':{'establishes':[atom('TEST_ONLY one closer forecast','SOURCE-SUPPORTED',['S1'])],'does_not_establish':['TEST_ONLY general reliability']}}
  if mode=='QUESTION_LED':synthesis['answer']={'verdict':'TEST_ONLY closer in one case','confidence':'MEDIUM','what_would_change':'TEST_ONLY repeated cases'}
  return {'text':'TEST_ONLY','core_question':'TEST_ONLY question','synthesis':synthesis,'adequacy':'SUFFICIENT','source_thesis':'TEST_ONLY thesis','source_thesis_parts':[atom('TEST_ONLY thesis','SOURCE-SUPPORTED',['S1'])],'observations':[],'steps':steps,'key_assumptions':[atom('TEST_ONLY sales not capped','UNVERIFIED')],'competing_explanations':[{'parts':[atom('TEST_ONLY luck')],'different_prediction':'TEST_ONLY','evidence_needed':'TEST_ONLY','judgment':'TEST_ONLY'}],'reversal_conditions':[atom('TEST_ONLY stockouts')],'evidence_audit':{'supporting':[atom('TEST_ONLY error 10.7% = |10000-11200|/11200','AI-CALCULATED',['S1'])],'missing_or_contrary':[atom('TEST_ONLY no repeated cases','UNVERIFIED')],'evidence_needed':['TEST_ONLY more cases']},'theory_links':[{'name':'TEST_ONLY loss function','attribution':'AI_INTRODUCED','relevance':'TEST_ONLY','limits':'TEST_ONLY'}],'next_questions':['TEST_ONLY'],'continuation':{'verdict':'WORTH_DEEPER','reason':'TEST_ONLY'},'research_followup':{'verdict':'INVESTIGATE_EXTERNALLY','reason':'TEST_ONLY'},'lenses':[{'name':'TEST_ONLY layered authority','question':'TEST_ONLY','dimensions':[{'id':'d1','name':'strategy','meaning':'TEST_ONLY'},{'id':'d2','name':'execution','meaning':'TEST_ONLY'}],'relations':[{'from_dimension':'d1','to_dimension':'d2','mechanism':'TEST_ONLY'}],'applies_within':'TEST_ONLY this case','evidence':[{'span_id':'S1'}]}],'transferable_framework':copy.deepcopy(NONE_FRAMEWORK),'boundary':'TEST_ONLY single source'}
 def test_valid_source_and_question_modes_resolve_exact_locators(self):
  for mode in d.MODES:
   r=d.validate(self.wire(mode),self.item,self.mapping,mode)
   ref=r['synthesis']['body'][0]['evidence'][0]
   self.assertEqual(ref['id'],'p1');self.assertIn(ref['quote'],TEXT);self.assertEqual(ref['source_locator']['source_revision'],sl.revision(self.item))
 def test_schema_requires_answer_only_in_question_mode(self):
  self.assertNotIn('answer',d.schema(self.mapping,'SOURCE_LED')['properties']['synthesis']['properties'])
  w=self.wire('QUESTION_LED');w['synthesis']['answer']['verdict']=' '
  with self.assertRaises(ValueError):d.validate(w,self.item,self.mapping,'QUESTION_LED')
 def test_evidence_discipline(self):
  for change in [lambda w:w['evidence_audit']['supporting'][0].update(evidence=[]),
                 lambda w:w['synthesis']['body'][0].update(evidence=[]),
                 lambda w:w['lenses'][0].update(evidence=[]),
                 lambda w:w['synthesis']['body'][0]['evidence'][0].update(span_id='S99'),
                 lambda w:w['lenses'][0]['relations'][0].update(to_dimension='d9')]:
   w=self.wire();change(w)
   with self.assertRaises(ValueError):d.validate(w,self.item,self.mapping,'SOURCE_LED')
 def test_weak_source_must_abstain_and_cannot_be_worth_deeper(self):
  w=self.wire();w.update(adequacy='INSUFFICIENT',steps=[],competing_explanations=[],reversal_conditions=[])
  with self.assertRaises(ValueError):d.validate(w,self.item,self.mapping,'SOURCE_LED')
  w['continuation']['verdict']='NOT_WORTH';d.validate(w,self.item,self.mapping,'SOURCE_LED')
 def test_framework_candidate_must_separate_author_structure_from_ai_addition(self):
  w=self.wire();f=w['transferable_framework']
  f.update(status='PROPOSED',origin='AI_ADAPTED',name='TEST_ONLY gate',decision_question='TEST_ONLY',author_already_has='',ai_adds='TEST_ONLY rule',novelty_delta='TEST_ONLY',dimensions=[{'name':'spread','diagnostic_question':'?','why_choice_changes':'TEST_ONLY'},{'name':'reversibility','diagnostic_question':'?','why_choice_changes':'TEST_ONLY'}],relations=[{'from_dimension':'spread','to_dimension':'reversibility','mechanism':'TEST_ONLY','assumptions':'TEST_ONLY'}],choices={'a':'auto','b':'human','choose_a_when':'x','choose_b_when':'y'},signals=[{'observe':'o','supports':'s','refutes':'r'}],different_domain={'domain':'clinic','application_hypothesis':'h','causal_mapping':'m','breaks_when':'b'},boundary='TEST_ONLY')
  with self.assertRaises(ValueError):d.validate(w,self.item,self.mapping,'SOURCE_LED')
  f['author_already_has']='TEST_ONLY layering';d.validate(w,self.item,self.mapping,'SOURCE_LED')
  w2=self.wire();w2['transferable_framework']['dimensions']=[{'name':'x','diagnostic_question':'?','why_choice_changes':'?'}]
  with self.assertRaises(ValueError):d.validate(w2,self.item,self.mapping,'SOURCE_LED')
 def test_record_binding_and_m_b_evidence_index(self):
  w=self.wire('QUESTION_LED');r=d.validate(w,self.item,self.mapping,'QUESTION_LED')
  task=prepare('decision_focus',{'decision_question':'TEST_ONLY question'})
  record={**r,'wire_payload':w,'mode':'QUESTION_LED','guidance_revision':d.GUIDANCE_REVISION,'method_version':d.VERSION,'source_revision':sl.revision(self.item),'source_mapping_sha256':self.mapping['mapping_sha256'],'source_key':self.item['_key'],'research_question':d.research_question(task,{'text':'TEST_ONLY question','rf_version':'rf-v0.2','question_id':'Q1'})}
  d.validate_record(record,self.item)
  self.assertEqual(record['research_question']['origin'],'RF_SUGGESTED')
  rows=d.evidence_index(record)
  self.assertTrue(rows and all(x['provenance']=='AI_PROPOSED' and x['user_confirmed'] is False and x['evidence_locator']['paragraph_id']=='p1' for x in rows))
  self.assertIn('AI-CALCULATED',{x['support_status'] for x in rows});self.assertIn('SOURCE_LENS',{x['support_status'] for x in rows})
  tampered={**record,'text':'changed'}
  with self.assertRaises(ValueError):d.validate_record(tampered,self.item)
  self.assertEqual(d.research_question(task)['origin'],'USER_ENTERED')
  self.assertEqual(d.lens_framework(record,0)['origin_type'],'SOURCE_DERIVED')
 def test_cache_identity_differs_by_mode_and_question(self):
  cfg={'provider':'codex-cli','model':'gpt-5.6-luna','effort':'medium'}
  ids={d.prepare(self.item,cfg,t)['identity'] for t in [prepare('open_discovery'),prepare('decision_focus',{'decision_question':'A'}),prepare('decision_focus',{'decision_question':'B'})]}
  self.assertEqual(len(ids),3)

 def test_normalize_drops_only_undeclared_lens_edges_with_disclosure(self):
  w=self.wire();w['lenses'][0]['relations'].append({'from_dimension':'d1','to_dimension':'outcome','mechanism':'TEST_ONLY'})
  with self.assertRaises(ValueError):d.validate(w,self.item,self.mapping,'SOURCE_LED')
  fixed,notes=d.normalize(w)
  self.assertEqual(len(notes),1);self.assertEqual(notes[0]['removed_relation']['to_dimension'],'outcome');self.assertEqual(len(fixed['lenses'][0]['relations']),1)
  self.assertEqual(len(w['lenses'][0]['relations']),2)
  d.validate(fixed,self.item,self.mapping,'SOURCE_LED')

 def test_r22_separates_source_and_question_followup_and_keeps_old_records_valid(self):
  w=self.wire();w.update(adequacy='INSUFFICIENT',steps=[],competing_explanations=[],reversal_conditions=[])
  w['continuation']['verdict']='SUFFICIENT_HERE';w['research_followup']['verdict']='INVESTIGATE_EXTERNALLY'
  d.validate(w,self.item,self.mapping,'SOURCE_LED')
  old=self.wire();old.pop('research_followup')
  with self.assertRaises(ValueError):d.validate(old,self.item,self.mapping,'SOURCE_LED')
  d.validate(old,self.item,self.mapping,'SOURCE_LED','2.1')
  self.assertNotIn('research_followup',d.schema(self.mapping,'SOURCE_LED','2.1')['properties'])

if __name__=='__main__':unittest.main()
