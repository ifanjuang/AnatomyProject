"""Canonical CPU Gaussian buffers. Copy-on-write for attribute updates.

Physical scales, unit WXYZ quaternions, linear opacity. Stable non-negative
integer IDs; deleted IDs cannot be reused within a store lineage.
"""
from contextlib import contextmanager
import numpy as np

class GaussianStore:
    def __init__(self, buffers):
        self._data = {k: np.array(v, copy=True) for k,v in buffers.items()}
        self.validate(self._data)
        self._high_water = int(self._data['ids'].max())
        self._lookup=None

    @staticmethod
    def validate(d):
        if not {'ids','means','scales','quats','opacities'} <= d.keys():
            raise ValueError('missing Gaussian attributes')
        ids=d['ids']; n=len(ids) if ids.ndim else 0
        if ids.ndim!=1 or ids.dtype.kind not in 'iu' or np.unique(ids).size!=n or n==0 or np.any(ids<0):
            raise ValueError('invalid Gaussian IDs')
        for k,v in d.items():
            if not isinstance(k,str) or not k or v.ndim==0 or len(v)!=n or v.dtype.kind not in 'fiu' or not np.isfinite(v).all():
                raise ValueError('invalid attribute '+str(k))
        for k,shape in [('means',(n,3)),('scales',(n,3)),('quats',(n,4)),('opacities',(n,))]:
            if d[k].shape!=shape or d[k].dtype.kind!='f': raise ValueError('invalid '+k)
        if np.any(d['scales']<=0) or np.any((d['opacities']<0)|(d['opacities']>1)) or not np.allclose(np.linalg.norm(d['quats'],axis=1),1,atol=1e-5,rtol=0):
            raise ValueError('invalid physical Gaussian parameters')
        if 'colors' in d and (d['colors'].shape!=(n,3) or d['colors'].dtype.kind!='f' or np.any((d['colors']<0)|(d['colors']>1))):
            raise ValueError('invalid normalized RGB attribute')

    def snapshot(self):
        return {k:v.copy() for k,v in self._data.items()}

    def _indices(self, ids, *, allow_empty=False):
        ids=np.asarray(ids)
        if ids.ndim!=1 or (len(ids)==0 and not allow_empty) or (len(ids) and (ids.dtype.kind not in 'iu' or np.unique(ids).size!=len(ids) or np.any(ids<0))):
            raise ValueError('invalid patch IDs')
        if not len(ids): return np.empty(0,dtype=np.intp)
        native=self._data['ids']; limits=np.iinfo(native.dtype)
        if int(ids.max())>limits.max: raise ValueError('unknown patch IDs')
        ids=ids.astype(native.dtype,copy=False)
        if self._lookup is None:
            if np.all(native[:-1]<native[1:]): self._lookup=(None,native)
            else:
                order=np.argsort(native); self._lookup=(order,native[order])
        order,sorted_ids=self._lookup; pos=np.searchsorted(sorted_ids,ids)
        if np.any(pos>=len(sorted_ids)) or not np.array_equal(sorted_ids[pos],ids): raise ValueError('unknown patch IDs')
        return pos if order is None else order[pos]

    def candidate(self, ids=(), attributes=None, *, remove=(), add=None):
        """Return an isolated store logically; untouched arrays are shared privately.

        Topology edits allocate full new arrays. Updates copy only changed columns.
        No array references are exposed by the public snapshot API.
        """
        attributes={} if attributes is None else attributes
        idx=self._indices(ids,allow_empty=True); deleted=self._indices(remove,allow_empty=True)
        if bool(len(idx))!=bool(attributes) or np.intersect1d(idx,deleted).size:
            raise ValueError('empty or overlapping patch')
        if not attributes and not len(deleted) and add is None: raise ValueError('empty patch')
        result=dict(self._data); high=self._high_water
        for k,v in attributes.items():
            if k=='ids' or k not in result: raise ValueError('invalid patch attribute')
            v=np.asarray(v)
            if v.shape!=(len(idx),)+result[k].shape[1:] or v.dtype!=result[k].dtype: raise ValueError('patch shape or dtype mismatch')
            result[k]=result[k].copy(); result[k][idx]=v
        if add is not None:
            if set(add)!=set(result): raise ValueError('topology attributes mismatch')
            add={k:np.asarray(v) for k,v in add.items()}; self.validate(add)
            for k,v in add.items():
                if v.dtype!=result[k].dtype or v.shape[1:]!=result[k].shape[1:]: raise ValueError('topology shape or dtype mismatch')
            if int(add['ids'].min())<=high: raise ValueError('new IDs must exceed lineage high-water mark')
            high=int(add['ids'].max())
        if len(deleted) or add is not None:
            keep=np.ones(len(result['ids']),bool); keep[deleted]=False
            result={k:(np.concatenate((v[keep],add[k]),axis=0) if add is not None else v[keep]) for k,v in result.items()}
        self.validate(result)
        out=object.__new__(GaussianStore); out._data=result; out._high_water=high; out._lookup=None if len(deleted) or add is not None else self._lookup
        return out

    @contextmanager
    def _sparse_trial(self, ids, attributes):
        """Private exclusive-owner transaction, retaining only modified rows.

        The session holds its lock, and renders from defensive copies. Do not
        call on a store whose private buffers are shared with other live stores.
        """
        idx=self._indices(ids)
        if not attributes: raise ValueError('empty patch')
        rows={k:v[idx] for k,v in self._data.items()}
        undo={}; updates={}
        for k,v in attributes.items():
            if k=='ids' or k not in rows: raise ValueError('invalid patch attribute')
            v=np.asarray(v)
            if v.shape!=rows[k].shape or v.dtype!=rows[k].dtype: raise ValueError('patch shape or dtype mismatch')
            undo[k]=rows[k]; updates[k]=v.copy(); rows[k]=updates[k]
        self.validate(rows)
        keep=False
        def commit():
            nonlocal keep
            keep=True
        try:
            for k,v in updates.items(): self._data[k][idx]=v
            yield self,commit
        finally:
            if not keep:
                for k,v in undo.items(): self._data[k][idx]=v

    def patched(self, ids, attributes):
        return self.candidate(ids,attributes).snapshot()
