import unittest,json,tempfile,copy,sys,subprocess
from pathlib import Path
from memoswitch.adapters import codex_rollout,chatgpt_export,claude_export,normalize
from memoswitch.core import archive
from memoswitch.cli import attach,handoff
from memoswitch import wiki
class WorkflowTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);(self.root/'incoming').mkdir();self.cfg=self.root/'config.json';self.cfg.write_text(json.dumps({'output':'archive','allowed_roots':['incoming']}));self.source=self.root/'source.json';self.rows=[{'id':'sample-session','source':'example-product','title':'Synthetic example','coverage':'partial','messages':[{'id':'u','role':'user','text':'Please keep the full original input.','assets':[{'id':'f','kind':'file','name':'brief.txt'}]},{'id':'a','role':'assistant','text':'Here is a synthetic response.'}]}];self.write();self.out=self.root/'archive'
 def tearDown(self):self.tmp.cleanup()
 def write(self):self.source.write_text(json.dumps(self.rows),encoding='utf-8')
 def ingest(self):return archive.ingest(self.cfg,self.source)
 def response(self):
  wiki.plan(self.out);job=next((self.out/'wiki/jobs').glob('*.json'));j=json.loads(job.read_text());return {'job_id':j['job_id'],'source_sha256':j['source_sha256'],'read_message_ids':['u','a'],'summary_markdown':'# Synthetic reviewed material\nUser requested preservation of the original input.','tags':['example'],'evidence':[{'message_id':'u','quote':'full original input'}]}
 def test_codex_public_only_never_exports_reasoning_or_heartbeat(self):
  p=self.root/'rollout.jsonl';items=[{'type':'session_meta','payload':{'id':'demo'}},{'type':'response_item','payload':{'type':'message','role':'assistant','phase':'analysis','content':[{'type':'output_text','text':'PRIVATE_INTERNAL_SENTINEL'}]}},{'type':'response_item','payload':{'type':'message','id':'u','role':'user','content':[{'type':'input_text','text':'public'}]}},{'type':'response_item','payload':{'type':'message','role':'assistant','phase':'final_answer','content':[{'type':'output_text','text':'<heartbeat>skip</heartbeat>'}]}}];p.write_text('\n'.join(json.dumps(x) for x in items));rows=codex_rollout(p);self.assertEqual(len(rows[0]['messages']),1);self.assertNotIn('PRIVATE_INTERNAL_SENTINEL',json.dumps(rows))
 def test_chatgpt_alternative_nodes_preserved(self):
  value=[{'id':'demo','mapping':{k:{'message':{'id':k,'author':{'role':'assistant'},'content':{'content_type':'text','parts':[k]}},'parent':'parent','children':[]} for k in ['branch-a','branch-b']}}];r=chatgpt_export(value);self.assertEqual(len(r[0]['messages']),2);self.assertEqual(r[0]['messages'][0]['branch']['parent'],'parent')
 def test_claude_text_and_missing_attachment_reference(self):
  r=claude_export([{'uuid':'demo','chat_messages':[{'uuid':'u','sender':'human','text':'Long text','attachments':[{'file_name':'brief.txt'}]}]}]);self.assertEqual(r[0]['messages'][0]['text'],'Long text');self.assertIsNone(r[0]['messages'][0]['assets'][0]['local_path'])
 def test_unknown_export_schema_refuses_silent_success(self):
  with self.assertRaises(ValueError):claude_export([{'messages':[]}])
  with self.assertRaises(ValueError):chatgpt_export([{'messages':[]}])
 def test_manual_attach_is_versioned_and_identity_not_assumed(self):
  self.ingest();p=self.root/'download.txt';p.write_text('synthetic original');r=attach(self.cfg,'example-product','sample-session','u','f',p);self.assertFalse(r['identity_verified']);self.assertTrue(p.exists());self.assertEqual(archive.report(self.out)['saved_references'],1);entry=next(iter(archive.load_manifest(self.out)['sessions'].values()));self.assertEqual(len(entry['versions']),2)
 def test_handoff_html_escapes_untrusted_labels(self):
  self.rows[0]['messages'][0]['assets'][0]['name']='<script>alert(1)</script>';self.write();self.ingest();p=self.root/'tasks.html';handoff(self.out,p);self.assertNotIn('<script>',p.read_text(encoding='utf-8'));self.assertIn('&lt;script&gt;',p.read_text(encoding='utf-8'))
 def test_wiki_draft_then_explicit_review(self):
  self.ingest();response=self.response();r=wiki.import_draft(self.out,response);self.assertEqual(r['status'],'draft');self.assertFalse((self.out/'wiki/index.md').exists());self.assertFalse(wiki.review(self.out,r['revision'],'accepted','Synthetic review, not user data')['memory_activated']);self.assertTrue((self.out/'wiki/index.md').exists())
 def test_batch_import_preserves_success_and_replans_tampered_draft(self):
  self.ingest()
  response=self.response()
  result=wiki.import_batch(self.out,[dict(response,read_message_ids=['u']),response])
  self.assertEqual([item['index'] for item in result['saved']],[1])
  self.assertEqual([item['index'] for item in result['rejected']],[0])
  self.assertEqual(wiki.plan(self.out,pending_only=True)['reused'],1)
  self.assertEqual(wiki.plan(self.out,pending_only=True)['jobs'],0)
  next((self.out/'wiki/drafts').rglob('*.md')).write_text('tampered')
  self.assertEqual(wiki.plan(self.out,pending_only=True)['jobs'],1)
 def test_wiki_missing_message_or_bad_quote_rejected(self):
  self.ingest();r=self.response();r['read_message_ids']=['u']
  with self.assertRaises(ValueError):wiki.import_draft(self.out,r)
  r=self.response();r['evidence'][0]['quote']='invented'
  with self.assertRaises(ValueError):wiki.import_draft(self.out,r)
 def test_tampered_draft_or_changed_source_cannot_be_accepted(self):
  self.ingest();r=wiki.import_draft(self.out,self.response());page=next((self.out/'wiki/drafts').rglob('*.md'));page.write_text('tampered')
  with self.assertRaises(ValueError):wiki.review(self.out,r['revision'],'accepted','Synthetic review')
 def test_new_source_requires_new_compilation(self):
  self.ingest();r=wiki.import_draft(self.out,self.response());self.rows[0]['messages'][0]['text']+=' User correction.';self.write();self.ingest()
  with self.assertRaises(ValueError):wiki.review(self.out,r['revision'],'accepted','Synthetic review')
if __name__=='__main__':unittest.main()
