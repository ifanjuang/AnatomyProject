"""Final paired transaction for the existing Direct GS HD worker.

The optimizer proposes colors/opacity. Geometry is frozen by construction.
The final evaluator uses the same fixed camera/masks and expected Z for every
trial. The GPU backend is injected so the decision path can be tested on CPU.
"""
import numpy as np
from transaction_core import Rule
from transaction_session import RasterEvaluator, TransactionSession

def validate_candidate(state, colors, opacity, render, camera, options, target,
                       foreground, background, depth, checkpoint_dir):
    colors=np.asarray(colors,dtype=state['colors'].dtype)
    opacity=np.asarray(opacity,dtype=state['opacities'].dtype)
    if colors.shape!=state['colors'].shape or opacity.shape!=state['opacities'].shape:
        raise ValueError('HD proposal shape mismatch')
    # Policies are provisional: paired source-view protection, not metric truth.
    rules={'mse':Rule('min',0.,0.),'mae':Rule('min',.001,.001),
           'gradient_mae':Rule('min',.002,.002),
           'depth_fixed_log_error':Rule('min',.005,.005),
           'gaussian_count':Rule('min',0.,0.),'buffer_bytes':Rule('min',0.,0.)}
    evaluator=RasterEvaluator(render,camera,options,target,foreground,depth,
                              background=background,tile_size=64)
    # A degenerate mask has no adjacent pixels; do not silently drop a metric.
    session=TransactionSession(state,evaluator,rules,checkpoint_dir=checkpoint_dir,
                               coverage_tolerance=.005,tile_mse_tolerance=.0025)
    changed=(np.any(colors!=state['colors'],axis=1)|(opacity!=state['opacities']))
    if not changed.any(): return state,{'status':'rollback','revision':0,'attempts':[],'reason':'unchanged proposal'}
    def propose(s):
        attrs={'colors':(state['colors'][changed]+s*(colors[changed]-state['colors'][changed])).astype(colors.dtype),
               'opacities':(state['opacities'][changed]+s*(opacity[changed]-state['opacities'][changed])).astype(opacity.dtype)}
        return dict(ids=state['ids'][changed],attributes=attrs)
    record=session.attempt_patch(propose,objective='mse',min_gain=1e-9)
    return session.snapshot(),record
