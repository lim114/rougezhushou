
from pathlib import Path
import json
import os
import re
from hashlib import sha256
import tempfile

def _regular(path):
    path=Path(path)
    if path.is_symlink():raise ValueError('笔记位置为链接，未自动读取或覆盖。')
    if any(p.is_symlink()for p in path.parents):raise ValueError('笔记目录为链接，未自动读取或覆盖。')
    return path


class NoteLibrary:
    def __init__(self,folder):self.folder=Path(folder);self.issues=[]
    def records(self):
        _regular(self.folder)
        if self.folder.exists()and not self.folder.is_dir():raise ValueError('笔记目录不可用，原件未改动。')
        notes={};self.issues=[]
        from rouge.storage.note_store import content_key
        for path in sorted(self.folder.glob('*.meta.json')):
            try:
                value=json.loads(_regular(path).read_text('utf8'))
                if not isinstance(value,dict)or value.get('schema')!='player-note-context-v1':raise ValueError('场景标签格式无法核对。')
                content=value.get('content')
                if not isinstance(content,dict):raise ValueError('缺少场景标签。')
                key=content_key(content)
                if key is None or path.name!=sha256(key.encode()).hexdigest()+'.meta.json':raise ValueError('场景身份无法核对。')
                notes[key]={'content':content}
            except(OSError,ValueError):self.issues.append(path.name)
        return notes
    def record(self,content):
        from rouge.storage.note_store import content_key
        if not isinstance(content,dict):raise ValueError('笔记场景未确认。')
        key=content_key(content)
        if key is None:raise ValueError('笔记场景未确认。')
        saved={k:content[k]for k in('kind','title','variant_id','event_id')if k in content}
        destination=_regular(self.folder/(sha256(key.encode()).hexdigest()+'.meta.json'))
        if destination.exists():
            prior=json.loads(destination.read_text('utf8'))
            if not isinstance(prior,dict)or prior.get('schema')!='player-note-context-v1'or not isinstance(prior.get('content'),dict)or content_key(prior['content'])!=key:raise ValueError('旧场景标签无法核对，未覆盖。')
        self.folder.mkdir(parents=True,exist_ok=True);_regular(self.folder);raw=(json.dumps({'schema':'player-note-context-v1','content':saved},ensure_ascii=False,indent=2)+'\n').encode()
        fd,name=tempfile.mkstemp(prefix='.index-',dir=self.folder)
        try:
            with os.fdopen(fd,'wb')as f:f.write(raw);f.flush();os.fsync(f.fileno())
            _regular(destination)
            if destination.exists():os.replace(name,destination)
            else:os.link(name,destination)
        finally:
            Path(name).unlink(missing_ok=True)
    def rows(self,query=''):
        indexed=self.records();result=[];seen=set();q=query.strip().casefold()
        for key,row in indexed.items():
            path=_regular(self.folder/(sha256(key.encode()).hexdigest()+'.md'))
            if not path.is_file():continue
            seen.add(path.name)
            try:text=path.read_text('utf8')
            except(OSError,UnicodeError):self.issues.append(path.name);continue
            title=row['content']['title']
            if q and q not in(title+' '+text).casefold():continue
            result.append({'title':title,'key':key,'content':row['content'],'text':text,'path':path,'legacy':False})
        if self.folder.is_dir():
            for path in sorted(self.folder.glob('*.md')):
                if path.name in seen or not re.fullmatch(r'[0-9a-f]{64}\.md',path.name):continue
                try:_regular(path);text=path.read_text('utf8')
                except(OSError,ValueError):self.issues.append(path.name);continue
                if q and q not in text.casefold():continue
                result.append({'title':'旧笔记（场景标签未记录）','key':None,'content':None,'text':text,'path':path,'legacy':True})
        return result
