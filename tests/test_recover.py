import io,json,tempfile,unittest,zipfile,base64
from pathlib import Path
from memoswitch.recover import Desk,example,A

class RecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d=Desk(Path(tmp.name)/'vault')

    def items(self):
        return [a for t in self.d.snapshot() for m in t['messages'] for a in m['items']]

    def test_export_preserves_position_and_source(self):
        msg=dict(id='msg',text='hello',role='user',time=1721111111,turn_id='t1',branch={'parent':'p'})
        row=dict(id='c1',source='chatgpt',messages=[msg],created_at=1721111100)
        self.d.ingest(json.dumps([row]).encode(),'sample.json','normalized')
        with zipfile.ZipFile(io.BytesIO(self.d.bundle())) as z:
            session=json.loads(z.read('index.json'))[0]
        self.assertEqual(session['created_at'],row['created_at'])
        item=session['messages'][0]
        self.assertEqual(item['origin'],msg['id'])
        for key in ['time','turn_id','branch']:
            self.assertEqual(item[key],msg[key])

    def test_host_chatgpt_bundle(self):
        rows=[dict(id='t1',source='read_thread',kind='chatgpt',title='sample',messages=[
            dict(id='1',role='user',text='[图片]',attachments=[]),
            dict(id='2',role='assistant',text='[page](sandbox:/mnt/data/page.html)\n~~~python\nprint(1)\n~~~'),
            dict(id='3',role='assistant',text='a'*1000,raw_flags={'truncated': True}),
            dict(id='4',role='assistant',phase='analysis',text='do not include')])]
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w') as z:
            z.writestr('threads.json',json.dumps(rows))
            z.writestr('assets/page.html','<html>example</html>')
        self.d.ingest(buf.getvalue(),'source.zip','read-thread')
        session=self.d.snapshot()[0]
        self.assertEqual(len(session['messages']),3)
        self.assertEqual(session['coverage'],'partial')
        self.assertEqual({a['kind']:a['state'] for a in self.items()},
            {'图片':'待补回','HTML':'待核验','代码':'已提取','长文':'已提取'})
        example(self.d)
        with zipfile.ZipFile(io.BytesIO(self.d.bundle([session['id']]))) as z:
            index=json.loads(z.read('index.json'))
            self.assertEqual([s['sid'] for s in index],['t1'])
            self.assertEqual(len(json.loads(z.read('review.json'))),3)
            self.assertNotIn(b'do not include',z.read('0001/conversation.txt'))
        with self.assertRaises(ValueError):
            self.d.bundle([])

    def test_host_ambiguity(self):
        msg=dict(id='u1',role='user',text='x',attachments=[{'name':'same.jpg','local_path':'outside'}])
        obj=dict(id='t',kind='chatgpt',source='read_thread',messages=[msg])
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w') as z:
            z.writestr('threads.json',json.dumps([obj,dict(obj,id='t2')]))
            z.writestr('same.jpg','untrusted')
        self.d.ingest(buf.getvalue(),'sample.zip','read-thread')
        self.assertEqual([a['state'] for a in self.items()],['待补回','待补回'])
        with self.assertRaises(ValueError):
            self.d.ingest(json.dumps(dict(obj,messages=[msg,msg])).encode(),'t.json','read-thread')

    def test_attach_and_verify(self):
        example(self.d)
        a=next(x for x in self.items() if x['name']=='report.html')
        ref=a['id']
        manifest=(self.d.root/'manifest.json').read_bytes()
        self.d.update(ref,'upload','site.html',b'<html>first</html>')
        self.d=Desk(self.d.base)
        self.assertEqual(next(x for x in self.items() if x['id']==ref)['state'],'待核验')
        self.d.update(ref,'verify')
        example(self.d)
        self.assertEqual(next(x for x in self.items() if x['id']==ref)['state'],'已核验')
        self.assertEqual((self.d.root/'manifest.json').read_bytes(),manifest)
        with zipfile.ZipFile(io.BytesIO(self.d.bundle())) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(z.read(next(x for x in z.namelist() if x.endswith('site.html'))),b'<html>first</html>')
        self.d.update(ref,'upload','site.html',b'<html>second</html>')
        self.assertEqual(next(x for x in self.items() if x['id']==ref)['state'],'待核验')
        self.assertTrue((self.d.root/'assets'/(A.sha(b'<html>first</html>')+'.html')).exists())

    def test_attachment_safety(self):
        example(self.d)
        ref=next(x for x in self.items() if x['kind']=='图片')['id']
        with self.assertRaises(ValueError):
            self.d.update(ref,'upload','abc.png',b'<html>bad</html>')
        self.d.update(ref,'skip')
        self.assertTrue(any(x['state']=='已跳过' and x['size']==0 for x in self.items()))
        self.d.update(ref,'reset')
        self.assertFalse(any(x['state']=='已跳过' for x in self.items()))

    def test_codex(self):
        png=base64.b64encode(b'\x89PNG\r\n\x1a\nsample').decode()
        v=dict(type='response_item',payload=dict(type='message',role='user',content=[dict(type='input_text',text='text'),dict(type='input_image',image_url='data:image/png;base64,'+png)]))
        self.d.ingest(A.encoded(v),'chat.jsonl','codex')
        self.assertTrue(self.items()[0]['size'])

    def test_zip(self):
        m=dict(id='m',author={'role':'user'},content={'parts':['hello']},metadata={'attachments':[{'name':'article.md','id':'test'}]})
        rows=[{'id':'s','mapping':{'a':{'message':m}}}]
        for count in [1,2]:
            stream=io.BytesIO()
            with zipfile.ZipFile(stream,'w') as z:
                z.writestr('conversations.json',A.encoded(rows))
                for n in range(count):
                    z.writestr(f'{n}/article.md','one')
            self.d.ingest(stream.getvalue(),'chat.zip','chatgpt')
            self.assertEqual(self.items()[0]['state'],'待核验' if count==1 else '待补回')

    def test_claude(self):
        v=[dict(uuid='u',chat_messages=[dict(sender='human',text='长'*801),dict(sender='assistant',text='~~~python\nprint(1)\n~~~\n~~~html\n<html>test</html>\n~~~')])]
        self.d.ingest(A.encoded(v),'conversations.json','claude')
        self.assertEqual([a['kind'] for a in self.items()],['长文','代码','HTML'])

    def test_local_path_ignored_and_add(self):
        rows=[dict(source='s',id='x',messages=[dict(id='m',role='user',text='hello',assets=[dict(name='private',local_path=str(self.d.cfg))])])]
        self.d.ingest(A.encoded(rows),'threads.json','normalized')
        self.assertEqual(self.items()[0]['size'],0)
        self.d.update(self.d.snapshot()[0]['messages'][0]['id'],'upload','../note.txt',b'words')
        self.assertEqual(self.items()[1]['name'],'note.txt')
