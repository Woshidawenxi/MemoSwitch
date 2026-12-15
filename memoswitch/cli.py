import argparse,json,hashlib,tempfile,copy,html,shutil
from pathlib import Path
from .core import archive
from .adapters import normalize
from . import wiki
from .bootstrap import initialize
def emit(value):print(json.dumps(value,ensure_ascii=False,indent=2))
def handoff(root,output,lang="zh-CN"):
 root=Path(root).resolve();report=archive.report(root);groups={}
 for entry in archive.load_manifest(root)['sessions'].values():
  folder=root/entry['current'];record=json.loads((folder/'record.json').read_text(encoding='utf-8'));thread=json.loads((folder/'source.json').read_text(encoding='utf-8'));messages={m.get('id'):m for m in thread['messages']}
  for ref in record['assets']:
   if ref['status']=='saved':continue
   m=messages.get(ref.get('message_id'),{});r={**ref,'platform':entry['source'],'session':entry['id'],'conversation_title':thread.get('title',entry['id']),'message_excerpt':m.get('text','')[:240],'position_note':'Position within acquired snapshot, not verified original absolute turn'};groups.setdefault(entry['source']+' / '+entry['id'],[]).append(r)
 labels={
  'zh-CN': ('对话补回与核验','按对话领取任务，逐图片/文件归档。这里是只读清单；用 attach 命令回填。已存字节不代表身份或历史覆盖已核实。','本次已登记引用没有待补项；不证明平台全量或附件齐全。'),
  'en': ('Conversation recovery and verification','Review tasks by conversation and recover each image or file separately. Use the attach command to update this read-only inventory. Saved bytes alone establish neither identity nor historical coverage.','No outstanding items among registered references. Account coverage and asset completeness still require verification.'),
 }
 title,intro,empty=labels[lang]
 body=['<!doctype html><html lang="'+lang+'"><meta charset="utf-8"><title>'+title+'</title><style>body{font:16px system-ui;max-width:1100px;margin:40px auto;padding:20px;background:#f6f3e8;color:#244638}article{background:white;border:1px solid #ddd;border-radius:12px;padding:20px;margin:15px 0}pre{white-space:pre-wrap}</style><h1>'+title+'</h1><p>'+intro+'</p>']
 for session,items in groups.items():
  body.append('<article><h2>'+html.escape(session)+'</h2>')
  for r in items:body.append('<pre>'+html.escape(json.dumps(r,ensure_ascii=False,indent=2))+'</pre>')
  body.append('</article>')
 if not groups:body.append('<p>'+empty+'</p>')
 Path(output).write_text('\n'.join(body),encoding='utf-8');return {'conversation_tasks':len(groups),'reference_items':sum(map(len,groups.values())),'report':report}
def attach(config,platform,session,message,reference,file):
 config=Path(config).resolve();cfg=json.loads(config.read_text(encoding='utf-8'));root=(config.parent/cfg['output']).resolve();manifest=archive.load_manifest(root);entry=next((e for e in manifest['sessions'].values() if e['source']==platform and e['id']==session),None)
 if not entry:raise ValueError('Unknown platform/session')
 thread=json.loads((root/entry['current']/'source.json').read_text(encoding='utf-8'));m=next((m for m in thread['messages'] if m.get('id')==message),None)
 if not m:raise ValueError('Unknown public message')
 ref=next((r for r in m.get('assets',[]) if r.get('id')==reference),None)
 if ref is None:raise ValueError('Unknown reference; do not guess image positions')
 roots=[(config.parent/p).resolve() for p in cfg.get('allowed_roots',[])]
 if not roots:raise ValueError('Configure an incoming allowed_root first')
 source=Path(file).resolve();data=source.read_bytes();incoming=roots[0];incoming.mkdir(parents=True,exist_ok=True);destination=incoming/(hashlib.sha256(data).hexdigest()+source.suffix.lower());archive.immutable(destination,data);ref.update(local_path=str(destination),manual_identity_status='unverified_user_supplied',manual_original_name=source.name)
 with tempfile.TemporaryDirectory() as folder:
  p=Path(folder)/'handoff.json';p.write_text(json.dumps([thread],ensure_ascii=False),encoding='utf-8');result=archive.ingest(config,p)
 return {'import':result,'identity_verified':False,'original_file_deleted':False}
