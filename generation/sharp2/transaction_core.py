"""Conservative paired metric gate. Caller owns candidate isolation and publication."""
from dataclasses import dataclass
from math import isfinite
from types import MappingProxyType

@dataclass(frozen=True)
class Rule:
    direction: str
    step_loss: float
    total_loss: float
    def __post_init__(self):
        if self.direction not in ('min','max') or any(not isfinite(x) or x<0 for x in (self.step_loss,self.total_loss)):
            raise ValueError('invalid rule')

class TransactionCore:
    def __init__(self, baseline, rules, *, contract_id):
        if not contract_id or not rules:
            raise ValueError('fixed comparison contract and rules required')
        self.contract_id=contract_id
        self.rules=MappingProxyType(dict(rules))
        self.original=self._snapshot(baseline)
        self.current=self.original
        self.revision=0
    def _snapshot(self, metrics):
        out={}
        for key in self.rules:
            v=metrics.get(key)
            if v is None or isinstance(v,bool) or not isfinite(float(v)):
                raise ValueError(f'missing or invalid metric: {key}')
            out[key]=float(v)
        return MappingProxyType(out)
    def evaluate(self, metrics, *, contract_id, revision):
        if contract_id!=self.contract_id or revision!=self.revision:
            raise ValueError('comparison contract or revision mismatch')
        candidate=self._snapshot(metrics)
        reasons=[]
        for k,r in self.rules.items():
            sign=1 if r.direction=='min' else -1
            if sign*(candidate[k]-self.current[k])>r.step_loss: reasons.append(k+':step')
            if sign*(candidate[k]-self.original[k])>r.total_loss: reasons.append(k+':cumulative')
        return tuple(reasons)
    def commit(self, metrics, *, contract_id, revision):
        candidate=self._snapshot(metrics)
        reasons=self.evaluate(candidate,contract_id=contract_id,revision=revision)
        if not reasons:
            self.current=candidate
            self.revision+=1
        return reasons
