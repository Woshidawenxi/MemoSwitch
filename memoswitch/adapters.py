"""Conservative offline adapters. Export field compatibility is fixture tested, not universal."""
import json,hashlib
from pathlib import Path

def generated(prefix,value):return prefix+'-'+hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:20]
def blocks(content,embedded=None):
 texts=[];assets=[]
 for c in content if isinstance(content,list) else [content]:
  if isinstance(c,str):texts.append(c)
  elif isinstance(c,dict):
   if c.get('type') in ('text','input_text','output_text') and isinstance(c.get('text'),str):texts.append(c['text'])
   elif c.get('content_type')=='text' and isinstance(c.get('text'),str):texts.append(c['text'])
   elif c.get('type') in ('image','input_image','image_url') or c.get('content_type') in ('image_asset_pointer','image'):
    url=c.get('asset_pointer') or c.get('image_url') or c.get('url')
    if embedded is not None and isinstance(url,str) and url.startswith('data:image/'):
     import base64,binascii
     header,_,encoded=url.partition(',')
     ext={'data:image/png;base64':'png','data:image/jpeg;base64':'jpg','data:image/webp;base64':'webp','data:image/gif;base64':'gif'}.get(header.lower())
     if ext:
      try:
       body=base64.b64decode(encoded,validate=True)
       if body:
        ident=generated('media-ref',c)
        embedded[ident]=body
        assets.append({'id':ident,'kind':'image','name':ident+'.'+ext})
        continue
      except binascii.Error:pass
    assets.append({'id':generated('media-ref',c),'kind':'image','name':'unresolved-image','url':url if isinstance(url,str) and not url.startswith('data:') else 'embedded-media-not-decoded','local_path':None})
 return '\n'.join(texts),assets

def codex_rollout(path,embedded=None):
 messages=[];thread_id=None;created=None;turn_id=None;ignored=0
 for ordinal,line in enumerate(Path(path).read_text(encoding='utf-8').splitlines()):
  try:e=json.loads(line)
  except ValueError:raise ValueError('Invalid JSONL at line '+str(ordinal+1))
  v=e.get('payload',{})
  if e.get('type')=='session_meta':
   thread_id=v.get('id') or thread_id
   created=v.get('timestamp') or e.get('timestamp')
  if e.get('type')=='turn_context':turn_id=v.get('turn_id')
  if e.get('type')!='response_item' or v.get('type')!='message' or v.get('role') not in ('user','assistant'):ignored+=1;continue
  phase=v.get('phase')
  if v.get('channel') in ('analysis','reasoning') or (v['role']=='assistant' and phase not in (None,'commentary','final','final_answer')):ignored+=1;continue
  parts=v.get('content',[])
  if v['role']=='assistant' and phase is None and not any(isinstance(part,dict) and part.get('type')=='output_text' for part in parts):ignored+=1;continue
  text,assets=blocks(parts,embedded)
  if text.lstrip().startswith(('<heartbeat>','<environment_context>','<external_codex_apps_','<in-app-browser-context')):ignored+=1;continue
  if not text and not assets:continue
  messages.append({'id':v.get('id') or generated('generated-message-id',[ordinal,text]),'role':v['role'],'text':text,'time':e.get('timestamp'),'time_source':'response_item.timestamp','turn_id':v.get('turn_id') or turn_id,'phase':phase,'assets':assets})
 return [{'id':thread_id or generated('generated-session-id',messages),'source':'codex','created_at':created,'title':Path(path).stem,'coverage':'available public messages from this local JSONL; branches/media completeness unknown','adapter_metadata':{'ignored_nonpublic_or_context_records':ignored},'messages':messages}]

def chatgpt_export(value):
 if not isinstance(value,list):raise ValueError('Expected a conversations JSON array')
 threads=[]
 for conversation in value:
  mapping=conversation.get('mapping')
  if not isinstance(mapping,dict):raise ValueError('Unsupported ChatGPT export shape: mapping object required')
  messages=[]
  for node_id,node in mapping.items():
   m=node.get('message') or {};role=m.get('author',{}).get('role');channel=m.get('channel')
   if role not in ('user','assistant') or channel in ('analysis','reasoning'):continue
   content=m.get('content') or {};text,assets=blocks(content.get('parts',[]))
   if not text and not assets and content.get('content_type') not in ('text',None):assets=[{'id':generated('unparsed-content',content),'kind':'file','name':'unparsed-export-content','url':'export-content-not-decoded'}]
   messages.append({'id':m.get('id') or node_id,'role':role,'text':text,'time':m.get('create_time'),'time_source':'message.create_time','turn_id':m.get('turn_id'),'assets':assets,'branch':{'node_id':node_id,'parent':node.get('parent'),'children':node.get('children',[])}})
  threads.append({'id':conversation.get('id') or conversation.get('conversation_id') or generated('generated-session-id',conversation),'source':'chatgpt','created_at':conversation.get('create_time'),'updated_at':conversation.get('update_time'),'title':conversation.get('title') or 'Untitled conversation','coverage':'all public-role nodes available in supplied mapping; alternative branches kept with node relations, not one chronological dialogue','messages':messages})
 return threads

def claude_export(value):
 if not isinstance(value,list):raise ValueError('Expected a conversations JSON array')
 threads=[]
 for c in value:
  if not isinstance(c.get('chat_messages'),list):raise ValueError('Unsupported Claude export shape: chat_messages list required')
  messages=[]
  for m in c['chat_messages']:
   role={'human':'user','user':'user','assistant':'assistant'}.get(m.get('sender'))
   if not role:continue
   text,assets=blocks(m.get('content',[]))
   if isinstance(m.get('text'),str):text=m['text']
   for ref in m.get('attachments',[])+m.get('files',[]):
    if isinstance(ref,dict):assets.append({'id':ref.get('id') or ref.get('uuid') or generated('attachment-ref',ref),'kind':'file','name':ref.get('file_name') or ref.get('name') or 'unresolved-file','url':ref.get('url'),'local_path':None})
   messages.append({'id':m.get('uuid') or m.get('id') or generated('generated-message-id',m),'role':role,'text':text,'time':m.get('created_at'),'time_source':'message.created_at','turn_id':m.get('turn_id'),'assets':assets})
  threads.append({'id':c.get('uuid') or c.get('id') or generated('generated-session-id',c),'source':'claude','created_at':c.get('created_at'),'updated_at':c.get('updated_at'),'title':c.get('name') or 'Untitled conversation','coverage':'public messages present in supplied export; original files and branches unverified','messages':messages})
 return threads

def normalize(path,adapter):
 if adapter=='codex-rollout':return codex_rollout(path)
 v=json.loads(Path(path).read_text(encoding='utf-8-sig'))
 if adapter=='chatgpt-export':return chatgpt_export(v)
 if adapter=='claude-export':return claude_export(v)
 if adapter=='normalized':
  rows=v if isinstance(v,list) else v.get('threads')
  if not isinstance(rows,list):raise ValueError('Expected threads array')
  for t in rows:
   if not t.get('id') or not isinstance(t.get('messages'),list):raise ValueError('Session identity and messages required')
   if any(m.get('role') not in ('user','assistant') or not isinstance(m.get('text',''),str) for m in t['messages']):raise ValueError('Only public user/assistant messages are accepted')
  return rows
 raise ValueError('Unknown adapter')
