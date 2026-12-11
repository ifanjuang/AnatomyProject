"""Independent diagnostic priorities, never automatic topology authorization."""
import torch


@torch.no_grad()
def complexity(evidence):
    a=evidence['depth_normal_dispersion'];b=evidence['external_normal_dispersion']
    # Max of available observations, missing stays unknown. No double-counting.
    return torch.where(torch.isfinite(a)|torch.isfinite(b),torch.maximum(a.nan_to_num(nan=0.),b.nan_to_num(nan=0.)),float('nan'))


@torch.no_grad()
def operation_evidence(e,visible,residual):
    observed=torch.isfinite(visible)&torch.isfinite(residual)&(visible>0)&(residual>=0)
    bounded=e['surface_input_valid']&e['footprint_bound_valid']&~e['support_crosses_camera']
    protected=~bounded|~torch.isfinite(e['footprint_missing_bound'])|~torch.isfinite(e['footprint_max_log_jump_bound'])|(e['footprint_missing_bound']>0)|(e['footprint_max_log_jump_bound']>.05)
    c=complexity(e)
    complete=e['neighborhood_complete']
    same=e['neighborhood_tangent_compatible_count'];separate=e['neighborhood_parallel_separated_count']
    # Unknown geometry does not authorize corrections. Photometric priority
    # remains independent of geometric complexity and of confidence scores.
    return dict(operation_geometry_protected=protected,
                operation_photo_priority=torch.where(observed,residual,float('nan')),
                operation_photo_per_mass=torch.where(observed,residual/visible.clamp_min(1e-6),float('nan')),
                operation_complexity_priority=torch.where(observed&bounded,c,float('nan')),
                operation_structure_candidate=observed&~protected&complete&torch.isfinite(e['surface_center_log_error'])&(e['surface_center_log_error']>.03)&(same>0)&(separate==0),
                operation_merge_review=observed&~protected&complete&(same>0)&(separate==0)&torch.isfinite(c)&(c<.01))
