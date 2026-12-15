"""Prioritize host-visible history and normalize native ChatGPT thread pages."""
import argparse
import json
import re
from pathlib import Path
from collections import defaultdict
from . import adapters
from .core import archive as A


def signals(text):
    s = re.split(r'##? My request(?: for Codex)?:',text or '')[-1].strip()
    s = re.sub(r'(?s)^<environment_context>.*?</environment_context>', '', s).strip()
    if s.startswith('<heartbeat>') or re.match(r'^You are an execution worker\b',s):
        return [],0
    found=[]
    if re.search(r'(?i)sandbox:/|\.(?:docx?|pptx?|xlsx?|pdf|zip|svg|png|jpe?g|html?|py|js|md)\b|:::writing|<artifact|交付物|成品|下载链接',s):
        found.append('产物')
    if re.search(r'(?i)\[图片\]|<image\b|<<ImageDisplayed>>|!\[.*?\]\(|<img\b|data:image/',s):
        found.append('图片')
    if re.search(r'(?i)<!doctype html|<html\b|<body\b|\bhtml\b',s):
        found.append('HTML')
    if (re.search(r'(?ms)^\s*(`{3,}|~{3,})[^\n]*\n.{80,}?^\s*\1',s) or
        len(s)>=150 and len(re.findall(r'(?im)^\s*(?:async def |def |class |import |from .+ import |function |const |let |SELECT |CREATE TABLE |#include|return |if __name__)',s))>=3):
        found.append('代码')
    if len(s)>=300 and re.search(r'你是一[个名]|You are|# Role|【角色|## 任务说明|System Prompt',s,re.I):
        found.append('Prompt')
    if re.search(r'(?im)^\s*(?:`{3,}|~{3,})\s*(?:python|ts|js|java|css|javascript|cpp|sql|bash|json)\b',s) and '代码' not in found:
        found.append('代码')
    if re.search(r'会议纪要|参考方案|(?m:^\s*\|.+\|.*\|\s*$)',s):
        found.append('材料')
    if len(s)>=800:
        found.append('长文')
    if re.search(r'投产|生产使用|上线版本|已采纳|最终版|交付标准|版本对比|验收标准|可复用|迭代|纠正|SOP|Skill|Judge Prompt',s,re.I):
        found.append('迭代与复用')
    for term,tag in [(r'模板|复用|标准流程|研究图谱|Skill|SOP','可复用资产'),
                     (r'结论|最终决定|采用方案|决策|方案取舍','决策'),
                     (r'反例|评分锚点|边界条件|终稿|改为|修订','修订'),
                     (r'字段定义|原始数据|原始素材|证据|附件','原始材料'),
                     (r'已部署|实际调用|实际文件|已上线|生产环境','实践线索')]:
        if re.search(term,s,re.I):
            found.append(tag)
    if not found and re.search(r'今日行情|实时行情|简单定义|再运行一遍',s):
        found.append('低优先候选')
    return found,len(s)


def rank(t):
    msgs=t.get('messages') or []
    hints=[t.get('summary'),t.get('preview'),t.get('title')] if not msgs else []
    tags=set()
    length=0
    if t.get('unbound') or t.get('attachments') or t.get('hasAttachments') or t.get('hasArtifacts'):
        tags.add('附件')
    for m in msgs:
        if m.get('assets') or m.get('attachments') or m.get('items'):
            tags.add('附件')
        hints.append(m.get('text',''))
    for hint in hints:
        if isinstance(hint,str):
            marks,n=signals(hint)
            tags.update(marks)
            length+=n
    count=len(msgs) or t.get('messageCount') or 0
    if count>=10 or length>=2000:
        tags.add('长对话')
    if t.get('starred') or t.get('selected'):
        tags.add('点名或星标')
    if '点名或星标' in tags: level=0
    elif tags & {'产物','附件','图片','HTML','代码','Prompt'}: level=1
    elif tags & {'长文','长对话','材料'}:level=2
    elif tags=={'低优先候选'}:level=5
    elif tags:level=3
    else:level=4
    return dict(priority=level,signals=sorted(tags),characters=length,messages=count,
                basis='messages' if msgs else 'preview')


def queue(items):
    groups={}
    for t in items:
        ident=t['id']
        result=dict(id=ident,**rank(t))
        result.update({k:t[k] for k in ('title','createdAt','updatedAt','starred','selected','archived') if k in t})
        if ident not in groups or result['priority']<groups[ident]['priority']:
            groups[ident]=result
    return sorted(groups.values(),key=lambda t:(t['priority'],-t['characters'],-t['messages']))


