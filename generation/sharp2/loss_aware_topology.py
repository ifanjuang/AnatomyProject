"""Bounded sequential local topology decisions, full-scene paired evaluation.
No prediction of novel views, no claim of global budget optimality.
"""
import numpy as np
from gaussian_store import GaussianStore
from transaction_core import Rule
from transaction_session import TransactionSession


def optimize_local(state, parent_ids, propose, fit, evaluator, checkpoint_dir, *, budget, child_cost=1e-8, min_gain=1e-10, refine=None):
    """Compare a color-only parent and fitted topology alternatives on Rn.
    propose(current,row,next_id,remaining) yields (profile,patch).
    Cost is an absolute foreground MSE penalty per added primitive. Each
    decision is re-rendered on commit; all guards retain the original R0.
    """
    if type(budget) is not int or budget<0 or not np.isfinite(child_cost) or child_cost<0 or not np.isfinite(min_gain) or min_gain<=0:raise ValueError('invalid local budget or cost')
    parents=np.asarray(parent_ids)
    if parents.ndim!=1 or (len(parents) and parents.dtype.kind not in 'iu') or len(np.unique(parents))!=len(parents) or not np.isin(parents,state['ids']).all():raise ValueError('invalid parent selection')
    rules={k:Rule('min',v,v) for k,v in dict(mse=0.,mae=.0005,gradient_mae=.001,depth_fixed_log_error=.001,gaussian_count=budget).items()}
    session=TransactionSession(state,evaluator,rules,checkpoint_dir=checkpoint_dir,coverage_tolerance=.002,tile_mse_tolerance=.0005,tile_depth_tolerance=.003)
    next_id=int(state['ids'].max())+1;history=[];added=0;commits=0
    for parent in parents:
        current=session.snapshot();row=int(np.flatnonzero(current['ids']==parent)[0]);remaining=budget-added
        colors,info=fit(current,[row]);p=dict(ids=current['ids'][[row]],attributes=dict(colors=colors))
        alternatives=[];best=None;best_split=None
        def consider(profile,patch,info,extra):
            nonlocal best,best_split
            preview=session.preview_patch(patch,objective='mse',min_gain=min_gain)
            utility=preview['gain']-child_cost*extra
            record=dict(profile=profile,added_count=extra,utility=utility,preview=preview,fit=info)
            # Keep reports bounded: tile metrics are in the checkpoint for accepted decisions.
            record['preview']['metrics']={k:v for k,v in preview['metrics'].items() if not k.startswith('tile_')}
            alternatives.append(record)
            if preview['admissible'] and utility>=min_gain and (best is None or (utility,-extra)>(best[0],-best[1])):
                best=(utility,extra,profile,patch)
            if extra and preview['admissible'] and (best_split is None or utility>best_split[0]):
                best_split=(utility,extra,profile,patch)
        consider('parent-color',p,info,0)
        if remaining:
            for profile,patch in propose(current,row,next_id,remaining):
                extra=len(patch['add']['ids'])-len(patch['remove'])
                if extra<=0 or extra>remaining or not np.array_equal(patch['remove'],current['ids'][[row]]):raise ValueError('invalid local topology proposal')
                trial=GaussianStore(current).candidate(remove=patch['remove'],add=patch['add']).snapshot()
                rows=np.flatnonzero(np.isin(trial['ids'],patch['add']['ids']))
                if not np.array_equal(trial['ids'][rows],patch['add']['ids']):raise ValueError('child ordering mismatch')
                colors,info=fit(trial,rows);patch=dict(patch,add=dict(patch['add'],colors=colors))
                consider(profile,patch,info,extra)
        if refine is not None:
            # Refine the recolored parent and the strongest admissible split.
            # Keep their unmodified alternatives in the competition.
            seeds=[('parent-color',p,0)]
            if best_split is not None:seeds.append((best_split[2],best_split[3],best_split[1]))
            for profile,patch,extra in seeds:
                args={k:v for k,v in patch.items() if k!='parents'}
                trial=GaussianStore(current).candidate(**args).snapshot()
                rows=np.flatnonzero(np.isin(trial['ids'],patch['add']['ids'] if extra else patch['ids']))
                for name,attrs,report in refine(trial,rows):
                    proposal=(dict(patch,add=dict(patch['add'],**attrs)) if extra else dict(patch,attributes=attrs))
                    consider(profile+'-geometry-'+name,proposal,report,extra)
        result=None;chosen='keep'
        if best is not None:
            utility,extra,profile,patch=best
            # Recheck at commit, including the price of extra primitives and
            # the utility of all admissible competing proposals.
            competitor=max((r['utility'] for r in alternatives if r['preview']['admissible'] and r['profile']!=profile),default=0.)
            required=child_cost*extra+max(min_gain,competitor-1e-12)
            result=session.attempt_patch(lambda _:patch,objective='mse',min_gain=required,strengths=(1.,))
            if result['status']=='accepted':
                chosen=profile;added+=extra;commits+=1
                if extra:next_id=int(patch['add']['ids'].max())+1
        history.append(dict(parent_id=int(parent),selected=chosen,remaining_before=remaining,alternatives=alternatives,commit=result))
    return session.snapshot(),dict(status='accepted' if commits else 'rollback',selected_proposal=None,selected_profile='loss-aware-local' if commits else None,method='sequential_local_mse_utility_v2_geometry' if refine is not None else 'sequential_local_mse_utility_v1',budget=budget,added_count=added,child_cost=child_cost,min_gain=min_gain,commits=commits,decisions=history)
