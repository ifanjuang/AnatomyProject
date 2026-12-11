"""Persistent transactional gate for CPU arrays and canonical Gaussian stores.

One session owns R0/Rn. Checkpoints publish state and decision together. CUDA
rendering may be supplied by a caller; this is not a GPU buffer manager.
"""
import copy
from contextlib import contextmanager, nullcontext
from dataclasses import asdict
import threading
import numpy as np
from transaction_core import TransactionCore, Rule
from transaction_runner import contract_id, atomic_report
from render_metrics import measure
from gaussian_store import GaussianStore
from checkpoint_store import CheckpointStore

class RasterEvaluator:
    def __init__(self, render, camera, options, target, mask, depth=None, *, tile_size=64, background=None):
        if type(tile_size) is not int or tile_size<1: raise ValueError('invalid tile size')
        self._render=render
        self._camera,self._options=copy.deepcopy((camera,options))
        self._target,self._mask,self._depth,self._background=[None if x is None else np.array(x,copy=True) for x in (target,mask,depth,background)]
        if self._background is not None and (self._background.shape!=self._mask.shape or self._background.dtype!=np.bool_ or np.any(self._background&self._mask)):
            raise ValueError('invalid background mask')
        self._tile_size=tile_size
        self.contract=contract_id(self._camera,dict(raster=self._options,tile_size=tile_size,background=None if background is None else contract_id({}, {}, self._background,self._mask)),self._target,self._mask,self._depth)

    def description(self):
        return copy.deepcopy(dict(camera=self._camera,options=self._options,tile_size=self._tile_size,contract=self.contract))

    def __call__(self,state):
        result=self._render(state,copy.deepcopy(self._camera),copy.deepcopy(self._options))
        if len(result) not in (3,4): raise ValueError("invalid raster result")
        rgb,alpha,depth=result[:3]
        rgb,alpha=np.asarray(rgb),np.asarray(alpha)
        if depth is not None: depth=np.asarray(depth)
        depth=depth if self._depth is not None else None
        out=measure(rgb,alpha,self._target,self._mask,depth=depth,target_depth=self._depth)
        h,w=self._mask.shape; tile=self._tile_size
        for y in range(0,h,tile):
            for x in range(0,w,tile):
                sl=np.s_[y:y+tile,x:x+tile]; m=self._mask[sl]; a=alpha[sl]; prefix=f'tile_{y}_{x}_'
                if m.any():
                    out[prefix+'alpha_mean']=float(a[m].mean())
                    out[prefix+'opaque_fraction']=float(np.mean(a[m]>=.95))
                    out[prefix+'mse']=float(np.mean((rgb[sl][m]-self._target[sl][m])**2,dtype=np.float64))
                    if self._depth is not None:
                        t=self._depth[sl]; d=depth[sl]; ref=m&np.isfinite(t)&(t>0)
                        if ref.any():
                            ok=ref&np.isfinite(d)&(d>0)&(a>1e-6)
                            out[prefix+'depth_valid_fraction']=float(ok.sum()/ref.sum())
                            out[prefix+'depth_fixed_log_error']=float((np.abs(np.log(d[ok].astype(np.float64))-np.log(t[ok].astype(np.float64))).sum()+int(ref.sum()-ok.sum()))/ref.sum())
                if self._background is not None and self._background[sl].any():
                    out[prefix+'background_alpha']=float(a[self._background[sl]].mean())
        if self._background is not None and self._background.any(): out['background_alpha']=float(alpha[self._background].mean())
        if 'ids' in state: out['gaussian_count']=len(state['ids'])
        out['buffer_bytes']=sum(a.nbytes for a in state.values())
        if len(result)==4:
            for k,v in result[3].items():
                if k not in ('render_ms','projected_gaussians','tile_intersections','peak_allocated_bytes') or not np.isfinite(v) or v<0: raise ValueError('invalid render diagnostic')
                out[k]=float(v)
        return out

