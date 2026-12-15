import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from memoswitch import capture, context, sources, wiki
from memoswitch.recover import Desk


def page(turn, messages, more=False):
    return dict(thread=dict(kind="chatgpt",id="thread"),page=dict(order="newest_first",hasMore=more),
                turns=[dict(id=turn,startedAt=17,items=messages)])


class Migration(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.d=Desk(self.base/"desk")

    def test_priority(self):
        candidates=[dict(id='ordinary'),dict(id='long',messages=[dict(text='x'*810)]),
                    dict(id='asset',summary='附件 demo.html'),dict(id='star',starred=True),
                    dict(id='ordinary'),dict(id='photo',messages=[dict(role='user',text='[图片]')])]
        order=capture.queue(candidates)
        self.assertEqual([x['priority'] for x in order],[0,1,1,2,4])
        self.assertIn('代码',capture.signals('~~~python\nprint(1)\n~~~')[0])

    def test_native_pages(self):
        import base64, struct, zlib
        def chunk(tag, body):
            return struct.pack('>I',len(body))+tag+body+struct.pack('>I',zlib.crc32(tag+body))
        pixel = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR',struct.pack('>IIBBBBB',1,1,8,2,0,0,0))
                 + chunk(b'IDAT',zlib.compress(bytes(4))) + chunk(b'IEND',b''))
        a=page('late',[dict(id='a',type='agentMessage',text='<html>test</html>'),
                       dict(id='b',type='agentMessage',text='secret',phase='analysis')],True)
        b=page('early',[dict(id='c',type='userMessage',content=[dict(type='text',text='hello'),
                            dict(type='image',url='data:image/png;base64,'+base64.b64encode(pixel).decode())])])
        a['attachments']=[dict(name='extra.png',path='never-open')]
        self.d.ingest(json.dumps([a,b]).encode(),'page.json','read-thread')
        s=self.d.snapshot()[0]
        self.assertEqual([m['role'] for m in s['messages']],['user','assistant','unbound'])
        self.assertEqual(s['messages'][0]['turn_start'],17)
        self.assertEqual(s['messages'][0]['items'][0]['size'],len(pixel))
        self.assertEqual(s['messages'][1]['items'][0]['kind'],'HTML')
        self.assertEqual(s['messages'][2]['items'][0]['size'],0)
        self.assertEqual(s['coverage'],'visible messages only')
        self.assertTrue(capture.pages_to_threads([a])[0]['warnings'])

    def test_collision(self):
        a=page('a',[dict(id='a',type='agentMessage',text='[file](sandbox:/f/page.html)')])
        a['attachments']=[dict(name='page.html',path='unused')]
        out=io.BytesIO()
        with zipfile.ZipFile(out,'w') as z:
            z.writestr('threads.json',json.dumps([a]))
            z.writestr('assets/page.html','<html></html>')
        self.d.ingest(out.getvalue(),'sample.zip','read-thread')
        m=self.d.snapshot()[0]['messages']
        self.assertEqual(m[0]['items'][0]['state'],'待补回')
        self.assertEqual(m[1]['items'][0]['state'],'待核验')

    def test_records_and_wiki(self):
        fixtures={'douyin':[dict(action='观看',title='film',time='2026-01-01')],
                  'meituan':[dict(action='购买',item='tea')],
                  'claude-code':[dict(sessionId='local',message=dict(role='assistant',content='hello'))],
                  'deepseek':[dict(mapping={'node':dict(message=dict(author='assistant',
                              fragments=[dict(type='RESPONSE',content='sample'),dict(type='THINK',content='excluded')]))})]}
        for src,records in fixtures.items():
            self.d.ingest(json.dumps(records).encode(),'test.json','records-'+src)
        self.d.ingest(b'my draft','profile.md','records-profile')
        sessions=self.d.snapshot()
        self.assertEqual(len(sessions),5)
        s=next(x for x in sessions if x['source']=='deepseek')
        self.assertEqual(s['messages'][0]['text'],'sample')
        def export():
            return zipfile.ZipFile(io.BytesIO(self.d.bundle([s['id']],True)))
        with export() as z:
            names=[x for x in z.namelist() if x.startswith('Wiki/jobs')]
            self.assertEqual(len(names),1)
            j=json.loads(z.read(names[0]))
            self.assertNotIn('已审阅 Wiki',z.read('Wiki/0001.md').decode())
        response=dict(job_id=j['job_id'],source_sha256=j['source_sha256'],read_message_ids=j['message_ids'],
                      summary_markdown='Verified result',tags=['demo'],
                      evidence=[dict(message_id=j['message_ids'][0],quote='sample')])
        draft=wiki.import_draft(self.d.root,response)
        wiki.review(self.d.root,draft['revision'],'accepted','checked')
        with export() as z:
            self.assertIn(b'Verified result',z.read('Wiki/0001.md'))
            self.assertIn(b'demo',z.read('Wiki/index.md'))
            self.assertEqual(len(json.loads(z.read('index.json'))),1)

    def test_context_to_archive(self):
        path=self.base/'event.json'
        path.write_text('[{"senderId":"abc","text":"test","chat_id":"c1"}]')
        for src in ['feishu','wecom','dingtalk']:
            context.collect(self.base/'vault',src,'test',[path])
        sources.bridge(self.base/'vault',self.d)
        sources.bridge(self.base/'vault',self.d)
        s=self.d.snapshot()
        self.assertEqual(len(s),3)
        self.assertTrue(all(x['messages'][0]['role']=='other' for x in s))

    def test_harness_public_messages(self):
        rows=[dict(type="session", id="s"),
              dict(type="user/message", data=dict(source=dict(kind="runtime-context"),role="user", content="ignore")),
              dict(type="user/message", data=dict(source=dict(kind="user"),role="user", content="question")),
              dict(type="assistant/message", data=dict(message=dict(role="assistant",content=[
                  dict(type="reasoning",text="ignore"),dict(type="text",text="answer")])))]
        raw=("\n".join(json.dumps(x) for x in rows)).encode()
        parsed=list(context.parse(Path("s.jsonl"),"deepseek","",raw,"generic"))
        self.assertEqual([x["text"] for x in parsed],["question","answer"])
        try:
            import zstandard
        except ImportError:
            return
        data=b"".join(zstandard.ZstdCompressor().compress(line) for line in raw.splitlines(keepends=True))
        self.d.ingest(data,"s.jsonl.zstd","records-deepseek")
        self.assertEqual([x["role"] for x in self.d.snapshot()[0]["messages"]],["user","assistant"])
