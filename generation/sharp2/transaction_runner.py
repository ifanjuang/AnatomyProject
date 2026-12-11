"""Paired candidate evaluation with immutable inputs and atomic audit publication."""
import copy
import hashlib
import json
import os
import tempfile
from pathlib import Path
import numpy as np
from transaction_core import TransactionCore
from render_metrics import measure


def contract_id(camera, options, target, mask, depth=None):
    h=hashlib.sha256(json.dumps({'camera':camera,'options':options},sort_keys=True,allow_nan=False).encode())
    for value in (target,mask,depth):
        if value is None:
            h.update(b'none'); continue
        a=np.ascontiguousarray(value)
        h.update(str((a.shape,a.dtype.str)).encode()); h.update(memoryview(a).cast('B'))
    return h.hexdigest()


def atomic_report(path, report):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.'+path.name)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            json.dump(report,f,indent=2,allow_nan=False); f.flush(); os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)


def run(reference, propose, evaluate, rules, *, contract, strengths=(1.,.5,.25,.125), report_path=None):
    """Legacy one-shot API; proposal/evaluator receive defensive copies.
    Use TransactionSession for canonical arrays, persistent R0 and checkpoints.

    This is a functional transaction, not an in-place buffer undo mechanism.
    """
    if not strengths or any(not 0<s<=1 for s in strengths): raise ValueError('invalid strengths')
    baseline=evaluate(copy.deepcopy(reference))
    gate=TransactionCore(baseline,rules,contract_id=contract)
    report={'contract':contract,'baseline':dict(gate.original),'attempts':[],'status':'rollback'}
    accepted=reference
    for strength in strengths:
        isolated=copy.deepcopy(reference)
        candidate=propose(isolated,strength)
        if candidate is reference: raise ValueError('candidate aliases reference')
        metrics=evaluate(copy.deepcopy(candidate))
        reasons=gate.evaluate(metrics,contract_id=contract,revision=0)
        report['attempts'].append({'strength':strength,'metrics':dict(gate._snapshot(metrics)),'reasons':list(reasons)})
        if not reasons:
            gate.commit(metrics,contract_id=contract,revision=0)
            accepted=candidate; report['status']='accepted'; break
        del candidate
    if report_path is not None: atomic_report(report_path,report)
    return accepted,report
