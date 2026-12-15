from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import json
from memoswitch.window import collect

class WindowTest(unittest.TestCase):
    def test_cursor_is_for_committed_coverage(self):
        with TemporaryDirectory() as name:
            folder=Path(name)
            config=folder/'cfg.json'
            config.write_text('{"output":"archive"}')
            source=folder/'source.json'
            a,b,c=['2026-01-0'+str(i)+'T00:00:00Z' for i in (1,2,3)]
            session={'source':'demo','id':'s','messages':[{'id':'q','time':a,'role':'user','text':'one'}]}
            def write():source.write_text(json.dumps([session]))
            write()
            self.assertIsNone(collect(config,'demo')['start'])
            self.assertEqual(collect(config,'demo',end=b,source=source)['archived'],1)
            self.assertIsNone(collect(config,'demo')['start'])
            result=collect(config,'demo',end=b,source=source,complete=True)
            self.assertEqual(result['archived'],0)
            self.assertEqual(collect(config,'demo')['start'],result['cursor'])
            session['messages'].append({'id':'a','role':'assistant','text':'two','time':c})
            write()
            with self.assertRaises(ValueError):collect(config,'demo',end=b,source=source,complete=True)
            self.assertEqual(collect(config,'demo')['start'],result['cursor'])
            result=collect(config,'demo',end=c,source=source,complete=True)
            self.assertEqual(result['archived'],1)
            with self.assertRaises(ValueError):collect(config,'demo',start='2026-02-01T00:00:00Z')
            self.assertIsNone(collect(config,'other')['start'])
            source.write_text('[]')
            self.assertEqual(collect(config,'demo',end=c,source=source,complete=True)['archived'],0)
            self.assertEqual(len(list((folder/'archive/sessions').glob('*/*/source.json'))),2)


    def test_stale_replay_and_delayed_file(self):
        with TemporaryDirectory() as temp:
            root=Path(temp)
            config=root/'cfg.json'
            config.write_text('{"output":"archive","allowed_roots":["."]}')
            source=root/'data.json'
            older={'source':'demo','id':'s','messages':[{'role':'user','text':'a','time':'2026-01-01T00:00:00Z'}]}
            newer={**older,'messages':older['messages']+[{'role':'assistant','text':'b','time':'2026-01-02T00:00:00Z','assets':[{'name':'note.txt','local_path':'note.txt'}]}]}
            def sync(value):
                source.write_text(json.dumps([value]))
                return collect(config,'demo',end='2026-01-03T00:00:00Z',source=source)['archived']
            self.assertEqual(sync(newer),1)
            (root/'note.txt').write_text('late download')
            self.assertEqual(sync(newer),1)
            self.assertEqual(sync(newer),0)
            self.assertEqual(sync(older),0)
            with self.assertRaises(ValueError):collect(config,'demo',end='2999-01-01T00:00:00Z')