def pages_to_threads(pages, embedded=None):
    result=[]
    groups=defaultdict(list)
    for page in pages:
        th=page['thread']
        if th.get('kind')!='chatgpt':
            raise ValueError('Only ChatGPT thread pages are supported.')
        groups[th['id']].append(page)
    for ident,group in groups.items():
        th=group[0]['thread']
        messages={}
        references={}
        warnings=[]
        for page in group:
            if (page.get('page') or {}).get('nextItemCursor') or page.get('itemsTruncated'):
                warnings.append('check item pagination')
            for att in page.get('attachments') or []:
                name=Path(str(att.get('name') or att.get('path') or 'attachment').replace('\\','/')).name
                key=att.get('id') or adapters.generated('ref',att)
                references[key]=dict(name=name,id=key,kind=att.get('kind','file'),message_id=att.get('messageId'))
            # The host must supply pages in traversal order. Items within a turn are in source order.
        for prev,nxt in zip(group,group[1:]):
            cursor=prev.get('page',{}).get('nextCursor')
            if cursor and nxt.get('page',{}).get('cursor',cursor)!=cursor:
                warnings.append('pagination mismatch')
        if group[0].get('page',{}).get('order')=='newest_first':
            group=list(reversed(group))
        for page in group:
            turns=page['turns']
            if page.get('page',{}).get('order')=='newest_first':
                turns=reversed(turns)
            for turn in turns:
                if (turn.get('itemsPage') or {}).get('hasMore') or turn.get('nextItemCursor') or turn.get('itemsTruncated'):
                    warnings.append('item coverage needs review')
                for i,it in enumerate(turn['items']):
                    role={'agentMessage':'assistant','userMessage':'user'}.get(it.get('type'))
                    if not role or it.get('phase') in ('analysis','reasoning') or it.get('visibility','public')!='public' or it.get('channel') in ('analysis','reasoning'):
                        continue
                    body,assets=adapters.blocks(it.get('content') or it.get('text',''),embedded)
                    for r in it.get('attachments') or []:
                        if isinstance(r,dict) and r.get('name'):
                            assets.append({k:r[k] for k in ('id','name','kind') if k in r})
                    mid=it.get('id') or adapters.generated('message',[turn.get('id'),i,it])
                    m=dict(id=mid,turn_id=turn.get('id'),role=role,text=body,time=it.get('timestamp'),
                           branch=it.get('branch') or turn.get('branch'),turn_start=turn.get('startedAt'),turn_end=turn.get('completedAt'),
                           attachments=assets,raw_flags={'truncated':bool(it.get('truncated') or len(body)>=20000 or it.get('isTruncated'))})
                    if mid in messages and messages[mid]!=m:
                        raise ValueError('同一消息的分页内容冲突，请分别保存版本。')
                    messages[mid]=m
        if pages_incomplete(group):
            warnings.append('pagination incomplete')
        free=[]
        for ref in references.values():
            linked=messages.get(ref.pop('message_id',None))
            if linked is not None:
                linked['attachments'].append(ref)
            else:
                free.append(ref)
        steps=[dict(turns=len(p['turns']),more=bool(p.get('page',{}).get('hasMore')),
                    item_continuation=bool(p.get('page',{}).get('nextItemCursor'))) for p in group]
        out=dict(id=ident,source='read_thread',kind='chatgpt',title=th.get('title'),pages=len(group),
                 created_at=th.get('createdAt'),updated_at=th.get('updatedAt'),warnings=warnings,
                 messages=list(messages.values()),unbound=free,page_checks=steps,
                 starred=bool(th.get('starred')),selected=bool(th.get('selected')))
        result.append(out)
    return result


def pages_incomplete(group):
    order=group[0].get('page',{}).get('order')
    last=group[0] if order=='newest_first' else group[-1]
    return bool(last.get('page',{}).get('hasMore') or last.get('page',{}).get('nextCursor'))


def main():
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['prioritize','pack','window','sync'])
    p.add_argument('inputs',type=Path,nargs='*')
    p.add_argument('--asset',type=Path,action='append',default=[])
    p.add_argument('--out',type=Path)
    p.add_argument('--workspace',type=Path)
    p.add_argument('--window',type=Path)
    p.add_argument('--plan',type=Path)
    p.add_argument('--complete-window',action='store_true')
    a=p.parse_intermixed_args()
    if a.action in ('window','sync'):
        from . import capture_window as cw
        if not a.workspace:
            p.error('Specify a private --workspace for this account')
        if a.action=='sync':
            if not a.plan:
                p.error('Supply the bounded --plan')
            print(json.dumps(cw.sync(a.workspace,json.loads(a.plan.read_bytes()),a.inputs,a.complete_window)))
        else:
            if not a.out:
                p.error('Specify --out')
            period=cw.begin(a.workspace)
            with a.out.open('xb') as out:
                out.write(A.encoded(period))
            print(json.dumps(period))
        return
    if not a.inputs or not a.out:
        p.error('Supply input files and --out')
    if a.action=='prioritize' and a.window:
        from .capture_window import candidates
        result=candidates(json.loads(a.window.read_bytes()),[json.loads(x.read_bytes()) for x in a.inputs])
        with a.out.open('xb') as out:
            out.write(A.encoded(result))
        return
    items=[]
    for path in a.inputs:
        value=json.loads(path.read_bytes())
        items.extend(value if isinstance(value,list) else value.get('threads',[value]))
    if a.action=='prioritize':
        with a.out.open('xb') as out:
            out.write(A.encoded(queue(items)))
        return
    import zipfile
    embedded={}
    threads=pages_to_threads(items,embedded)
    # Only read explicitly supplied files. Never follow a path inside a transcript.
    from .recover import safe
    names=[safe(f.name) for f in a.asset]
    if len(names)!=len(set(names)) or any(f.is_symlink() or not f.is_file() for f in a.asset):
        p.error('Provide distinct original files per batch.')
    if len(threads)!=1 and names:
        p.error('Package attachments for one thread at a time.')
    if names:
        refs={r['name'] for r in threads[0]['unbound']}
        refs.update(r.get('name') for m in threads[0]['messages'] for r in m['attachments'])
        from .recover import derived
        refs.update(n for m in threads[0]['messages'] for n,d,_ in derived(m) if d is None)
        if set(names)-refs:
            p.error('Only include files referenced in this thread.')
    with zipfile.ZipFile(a.out,'x',zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('threads.json',A.encoded(threads))
        for th in threads:
            for m in th['messages']:
                for att in m['attachments']:
                    if att.get('id') in embedded:
                        archive.writestr('assets/'+att['name'],embedded.pop(att['id']))
        for f,name in zip(a.asset,names):
            archive.write(f,'assets/'+name)
