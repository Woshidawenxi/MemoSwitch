"""Offline recovery desk. Never execute attachments or fetch linked resources."""
import argparse
import io
import json
import re
import secrets
import tempfile
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

from . import adapters, capture, wiki, language
from .bootstrap import initialize
from .core import archive as A

LIMIT = 128 * 1024 * 1024
IMAGE = {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp', '.svg', '.avif'}
CODE = {'.py','.js','.ts','.css','.java','.cpp','.rs','.go','.sh','.sql','.jsx','.tsx','.json','.yaml'}
EXT = {'python':'py','javascript':'js','typescript':'ts','bash':'sh','markdown':'md','xml':'xml','html':'html'}


def safe(name):
    s = str(name or 'file').replace('\\','/').split('/')[-1]
    return re.sub(r'[\x00-\x1f<>:"|?*]', '_', s).strip('. ')[:160] or 'file'


def kind(name):
    e = Path(name).suffix.lower()
    if e in IMAGE:
        return '图片'
    if e in {'.html','.htm'}:
        return 'HTML'
    if e in CODE:
        return '代码'
    return '长文' if e in {'.txt','.md'} else '文件'


def derived(msg):
    text = msg.get('text','')
    spans = []
    for i, match in enumerate(re.finditer(r'(?ms)^[ \t]*(' + chr(96) + r'{3,}|~{3,})[ \t]*([^\n\r]*)\r?\n(.*?)^[ \t]*\1[ \t]*\r?$', text), 1):
        lang = (match[2].strip().lower().split() or ['txt'])[0]
        ext = EXT.get(lang,lang)
        if not re.fullmatch('[a-z0-9]{1,8}', ext):
            ext='txt'
        spans.append(match.span())
        if match[3].strip():
            yield f'片段-{i}.{ext}', match[3].encode(), '正文提取'
    if not spans and re.match(r'(?i)^\s*(?:<!doctype html|<html\b)',text):
        yield '页面.html',text.encode(),'正文提取'
    elif len(text)>=800 and sum(b-a for a,b in spans)<len(text)*0.85:
        yield '长文.md',text.encode(),'正文提取'
    elif not spans:
        marks,_=capture.signals(text)
        if '代码' in marks or 'Prompt' in marks or ':::writing' in text:
            name='代码.txt' if '代码' in marks else 'Prompt.md' if 'Prompt' in marks else '作品.md'
            yield name,text.encode(),'正文提取'
    known={r.get('name') for r in msg.get('assets',[])}
    for img in re.finditer(r'<image\s+[^>]*?path="([^"]+)"',text,re.I):
        name=safe(img[1])
        if name not in known:
            yield name,None,'仅有链接'
            known.add(name)
    for link in re.findall(r'\]\((sandbox:/[^)\n]+)\)', text):
        name=safe(unquote(link.split('?')[0]))
        if name not in known:
            yield name,None,'仅有链接'
            known.add(name)


def from_codex(data):
    """Public ChatGPT messages saved by the host, distinct from Codex's own log."""
    rows = data if isinstance(data, list) else data.get('threads', [data])
    if rows and 'thread' in rows[0]:
        rows=capture.pages_to_threads(rows)
    result = []
    for row in rows:
        if row.get('kind') != 'chatgpt' or row.get('source') != 'read_thread' or not row.get('id'):
            raise ValueError('请选择 Codex 导出的 ChatGPT 记录，或切换到对应导出格式。')
        seen = set()
        messages = []
        for raw in row['messages']:
            if (raw.get('role') not in ('user', 'assistant') or raw.get('visibility','public')!='public'
                    or raw.get('phase') in ('analysis','reasoning') or raw.get('channel') in ('analysis','reasoning')):
                continue
            m = {k:raw[k] for k in ('id','turn_id','role','text','time','turn_start','turn_end','branch','phase') if k in raw}
            if not m.get('id') or m['id'] in seen:
                raise ValueError('消息编号缺失或重复。请按原会话合并分页，保留不同版本。')
            seen.add(m['id'])
            flags=raw.get('raw_flags') or {}
            m['truncated']=bool(raw.get('truncated') or isinstance(flags,dict) and flags.get('truncated'))
            m['assets']=[]
            for j,att in enumerate(raw.get('attachments') or [],1):
                if isinstance(att,str):
                    att={'name':att}
                if not isinstance(att,dict):
                    raise ValueError('附件应带有名称或标识。')
                name=safe(att.get('name') or att.get('filename') or att.get('id') or f'附件-{j}')
                media='image' if kind(name)=='图片' or str(att.get('type') or att.get('kind')).startswith('image') else 'file'
                m['assets'].append(dict(id=att.get('id') or f'{m["id"]}-{j}',name=name,kind=media))
            messages.append(m)
        if not messages:
            raise ValueError('这一场没有可归档的可见消息。')
        if row.get('unbound'):
            refs=[dict(id=r.get('id'),name=safe(r.get('name')),kind=r.get('kind','file')) for r in row['unbound']]
            messages.append(dict(id=adapters.generated('unbound',refs),role='unbound',
                                 text='会话附件，所属消息待核对。',assets=refs))
        result.append(dict(id=row['id'],source='chatgpt',title=row.get('title') or row['id'],
                           created_at=row.get('created_at'),updated_at=row.get('updated_at'),
                           starred=bool(row.get('starred')),selected=bool(row.get('selected')),page_checks=row.get('page_checks',[]),
                           capture='read_thread',warnings=row.get('warnings') or [],pages=row.get('pages') if isinstance(row.get('pages'),int) else None,
                           coverage='partial' if row.get('warnings') or row.get('hasMore') or
                           any(m.get('truncated') for m in messages) else 'visible messages only',
                           messages=messages))
    return result


def add_references(rows):
    """Look for references inside the supplied messages. Never dereference URLs or paths."""
    for thread in rows:
        for m in thread['messages']:
            refs=m.setdefault('assets',[])
            extra=[name for name,content,_ in derived(m) if content is None]
            for name in extra:
                refs.append(dict(id=adapters.generated('link',[m.get('id'),name]),name=name,
                                 kind='image' if kind(name)=='图片' else 'file'))
            images=sum(1 for x in refs if x.get('kind')=='image')
            for i in range(images,len(re.findall(r'\[图片\]|<<ImageDisplayed>>',m.get('text','')))):
                refs.append(dict(id=f'placeholder-{i+1}',kind='image',name=f'图片占位-{i+1}'))
    return rows


def read_input(file, fmt):
    """Use existing adapters. Only match files present inside the selected ZIP."""
    if fmt.startswith('records-'):
        from .sources import import_records
        return add_references(import_records(file,fmt[8:])),{}
    members={}
    if fmt=='codex':
        if file.name.lower().endswith('.zst'):
            try:
                import zstandard
            except ImportError:
                raise ValueError('压缩日志需安装 zstandard，或选用已解压的 JSONL。')
            target=file.parent/'session.jsonl'
            with file.open('rb') as src, zstandard.ZstdDecompressor().stream_reader(src) as stream, target.open('wb') as dst:
                while chunk:=stream.read(1048576):
                    if dst.tell()+len(chunk)>1024**3:
                        raise ValueError('日志解压后超过 1 GB，请分批处理。')
                    dst.write(chunk)
            file=target
        embedded={}
        threads=adapters.codex_rollout(file,embedded)
        for t in threads:
            for msg in t['messages']:
                for i,ref in enumerate(msg['assets']):
                    if ref['id'] in embedded:
                        members[(t['id'],msg['id'],i)]=embedded[ref['id']]
        return threads,members
    if fmt=='gemini':
        from .takeout import import_parts
        stage=file.parent/'takeout'
        import_parts([file],stage)
        threads=json.loads((stage/'threads.json').read_bytes())['threads']
        activities={a['id']:a for a in json.loads((stage/'activities.json').read_bytes())}
        for t in threads:
            for m in t['messages']:
                if sum(1 for a in t['messages'] if a['takeout_activity']==m['takeout_activity'])!=1:
                    continue
                for i,r in enumerate(activities[m['takeout_activity']]['local_references']):
                    paths=r['matching_files']
                    label=safe(r['reference'])
                    m['assets'].append(dict(id=f'ref-{i}',name=label))
                    if len(paths)==1:
                        members[(t['id'],m['id'],i)]=(stage/paths[0]).read_bytes()
        return threads,members
    if file.suffix.lower()=='.zip':
        with zipfile.ZipFile(file) as z:
            infos=[x for x in z.infolist() if not x.is_dir()]
            if sum(x.file_size for x in infos)>LIMIT*3:
                raise ValueError('ZIP 展开后太大，请分批导入。')
            if fmt=='read-thread':
                parts=[x for x in infos if x.filename in ('threads.json','conversation.json')]
                if len(parts)!=1:
                    raise ValueError('请在 ZIP 根目录放一份 threads.json。官方导出请选择 ChatGPT 官方格式。')
            else:
                parts=[x for x in infos if re.fullmatch(r'conversations(-\d+)?\.json',PurePosixPath(x.filename).name)]
                if not parts:
                    raise ValueError('未找到 conversations.json，请核对导出格式。')
            data=[]
            for part in parts:
                one=json.loads(z.read(part))
                data.extend(one if isinstance(one,list) else one.get('threads',[one]))
            threads=add_references(convert(data,fmt))
            from collections import Counter,defaultdict
            refs=[r for t in threads for m in t['messages'] for r in m.get('assets',[])]
            names=Counter(safe(r.get('name')) for r in refs)
            ids=Counter(str(r.get('id','')) for r in refs)
            byname,byid=defaultdict(list),defaultdict(list)
            for x in infos:
                if x not in parts:
                    leaf=PurePosixPath(x.filename).name
                    byname[leaf].append(x)
                    byid[leaf.split('-original')[0].split('.')[0]].append(x)
            for t in threads:
                for m in t['messages']:
                    for i,r in enumerate(m.get('assets',[])):
                        ident=str(r.get('id',''))
                        name=safe(r.get('name'))
                        candidates=byid[ident] if len(ident)>=8 and ids[ident]==1 else []
                        if not candidates and (names[name]==1 or m.get('role')=='unbound' and sum(1 for x in t['messages'] if x['role']=='unbound' for a in x['assets'] if safe(a.get('name'))==name)==1 and len(threads)==1):
                            candidates=byname[name]
                        if len(candidates)==1:
                            matched=candidates[0]
                            if name=='unresolved-image':
                                r['name']=safe(matched.filename)
                            members[(t['id'],m.get('id'),i)]=z.read(matched)
            return threads,members
    raw=json.loads(file.read_bytes())
    pages=raw if isinstance(raw,list) else [raw]
    if fmt=='read-thread' and pages and 'thread' in pages[0]:
        embedded={}
        rows=add_references(from_codex(capture.pages_to_threads(pages,embedded)))
        for t in rows:
            for m in t['messages']:
                for i,r in enumerate(m['assets']):
                    if r.get('id') in embedded:
                        members[t['id'],m['id'],i]=embedded[r['id']]
        return rows,members
    return add_references(convert(raw,fmt)),members


def convert(data,fmt):
    if fmt=='read-thread' or (fmt=='chatgpt' and isinstance(data,dict) and data.get('kind')=='chatgpt'):
        return from_codex(data)
    if fmt=='chatgpt':
        rows=adapters.chatgpt_export(data)
        for item,t in zip(data,rows):
            raw={((n.get('message') or {}).get('id') or key):n.get('message') or {}
                 for key,n in item['mapping'].items()}
            for m in t['messages']:
                src=raw[m['id']]
                for asset in m['assets']:
                    if asset.get('kind')=='image':
                        pointer=asset.get('url','').split('://')[-1]
                        if re.fullmatch(r'file-[a-zA-Z0-9_-]+',pointer):
                            asset['id']=pointer
                for a in (src.get('metadata') or {}).get('attachments') or []:
                    if isinstance(a,dict):
                        ident=a.get('id') or adapters.generated('file',a)
                        prev=next((r for r in m['assets'] if r.get('id')==ident),None)
                        if prev is None:
                            m['assets'].append(dict(id=ident,name=safe(a.get('name')),kind='file'))
                        elif a.get('name'):
                            prev['name']=safe(a['name'])
        return rows
    if fmt=='claude':
        return adapters.claude_export(data)
    if fmt!='normalized':
        raise ValueError('请选择一种导出格式。')
    return data if isinstance(data,list) else data['threads']


class Desk:
    def __init__(self,workspace):
        self.base=Path(workspace).expanduser().resolve()
        if not self.base.exists():
            initialize(self.base)
        self.cfg=self.base/'config.json'
        settings=json.loads(self.cfg.read_bytes())
        self.root=(self.base/settings['output']).resolve()
        if not self.root.is_relative_to(self.base):
            raise ValueError('仅支持工作区内的归档目录。')
        self.index=self.root/'recovery.json'
        self.files={}
        self.targets={}
        self.checked={}

    def store(self,data,name):
        if not data:
            raise ValueError('文件为空。')
        ext=Path(name).suffix.lower()
        ext=ext if re.fullmatch(r'\.[a-z0-9]{1,8}',ext) else '.bin'
        ref='assets/'+A.sha(data)+ext
        path=self.root/ref
        if not path.exists():
            A.immutable(path,data)
        return ref

    def ingest(self,data,name,fmt,validate=None):
        with tempfile.TemporaryDirectory() as td:
            f=Path(td)/safe(name)
            f.write_bytes(data)
            rows,found=read_input(f,fmt)
            if not rows or not any(t.get('messages') for t in rows):
                raise ValueError('未找到有明确说话人的对话。请检查来源或改用完整导出。')
            identities=[(t.get('source'),t.get('id')) for t in rows]
            if len(set(identities))!=len(identities):
                raise ValueError('同一批有重复的会话编号，请分开导入以保留版本。')
            if validate is not None:
                validate(rows)
            incoming=self.base/'incoming'
            incoming.mkdir(exist_ok=True)
            if incoming.is_symlink():
                raise ValueError('请使用普通的 incoming 文件夹。')
            for t in rows:
                if not isinstance(t.get('source'),str) or not isinstance(t.get('id'),str):
                    raise ValueError('会话缺少来源或编号。')
                for m in t['messages']:
                    for i,r in enumerate(m.get('assets',[])):
                        r.pop('local_path',None)
                        if not r.get('name') and r.get('id'):
                            r['name']=safe(r['id'])
                        payload=found.get((t['id'],m.get('id'),i))
                        if payload:
                            ext=Path(safe(r.get('name'))).suffix.lower()
                            target=incoming/(A.sha(payload)+(ext if re.fullmatch(r'\.[a-z0-9]{1,8}',ext) else '.bin'))
                            A.immutable(target,payload)
                            r['local_path']=str(target)
            norm=Path(td)/'normalized.json'
            norm.write_bytes(A.encoded(rows))
            return A.ingest(self.cfg,norm)

    def snapshot(self):
        edits=json.loads(self.index.read_bytes()) if self.index.exists() else {}
        result=[]
        self.files={}
        self.targets={}
        for e in A.load_manifest(self.root)['sessions'].values():
            folder=(self.root/e['current']).resolve()
            if not folder.is_relative_to(self.root/'sessions'):
                raise ValueError('无效的归档位置。')
            t=json.loads((folder/'source.json').read_bytes())
            rec=json.loads((folder/'record.json').read_bytes())
            uid=A.sha(e['current'].encode())
            session=dict(id=uid,source=e['source'],sid=e['id'],title=t.get('title') or e['id'],
                         created_at=t.get('created_at'),updated_at=t.get('updated_at'),coverage=t.get('coverage'),capture=t.get('capture'),pages=t.get('pages'),messages=[])
            ranking=capture.rank(t)
            session.update(priority=ranking['priority'],signals=ranking['signals'],characters=ranking['characters'],
                           source_sha256=A.sha((folder/'source.json').read_bytes()))
            session.update({k:t[k] for k in ('warnings','page_checks','starred','selected','account','original_session','original_sha256') if k in t})
            result.append(session)
            for k,m in enumerate(t['messages'],1):
                mid=A.sha(A.encoded([uid,k,m.get('id')]))
                msg=dict(id=mid,role=m['role'],text=m.get('text',''),num=k,origin=m.get('id'),time=m.get('time'),
                         turn_id=m.get('turn_id'),branch=m.get('branch'),truncated=bool(m.get('truncated')),items=[])
                msg.update({k:m[k] for k in ('turn_start','turn_end','sender','action','item','original_id') if k in m})
                session['messages'].append(msg)
                self.targets[mid]=dict(type='message')
                def item(key,name,path,reason,manual=False,category=None):
                    label=safe(name)
                    revision=edits.get(key,{}).get('current',{})
                    path=revision.get('path',path)
                    label=revision.get('name',label)
                    state=revision.get('state','已提取' if reason=='正文提取' else '待核验' if path else '待补回')
                    if path:
                        fp=(self.root/path).resolve()
                        valid=fp.is_relative_to(self.root/'assets') and fp.is_file()
                        if valid:
                            signature=(fp.stat().st_mtime_ns,fp.stat().st_size)
                            if self.checked.get(fp)!=signature:
                                valid=A.sha(fp.read_bytes())==fp.stem
                                if valid:
                                    self.checked[fp]=signature
                        if not valid:
                            path=None
                            state='待补回'
                        else:
                            self.files[key]=fp
                    a=dict(id=key,name=label,kind=category or kind(label),reason=reason,state=state,
                           size=self.files[key].stat().st_size if path else 0,manual=manual,
                           versions=len(edits.get(key,{}).get('history',[])))
                    msg['items'].append(a)
                    self.targets[key]=dict(type='asset',path=path,name=label,state=state,kind=a['kind'])
                for r in rec['assets']:
                    if r.get('message_position')==k:
                        item(mid+'-r'+str(r['reference_position']),r.get('name') or r.get('id'),r.get('path'),'原始附件',category='图片' if r.get('kind')=='image' else None)
                for i,(name,data,reason) in enumerate(derived(m)):
                    item(mid+'-d'+str(i),name,self.store(data,name) if data else None,reason)
                for key in edits.get(mid,{}).get('added',[]):
                    item(key,'补充材料',None,'手动添加',True)
        return sorted(result,key=lambda s:(s['priority'],-s['characters']))

    def update(self,key,action,name='',data=None):
        self.snapshot()
        target=self.targets.get(key)
        if not target:
            raise ValueError('对话版本已更新，请刷新。')
        edits=json.loads(self.index.read_bytes()) if self.index.exists() else {}
        if action=='upload':
            label=safe(name)
            if target['type']=='message':
                added=edits.setdefault(key,{}).setdefault('added',[])
                key=key+'-m'+str(len(added))
                added.append(key)
            elif target['kind']=='图片' and Path(label).suffix.lower() not in IMAGE:
                raise ValueError('请补回图片文件。')
            ext=Path(label).suffix.lower()
            if ext in IMAGE and ext!='.svg' and not data.startswith((b'\x89PNG\r\n\x1a\n',b'\xff\xd8\xff',b'GIF8',b'RIFF',b'BM')) and data[4:8]!=b'ftyp':
                raise ValueError('图片内容不匹配，请重新选择。')
            new=dict(path=self.store(data,label),name=label,state='待核验')
        else:
            if target['type']!='asset':
                raise ValueError('请选择具体产物。')
            new=dict(name=target['name'],path=target['path'])
            if action=='verify' and new['path']:
                new['state']='已核验'
            elif action=='skip' and not new['path']:
                new['state']='已跳过'
            elif action=='reset':
                new['state']='待核验' if new['path'] else '待补回'
            else:
                raise ValueError('请先补回原件。')
        entry=edits.setdefault(key,{})
        if entry.get('current'):
            entry.setdefault('history',[]).append(entry['current'])
        entry['current']=new
        A.atomic(self.index,A.encoded(edits))
        return key

    def bundle(self, selected=None, include_wiki=False, lang="zh"):
        stream=io.BytesIO()
        with zipfile.ZipFile(stream,'w',zipfile.ZIP_DEFLATED) as z:
            sessions=self.snapshot()
            if selected is not None:
                if not isinstance(selected,list) or not selected or not set(selected).issubset({s['id'] for s in sessions}):
                    raise ValueError('请选择当前工作区内的对话。')
                sessions=[s for s in sessions if s['id'] in selected]
            gaps=[]
            for i,s in enumerate(sessions,1):
                if s.get('warnings') or s['coverage']=='partial' and not any(m['truncated'] for m in s['messages']):
                    gaps.append(dict(session=s['sid'],title=s['title'],reason='分页或正文待核实'))
                lines=[s['title'],'']
                for m in s['messages']:
                    lines.extend([f"{m['num']} · {m['role']}",m['text'],''])
                    if m.get('truncated'):
                        gaps.append(dict(session=s['sid'],title=s['title'],message=m['origin'],reason='正文截断'))
                    for j,a in enumerate(m['items'],1):
                        if a['state'] in ('待补回','待核验','已跳过'):
                            gaps.append(dict(session=s['sid'],title=s['title'],message=m['origin'],
                                             role=m['role'],time=m['time'],position=m['num'],file=a['name'],reason=a['state']))
                        if a['id'] in self.files:
                            path=f"{i:04d}/{m['num']:04d}-{j:02d}-{safe(language.generated_name(a, lang))}"
                            fp=self.files[a['id']]
                            z.write(fp,path)
                            a.update(file=path,sha256=fp.stem)
                z.writestr(f'{i:04d}/conversation.txt','\n'.join(lines))
            language.display(sessions, lang)
            if lang == "en":
                for gap in gaps:
                    gap['reason'] = language.LABELS.get(gap['reason'], gap['reason'])
            if include_wiki:
                wiki.portable(self.root,z,sessions,lang)
            checks=[dict(source=s['source'],id=s['sid'],coverage=s['coverage'],messages=len(s['messages']),
                         source_sha256=s['source_sha256'],pages=s['pages'],page_checks=s.get('page_checks',[]),
                         items=[a['state'] for m in s['messages'] for a in m['items']]) for s in sessions]
            z.writestr('coverage.json',json.dumps(checks,ensure_ascii=False,indent=2))
            z.writestr('review.json',json.dumps(gaps,ensure_ascii=False,indent=2))
            z.writestr('index.json',json.dumps(sessions,ensure_ascii=False,indent=2))
        return stream.getvalue()


def example(desk, lang='zh'):
    demo=[dict(id='preview',source='示例',title='月报模板',messages=[
        dict(id='u1',role='user',text='我看报告习惯先看结论。这份月报里，每个数字都要附来源。',assets=[dict(id='image',name='封面参考.png',kind='image')]),
        dict(id='a1',role='assistant',text='这是桌面版草稿。\n~~~html\n<main><h1>月报</h1></main>\n~~~\n[下载页面](sandbox:/mnt/data/report.html)'),
        dict(id='u2',role='user',text='下一步做手机预览。数据还没确认，数字先留空。'),
        dict(id='a2',role='assistant',text='~~~css\n@media(max-width:720px){main{padding:16px}}\n~~~')]),
        dict(id='notes',source='示例',title='整理访谈记录',messages=[
        dict(id='u3',role='user',text='请保留附件里的逐字稿。',assets=[dict(id='doc',name='访谈原稿.md')]),
        dict(id='a3',role='assistant',text='已标出待核对的部分。')])]
    if lang == 'en':
        demo[0].update(source="Example", title="Monthly report template")
        demo[1].update(source="Example", title="Interview notes")
        sample = demo[0]['messages']
        sample[0]['text'] = "I like reports to lead with the conclusion. In this monthly report, cite a source for every number."
        sample[0]['assets'][0]['name'] = "cover.png"
        sample[1]['text'] = sample[1]['text'].replace("这是桌面版草稿。","Here is the desktop draft.").replace("月报","Monthly report").replace("下载页面","Download")
        sample[2]['text'] = "Next, make a mobile preview. Leave the numbers blank until I confirm the data."
        demo[1]['messages'][0]['text'] = "Please keep the original transcript."
        demo[1]['messages'][0]['assets'][0]['name'] = "transcript.md"
        demo[1]['messages'][1]['text'] = "I marked the parts that need review."
    desk.ingest(A.encoded(demo),'demo.json','normalized')


def serve(desk,port=0,launch=True,demo=False):
    token=secrets.token_hex(24)
    lock=Lock()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*a):
            pass

        def send(self,data,mime='application/json',filename=None,code=200):
            self.send_response(code)
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Type',mime)
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Referrer-Policy','no-referrer')
            self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src 'self' blob:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            if filename:
                from urllib.parse import quote
                self.send_header('Content-Disposition',"attachment; filename*=UTF-8''"+quote(safe(filename)))
            self.send_header('Content-Length',str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.headers.get('Host')!=host or self.path!='/':
                return self.send_error(404)
            template=Path(__file__).with_name('recover.html').read_text('utf8')
            template=language.template(template,language.preference(desk.base))
            self.send(template.replace('__TOKEN__',token).encode(),'text/html; charset=utf-8')

        def do_POST(self):
            if (self.headers.get('Host')!=host or self.headers.get('Origin')!='http://'+host
                or self.headers.get('X-Desk')!=token):
                return self.send_error(403)
            self.lang='en' if self.headers.get('X-Language')=='en' else 'zh'
            try:
                size=int(self.headers.get('Content-Length',0))
                if not 0<=size<=LIMIT:
                    raise ValueError('单个文件上限为 128 MB。')
                body=self.rfile.read(size)
                with lock:
                    return self.dispatch(body)
            except Exception as exc:
                detail=str(exc)[:130] if type(exc) is ValueError else '无法读取此文件，请检查格式、来源和工作区。'
                self.send(A.encoded(dict(error=language.error_message(detail,self.lang))),code=400)

        def dispatch(self,body):
            action=self.path[1:]
            key=self.headers.get('X-Item','')
            name=unquote(self.headers.get('X-Name',''))
            if action=='language':
                with_language = language.preference(desk.base,body.decode('ascii'))
                return self.send(A.encoded(dict(language=with_language)))
            if action=='import':
                desk.ingest(body,name,key)
            elif action in ('bundle','wiki'):
                return self.send(desk.bundle(json.loads(body) if body else None,action=='wiki',self.lang),'application/zip','MemoSwitch.zip')
            elif action=='file':
                fp=desk.files[key]
                return self.send(fp.read_bytes(),'application/octet-stream',desk.targets[key]['name'])
            elif action in ('upload','verify','skip','reset'):
                desk.update(key,action,name,body)
            elif action!='list':
                return self.send_error(404)
            self.send(A.encoded(dict(sessions=language.display(desk.snapshot(),self.lang),demo=demo,folder=str(desk.base))))

    with ThreadingHTTPServer(('127.0.0.1',port),Handler) as server:
        host='127.0.0.1:'+str(server.server_port)
        print('http://'+host+'/',flush=True)
        if launch:
            webbrowser.open('http://'+host+'/')
        server.serve_forever()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--workspace',type=Path,default=Path.home()/'Documents'/'MemoSwitch Library')
    parser.add_argument('--port',type=int,default=0)
    parser.add_argument('--no-open',action='store_true')
    parser.add_argument('--lang',choices=('en','zh'),help='Language for this workspace. Defaults to English on first use.')
    parser.add_argument('--demo',action='store_true')
    parser.add_argument('--from-chatgpt',type=Path,nargs='+',help='ChatGPT public snapshots or ZIPs captured by Codex')
    args=parser.parse_args()
    if args.demo and args.from_chatgpt:
        parser.error('不能把真实记录导入临时演示库。' if args.lang == "zh" else "Do not import real records into a temporary demo.")
    if args.demo:
        with tempfile.TemporaryDirectory() as temp:
            d=Desk(Path(temp)/'demo')
            example(d,language.preference(d.base,args.lang))
            serve(d,args.port,not args.no_open,True)
    else:
        desk=Desk(args.workspace)
        language.preference(desk.base,args.lang)
        for file in args.from_chatgpt or []:
            if not file.is_file() or file.stat().st_size>LIMIT:
                parser.error('请选择不超过 128 MB 的对话文件。' if language.preference(desk.base) == "zh" else "Choose a chat file of up to 128 MB.")
            desk.ingest(file.read_bytes(),file.name,'read-thread')
        serve(desk,args.port,not args.no_open)