def main():
 import sys
 if sys.argv[1:2]==['douyin']:
  from .douyin import main as douyin
  del sys.argv[1]
  return douyin()
 if sys.argv[1:2]==['capture']:
  from .capture import main as capture
  del sys.argv[1]
  return capture()
 if sys.argv[1:2]==['recover']:
  from .recover import main as run_recover
  del sys.argv[1]
  return run_recover()
 if sys.argv[1:2]==['context']:
  from .context import main as run_context
  del sys.argv[1]
  return run_context()
 p=argparse.ArgumentParser(prog='memoswitch',epilog='Additional commands: douyin --help, capture --help, context --help, recover --help');s=p.add_subparsers(dest='action',required=True)
 init=s.add_parser('init');init.add_argument('--workspace',required=True)
 takeout=s.add_parser('import-takeout',help='Read Gemini Apps activity from one or more Google Takeout ZIP parts')
 takeout.add_argument('--source',nargs='+',required=True)
 takeout.add_argument('--output',required=True,help='New private output directory')
 n=s.add_parser('normalize');n.add_argument('--adapter',required=True,choices=['normalized','codex-rollout','chatgpt-export','claude-export']);n.add_argument('--source',required=True);n.add_argument('--output',required=True)
 i=s.add_parser('ingest');i.add_argument('--config',required=True);i.add_argument('--source',required=True)
 r=s.add_parser('report');r.add_argument('--archive',required=True);r.add_argument('--html');r.add_argument('--lang',choices=['zh-CN','en'],default='zh-CN')
 a=s.add_parser('attach');a.add_argument('--config',required=True);a.add_argument('--platform',required=True);a.add_argument('--session',required=True);a.add_argument('--message',required=True);a.add_argument('--reference',required=True);a.add_argument('--file',required=True)
 w=s.add_parser('wiki-plan');w.add_argument('--archive',required=True)
 w.add_argument('--pending-only',action='store_true',help='Reuse intact drafts and accepted results for the same source and prompt')
 w=s.add_parser('wiki-import');w.add_argument('--archive',required=True);w.add_argument('--response',required=True)
 w=s.add_parser('wiki-review');w.add_argument('--archive',required=True);w.add_argument('--revision',required=True);w.add_argument('--decision',required=True,choices=['accepted','rejected']);w.add_argument('--reason',required=True)
 for name in ('window','sync'):
  cmd=s.add_parser(name,help='Plan or import a bounded collection window')
  cmd.add_argument('--config',required=True);cmd.add_argument('--platform',required=True)
  cmd.add_argument('--start');cmd.add_argument('--end',required=name=='sync')
  if name=='sync':
   cmd.add_argument('--source',required=True);cmd.add_argument('--complete-window',action='store_true',help='Confirm the source enumerated the entire requested interval')
 args=p.parse_args()
 if args.action=='import-takeout':
  from .takeout import import_parts
  emit(import_parts(args.source,args.output))
  return
 if args.action in ('window','sync'):
  from .window import collect
  emit(collect(args.config,args.platform,args.start,args.end,getattr(args,'source',None),getattr(args,'complete_window',False)))
  return
 if args.action=='init':emit(initialize(args.workspace))
 elif args.action=='normalize':
  source=Path(args.source);rows=normalize(source,args.adapter);target=Path(args.output)
  if target.exists():raise ValueError('Use a new normalized output path; original inputs are not overwritten')
  provenance={'filename':source.name,'sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'original_input_not_copied':True,'adapter':args.adapter}
  for row in rows:row['adapter_input_provenance']=provenance
  target.parent.mkdir(parents=True,exist_ok=True);target.write_text(json.dumps({'threads':rows,'input_provenance':provenance},ensure_ascii=False,indent=2),encoding='utf-8');emit({'sessions':len(rows),'public_messages':sum(len(t['messages']) for t in rows),'note':'Original input remains at its original location; internal logs/reasoning are not copied.'})
 elif args.action=='ingest':emit(archive.ingest(args.config,args.source))
 elif args.action=='report':emit(handoff(args.archive,args.html,args.lang) if args.html else archive.report(Path(args.archive)))
 elif args.action=='attach':emit(attach(args.config,args.platform,args.session,args.message,args.reference,args.file))
 elif args.action=='wiki-plan':emit(wiki.plan(args.archive,pending_only=args.pending_only))
 elif args.action=='wiki-import':
  response=json.loads(Path(args.response).read_text(encoding='utf-8'))
  emit(wiki.import_batch(args.archive,response) if isinstance(response,list) else wiki.import_draft(args.archive,response))
 elif args.action=='wiki-review':emit(wiki.review(args.archive,args.revision,args.decision,args.reason))
