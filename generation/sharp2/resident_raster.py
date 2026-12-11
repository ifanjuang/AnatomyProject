"""Resident fixed-geometry raster evaluation for Direct GS.

The CPU transaction session remains authoritative. This cache is not a GPU
transaction store: every render synchronizes its mutable attributes from the
candidate and can safely overwrite a rejected trial on the next invocation.
"""
import numpy as np

class ResidentAttributes:
    def __init__(self, state, torch, device, *, sparse_fraction=.25):
        if not 0 < sparse_fraction <= 1:
            raise ValueError('invalid sparse fraction')
        self.torch, self.device, self.sparse_fraction = torch, device, sparse_fraction
        self.keys = ('means','quats','scales','opacities','colors')
        self.cpu = {k:np.array(state[k],copy=True) for k in ('ids',)+self.keys}
        self.gpu = {k:torch.tensor(self.cpu[k],dtype=torch.float32,device=device) for k in self.keys}
        self.valid = True
        self.uploaded_bytes = sum(self.cpu[k].size*4 for k in self.keys)
        self.last_upload_bytes = self.uploaded_bytes

    def sync(self, state):
        # Reject geometry/topology edits instead of accidentally rendering stale geometry.
        for k in ('ids','means','quats','scales'):
            if not np.array_equal(state[k],self.cpu[k]):
                raise ValueError('resident renderer requires fixed geometry: '+k)
        self.last_upload_bytes = 0
        if not self.valid:
            raise RuntimeError('resident cache invalidated; recreate after transfer failure')
        try:
            with self.torch.no_grad():
                for k in ('opacities','colors'):
                    v = np.asarray(state[k]); old = self.cpu[k]
                    if v.shape != old.shape or v.dtype != old.dtype or not np.isfinite(v).all():
                        raise ValueError('invalid resident attribute '+k)
                    changed = v != old
                    if changed.ndim > 1: changed = changed.any(axis=1)
                    idx = np.flatnonzero(changed)
                    if not len(idx): continue
                    if len(idx) <= len(v)*self.sparse_fraction:
                        j = self.torch.as_tensor(idx,device=self.device,dtype=self.torch.long)
                        values = self.torch.tensor(v[idx],device=self.device,dtype=self.torch.float32)
                        self.gpu[k].index_copy_(0,j,values)
                        self.last_upload_bytes += values.numel()*4 + j.numel()*8
                    else:
                        values = self.torch.tensor(v,device=self.device,dtype=self.torch.float32)
                        self.gpu[k].copy_(values)
                        self.last_upload_bytes += values.numel()*4
                    old[idx] = v[idx]
                self.uploaded_bytes += self.last_upload_bytes
            return tuple(self.gpu[k] for k in self.keys)
        except BaseException:
            self.valid = False
            raise