def isolate(state):
    if not isinstance(state,dict) or not state: raise ValueError('expected nonempty array mapping')
    out={}
    for key,value in state.items():
        if not isinstance(key,str) or not isinstance(value,np.ndarray) or value.dtype.kind not in 'fiu' or not np.isfinite(value).all():
            raise ValueError('invalid numeric buffer: '+str(key))
        out[key]=value.copy()
    return out

class TransactionSession:
    def __init__(self,state,evaluator,rules,*,report_path=None,checkpoint_dir=None,coverage_tolerance=0.,tile_mse_tolerance=None,tile_depth_tolerance=None):
        if report_path is not None and checkpoint_dir is not None: raise ValueError('checkpoint head is the authoritative report')
        self._store=GaussianStore(state) if 'ids' in state else None
        self._state=None if self._store is not None else isolate(state)
        self._evaluate=evaluator; self._lock=threading.Lock(); self._history=[]; self._report_path=report_path
        self._checkpoint=CheckpointStore(checkpoint_dir) if checkpoint_dir is not None else None
        self._head=None; rules=dict(rules)
        baseline=evaluator(self._snapshot())
        self._baseline_diagnostics=self._diagnostics(baseline)
        if not np.isfinite(coverage_tolerance) or not 0<=coverage_tolerance<=1: raise ValueError("invalid coverage tolerance")
        if tile_mse_tolerance is not None and (not np.isfinite(tile_mse_tolerance) or tile_mse_tolerance<0): raise ValueError("invalid tile tolerance")
        if tile_depth_tolerance is not None and (not np.isfinite(tile_depth_tolerance) or tile_depth_tolerance<0): raise ValueError("invalid tile depth tolerance")
        for key in baseline:
            direction='max' if key.endswith(('alpha_mean','opaque_fraction','depth_valid_fraction')) else 'min' if key.endswith('background_alpha') else None
            if direction:
                if key in rules and rules[key].direction!=direction: raise ValueError('incorrect coverage direction')
                rules.setdefault(key,Rule(direction,coverage_tolerance,coverage_tolerance))
            elif key.startswith("tile_") and key.endswith("_mse") and tile_mse_tolerance is not None:
                rules.setdefault(key,Rule("min",tile_mse_tolerance,tile_mse_tolerance))
            elif key.startswith("tile_") and key.endswith("_depth_fixed_log_error") and tile_depth_tolerance is not None:
                rules.setdefault(key,Rule("min",tile_depth_tolerance,tile_depth_tolerance))
        self._gate=TransactionCore(baseline,rules,contract_id=evaluator.contract)
        if self._checkpoint:
            self._head=self._checkpoint.publish(self._buffers(),self._metadata(self._gate.current,0,[],self._store),expected=None)

    @staticmethod
    def _diagnostics(metrics):
        return {k:float(v) for k,v in metrics.items() if not k.startswith("tile_") and v is not None and np.isfinite(v)}

    def _buffers(self): return self._store._data if self._store is not None else self._state
    def _snapshot(self): return isolate(self._buffers())
    def snapshot(self):
        with self._lock: return self._snapshot()
    def _metadata(self,metrics,revision,history,store):
        g=self._gate
        return dict(schema_version=1,contract=g.contract_id,original=dict(g.original),current=dict(metrics),revision=revision,history=history,rules={k:asdict(v) for k,v in g.rules.items()},high_water=store._high_water if store is not None else None,baseline_diagnostics=self._baseline_diagnostics,comparison=self._evaluate.description() if hasattr(self._evaluate,"description") else None)

    @classmethod
    def resume(cls,checkpoint_dir,evaluator):
        checkpoint=CheckpointStore(checkpoint_dir); head=checkpoint.read_head()
        if not head or head.get('schema_version')!=1 or head['contract']!=evaluator.contract: raise ValueError('missing or incompatible checkpoint')
        if head['revisions'].get('0')!=head['original_checkpoint'] or head['revisions'].get(str(head['revision']))!=head['current_checkpoint']: raise ValueError('checkpoint revision map mismatch')
        original=checkpoint.load_revision(0); current=checkpoint.load(head['current_checkpoint'])
        obj=object.__new__(cls); obj._checkpoint=checkpoint; obj._head=head; obj._evaluate=evaluator; obj._report_path=None; obj._lock=threading.Lock()
        obj._store=GaussianStore(current) if 'ids' in current else None; obj._state=None if obj._store is not None else isolate(current)
        if obj._store is not None:
            GaussianStore.validate(original)
            if type(head['high_water']) is not int or head['high_water']<max(obj._store._high_water,int(original['ids'].max())): raise ValueError('invalid lineage high-water mark')
            obj._store._high_water=head['high_water']
        obj._history=head['history']; obj._baseline_diagnostics=head['baseline_diagnostics']; obj._gate=TransactionCore(head['original'],{k:Rule(**v) for k,v in head['rules'].items()},contract_id=evaluator.contract)
        obj._gate.current=obj._gate._snapshot(head['current']); obj._gate.revision=head['revision']
        if type(obj._gate.revision) is not int or obj._gate.revision<0 or obj._gate.revision!=sum(r['status']=='accepted' for r in obj._history): raise ValueError('invalid revision history')
        # Re-evaluate the exact persisted reference and state; refuse changed renderer/inputs.
        for buffers,expected in ((original,obj._gate.original),(current,obj._gate.current)):
            actual=obj._gate._snapshot(evaluator(isolate(buffers)))
            if any(not np.isclose(actual[k],expected[k],rtol=1e-6,atol=1e-8) for k in expected): raise ValueError('checkpoint metric mismatch')
        return obj

    def preview_attributes(self,ids,attributes,*,objective,min_gain):
        """Evaluate a continuous candidate without changing revision or checkpoint."""
        return self.preview_patch(dict(ids=ids,attributes=attributes),objective=objective,min_gain=min_gain)

    def preview_patch(self,patch,*,objective,min_gain):
        """Read-only topology/attribute trial under the same gate as commit."""
        with self._lock:
            if self._store is None or objective not in self._gate.rules or not np.isfinite(min_gain) or min_gain<=0:
                raise ValueError('invalid preview objective')
            args=dict(patch);parents=args.pop('parents',None)
            add=args.get('add');added=[] if add is None else [int(x) for x in add['ids']]
            if added:
                if not isinstance(parents,dict) or set(parents)!=set(added):raise ValueError('explicit parents required for each added ID')
                for group in parents.values():self._store._indices(group,allow_empty=True)
            elif parents:raise ValueError('parents supplied without additions')
            g=self._gate;candidate=self._store.candidate(**args)
            metrics=self._evaluate(candidate.snapshot())
            reasons=list(g.evaluate(metrics,contract_id=g.contract_id,revision=g.revision))
            sign=1 if g.rules[objective].direction=='max' else -1
            gain=sign*(float(metrics[objective])-g.current[objective])
            if gain<min_gain:reasons.append('insufficient_gain')
            return dict(admissible=not reasons,gain=gain,reasons=reasons,metrics=dict(g._snapshot(metrics)),revision=g.revision)

    def attempt(self,propose,*,objective,min_gain,strengths=(1.,.5,.25,.125)):
        if self._store is not None: raise ValueError('canonical Gaussians require attempt_patch')
        def trial(s): return nullcontext((isolate(propose(self._snapshot(),s)),lambda:None,{}))
        return self._attempt(trial,objective,min_gain,strengths)

    def attempt_patch(self,propose,*,objective,min_gain,strengths=(1.,.5,.25,.125)):
        """propose(strength) returns a patch; added IDs require explicit parent mapping.

        Small continuous patches use a row-level undo log. Topology changes and
        broad corrections use an isolated candidate store. Parents are existing
        IDs (including removed parents), or [] for an independently seeded GS.
        """
        if self._store is None: raise ValueError('canonical Gaussian store required')
        @contextmanager
        def trial(s):
            patch=dict(propose(s)); parents=patch.pop('parents',None)
            remove=patch.get('remove',()); add=patch.get('add'); ids=patch.get('ids',())
            topology=bool(len(remove)) or add is not None
            if topology:
                candidate=self._store.candidate(**patch)
                added=[] if add is None else [int(x) for x in np.asarray(add['ids'])]
                if added:
                    if not isinstance(parents,dict) or set(parents)!=set(added): raise ValueError('explicit parents required for each added ID')
                    for group in parents.values(): self._store._indices(group,allow_empty=True)
                elif parents: raise ValueError('parents supplied without additions')
                detail=dict(topology=dict(removed=[int(x) for x in remove],added=added,
                                          parents={str(k):[int(x) for x in v] for k,v in (parents or {}).items()}))
                yield candidate,lambda:None,detail
            elif parents is not None:
                raise ValueError('parents supplied without additions')
            elif set(patch)<= {'ids','attributes','remove','add'} and 0<len(ids)<=len(self._store._data['ids'])//4:
                with self._store._sparse_trial(ids,patch.get('attributes')) as (candidate,commit):
                    yield candidate,commit,dict(patch_mode='sparse_undo',modified=len(ids))
            else:
                yield self._store.candidate(**patch),lambda:None,dict(patch_mode='copy_on_write',modified=len(ids))
        return self._attempt(trial,objective,min_gain,strengths)

    def _attempt(self,trial,objective,min_gain,strengths):
        with self._lock:
            g=self._gate
            if objective not in g.rules or not np.isfinite(min_gain) or min_gain<=0: raise ValueError('positive objective gain required')
            if not strengths or any(not 0<s<=1 for s in strengths): raise ValueError('invalid strengths')
            trials=[]
            for s in strengths:
                with trial(s) as (candidate,commit,detail):
                    buffers=candidate._data if isinstance(candidate,GaussianStore) else candidate
                    m=self._evaluate(isolate(buffers))
                    reasons=list(g.evaluate(m,contract_id=g.contract_id,revision=g.revision))
                    sign=1 if g.rules[objective].direction=='max' else -1
                    if sign*(float(m[objective])-g.current[objective])<min_gain: reasons.append('insufficient_gain')
                    trials.append(dict(strength=s,metrics=dict(g._snapshot(m)),diagnostics=self._diagnostics(m),reasons=reasons,**detail))
                    if not reasons:
                        record=self._finish(candidate,m,objective,trials)
                        commit()
                        return record
            return self._finish(None,None,objective,trials)

    def _finish(self,accepted,metrics,objective,trials):
        g=self._gate
        revision=g.revision+int(accepted is not None)
        record=dict(revision=revision,objective=objective,attempts=trials,status='accepted' if accepted is not None else 'rollback')
        history=self._history+[record]
        returned=copy.deepcopy(record)
        store=accepted if isinstance(accepted,GaussianStore) else self._store
        if self._checkpoint:
            data=(accepted._data if isinstance(accepted,GaussianStore) else accepted) if accepted is not None else self._buffers()
            self._head=self._checkpoint.publish(data,self._metadata(g._snapshot(metrics) if accepted is not None else g.current,revision,history,store),expected=self._head,reuse_current=accepted is None)
        elif self._report_path is not None:
            atomic_report(self._report_path,self._metadata(g._snapshot(metrics) if accepted is not None else g.current,revision,history,store))
        if accepted is not None:
            g.commit(metrics,contract_id=g.contract_id,revision=g.revision)
            if isinstance(accepted,GaussianStore): self._store=accepted
            else: self._state=accepted
        self._history=history
        return returned
