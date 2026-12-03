
from pathlib import Path
import json
import os
from hashlib import sha256
import tempfile

def content_key(content):
    if not content or not isinstance(content.get('title'),str)or not content['title'].strip():return None
    kind=content.get('kind')or'content'
    identity=content.get('variant_id')or content.get('event_id')or content['title']
    return json.dumps([kind,identity],ensure_ascii=False,separators=(',',':'))


class NoteStore:
    def __init__(self,folder):self.folder=Path(folder);self.save_warning=None
    def path(self,key):return self.folder/(sha256(key.encode()).hexdigest()+'.md')
    def read(self,key):
        p=self.path(key)
        if p.is_symlink():raise ValueError('笔记文件为链接，请人工检查。')
        raw=p.read_bytes()if p.exists()else b''
        return raw.decode('utf8'),sha256(raw).hexdigest()
    def save(self,key,text,expected):
        from rouge.platform.persistence_install import record_save_lock
        raw=text.encode('utf8');destination=self.path(key);self.save_warning=None;published=False
        self.folder.mkdir(parents=True,exist_ok=True)
        try:
            with record_save_lock(destination):
                _,current=self.read(key)
                if current!=expected:raise ValueError('笔记已被其他窗口或软件修改；为保留双方内容，本次未覆盖。')
                fd,name=tempfile.mkstemp(prefix='.note-',dir=self.folder)
                try:
                    with os.fdopen(fd,'wb')as f:f.write(raw);f.flush();os.fsync(f.fileno())
                    # Other software may not participate in our save lock.
                    # Check again after preparing bytes; do not claim an OS-wide CAS.
                    if self.read(key)[1]!=expected:raise ValueError('笔记在保存期间被修改；本次未覆盖，编辑内容仍保留。')
                    os.replace(name,destination);published=True
                finally:
                    try:Path(name).unlink(missing_ok=True)
                    except OSError:
                        if published:self.save_warning='内容已保存，但一份临时副本未能清理。'
        except OSError:
            if not published:raise
            self.save_warning='内容已保存，但保存占用标记未能清理；后续保存可能需要先处理占用。'
        return sha256(raw).hexdigest()
