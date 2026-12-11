"""Immutable CPU checkpoints plus one atomically replaced committed-head file.

Single session writer. Competing/stale publishers fail closed. A crash before
head publication leaves an unreferenced checkpoint, never a false commit.
"""
import hashlib
import json
import os
import tempfile
from pathlib import Path
import numpy as np
from transaction_runner import atomic_report
from writer_lock import exclusive_writer

def digest(path):
    with Path(path).open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def sync_directory(path):
    # Windows does not support POSIX directory fsync. File data are flushed.
    if os.name=='posix':
        fd=os.open(path,os.O_RDONLY)
        try: os.fsync(fd)
        finally: os.close(fd)

class CheckpointStore:
    def __init__(self, root):
        self.root=Path(root); self.root.mkdir(parents=True,exist_ok=True)
        self.head=self.root/'head.json'; self.lock=self.root/'.writer-lock'

    def read_head(self):
        return json.loads(self.head.read_text(encoding='utf-8')) if self.head.exists() else None

    def _write(self,state):
        fd,tmp=tempfile.mkstemp(dir=self.root,prefix='.checkpoint-',suffix='.npz')
        try:
            with os.fdopen(fd,'wb') as f:
                np.savez(f,**state); f.flush(); os.fsync(f.fileno())
            sha=digest(tmp); path=self.root/(sha+'.npz')
            if path.exists():
                if digest(path)!=sha: raise ValueError('corrupt existing checkpoint')
            else: os.replace(tmp,path)
            sync_directory(self.root)
            return sha
        finally: Path(tmp).unlink(missing_ok=True)

    # Full snapshots remain readable. Sparse deltas reference immutable hashes.
    # Periodic full snapshots bound the cost and length of recovery chains.
    _DELTA = '__sharp2_delta_v1__'
    _INTERVAL = 8

    def _read(self,sha):
        if not isinstance(sha,str) or len(sha)!=64 or any(c not in '0123456789abcdef' for c in sha): raise ValueError('invalid checkpoint ID')
        path=self.root/(sha+'.npz')
        if digest(path)!=sha: raise ValueError('checkpoint integrity failure')
        with np.load(path,allow_pickle=False) as archive: return {k:archive[k] for k in archive.files}

    def load(self,sha):
        chain=[]; seen=set()
        while True:
            if sha in seen or len(chain)>=self._INTERVAL:
                raise ValueError('invalid checkpoint delta chain')
            seen.add(sha); state=self._read(sha)
            if self._DELTA not in state: break
            base=state[self._DELTA]; keys=state.get('keys')
            if base.shape!=() or base.dtype.kind!='U' or keys is None or keys.ndim!=1 or keys.dtype.kind!='U' or len(set(keys.tolist()))!=len(keys):
                raise ValueError('invalid delta metadata')
            if set(state)!={self._DELTA,'keys'}|{name+str(i) for i in range(len(keys)) for name in ('rows_','values_')}:
                raise ValueError('invalid delta fields')
            chain.append(state); sha=str(base.item())
        for delta in reversed(chain):
            for i,key in enumerate(delta['keys'].tolist()):
                rows=delta['rows_'+str(i)]; values=delta['values_'+str(i)]
                if key=='ids' or key not in state or state[key].ndim==0 or rows.ndim!=1 or rows.dtype!=np.int64 or not len(rows) or np.any(rows<0) or np.any(rows>=len(state[key])) or np.any(rows[1:]<=rows[:-1]) or values.dtype!=state[key].dtype or values.shape!=(len(rows),)+state[key].shape[1:]:
                    raise ValueError('invalid delta patch')
                state[key][rows]=values
        return state

    def _write_revision(self,state,old,revision):
        if self._DELTA in state: raise ValueError('reserved checkpoint attribute')
        if old is None or revision%self._INTERVAL==0 or 'ids' not in state:
            return self._write(state)
        base_sha=old['current_checkpoint']; previous=self.load(base_sha)
        if set(previous)!=set(state) or not np.array_equal(previous.get('ids'),state['ids']):
            return self._write(state)
        delta={self._DELTA:np.array(base_sha)}; keys=[]; size=0
        total=sum(v.nbytes for v in state.values())
        for key,value in state.items():
            old_value=previous[key]
            if value.shape!=old_value.shape or value.dtype!=old_value.dtype or value.ndim==0 or not len(value):
                return self._write(state)
            # Compare exact bytes, including signed zeros. Limit delta to
            # same topology and unchanged ordering; topology uses full state.
            a=np.ascontiguousarray(value).view(np.uint8).reshape(len(value),-1)
            b=np.ascontiguousarray(old_value).view(np.uint8).reshape(len(value),-1)
            rows=np.flatnonzero(np.any(a!=b,axis=1)).astype(np.int64)
            if not len(rows): continue
            if key=='ids': return self._write(state)
            vals=value[rows]; size+=rows.nbytes+vals.nbytes
            if size+4096>=total*.5: return self._write(state)
            i=len(keys); keys.append(key); delta['rows_'+str(i)]=rows; delta['values_'+str(i)]=vals
        if not keys: return base_sha
        delta['keys']=np.array(keys)
        return self._write(delta)

    def load_revision(self,revision):
        if type(revision) is not int or revision<0: raise ValueError('invalid revision')
        head=self.read_head()
        if head is None or str(revision) not in head['revisions']: raise ValueError('unknown revision')
        return self.load(head['revisions'][str(revision)])

    def publish(self,state,metadata,*,expected,reuse_current=False):
        with exclusive_writer(self.lock):
            old=self.read_head()
            if old!=expected: raise RuntimeError('stale checkpoint head')
            record=dict(metadata)
            if reuse_current and old is None: raise ValueError('no checkpoint to reuse')
            record['current_checkpoint']=old['current_checkpoint'] if reuse_current else self._write_revision(state,old,record['revision'])
            record['original_checkpoint']=old['original_checkpoint'] if old else record['current_checkpoint']
            revisions=dict(old['revisions']) if old else {}
            revision=str(record['revision'])
            if revision in revisions and revisions[revision]!=record['current_checkpoint']: raise ValueError('revision identity mismatch')
            revisions[revision]=record['current_checkpoint']; record['revisions']=revisions
            atomic_report(self.head,record)
            # After replace, commit is visible. Directory flush is best effort here:
            # do not report rollback if the pointer has already changed.
            try: sync_directory(self.root)
            except OSError: pass
            return record
