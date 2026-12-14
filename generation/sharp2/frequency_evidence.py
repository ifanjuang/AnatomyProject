"""9F opt-in, provider-neutral directional appearance evidence.

Reuse the existing split_detail tensor estimator and contribution_weights.
No geometry inference, no split, no texture synthesis or production activation.
Input RGB is linear, in the same explicitly prepared source-camera raster.
An occluded Gaussian has no evidence in that raster; not evidence of absence.
"""
import torch
from split_detail import residual_tensors
from contribution_weights import attribute_features


def analyze(render, colors, target, subject_mask, *,
            max_pixels=1_000_000, max_rows=2_000_000, min_mass=1e-3):
    """Per-input-row support and three structure tensors at each valid scale.

    render(c) -> H,W,3 linear RGB and H,W alpha. Independent color channels,
    fixed geometry/opacity/camera, stable Gaussian order. No SH/postprocessing.
    The caller must establish source, mask and camera provenance; this function
    checks numerical consistency only. Use bounded source-camera crops.
    Output tensors are detached CPU tensors; row order is unchanged.
    """
    if (target.ndim != 3 or target.shape[-1] != 3
            or subject_mask.shape != target.shape[:2]
            or subject_mask.dtype != torch.bool
            or colors.ndim != 2 or colors.shape[-1] != 3
            or colors.dtype not in (torch.float32, torch.float64)
            or target.dtype != colors.dtype
            or target.device != colors.device or subject_mask.device != colors.device
            or type(max_pixels) is not int or type(max_rows) is not int
            or not 1 <= target.shape[0]*target.shape[1] <= max_pixels
            or not 1 <= len(colors) <= max_rows
            or not 0 < min_mass <= 1):
        raise ValueError('invalid frequency evidence raster, inputs or budget')
    if not bool(torch.isfinite(target).all() and torch.isfinite(colors).all()
                and ((target >= 0) & (target <= 1)).all()
                and ((colors >= 0) & (colors <= 1)).all()
                and subject_mask.any()):
        raise ValueError('invalid linear RGB or empty subject support')
    bands = []
    with torch.enable_grad():
        c = colors.detach().clone().requires_grad_(True)
        rgb, alpha = render(c)
        if (rgb.shape != target.shape or alpha.shape != subject_mask.shape
                or rgb.dtype != colors.dtype or alpha.dtype != colors.dtype
                or rgb.device != colors.device or alpha.device != colors.device
                or not rgb.requires_grad):
            raise ValueError('invalid frequency render contract')
        if not bool(torch.isfinite(rgb).all() and torch.isfinite(alpha).all()
                    and ((rgb >= 0) & (rgb <= 1)).all()
                    and ((alpha >= 0) & (alpha <= 1)).all()):
            raise ValueError('invalid linear frequency render values')
        # All three tensors use precisely the existing multiscale stencil.
        # Residual energy is not equal to target energy minus render energy.
        t = target.detach()
        r = rgb.detach()
        zeros = torch.zeros_like(t)
        target_bands = residual_tensors(t, zeros, subject_mask)
        rendered_bands = residual_tensors(r, zeros, subject_mask)
        residual_bands = residual_tensors(t, r, subject_mask)
        for i, (tb, rb, eb) in enumerate(zip(target_bands, rendered_bands, residual_bands)):
            radius, te, valid = tb
            if (radius != rb[0] or radius != eb[0]
                    or not torch.equal(valid, rb[2]) or not torch.equal(valid, eb[2])):
                raise RuntimeError('incompatible multiscale supports')
            if not bool(valid.any()):
                continue
            fields = torch.cat((te, rb[1], eb[1]), 0).permute(1, 2, 0)
            mass, sums = attribute_features(
                rgb, alpha, c, fields, valid, torch,
                retain_graph=i+1 < len(target_bands))
            enough = mass >= min_mass
            # Unobserved rows are NaN, not zero-frequency claims.
            means = torch.where(enough[:, None],
                                sums / mass.clamp_min(min_mass)[:, None],
                                torch.full_like(sums, float('nan')))
            target_tensor, render_tensor, residual_tensor = means.split(3, dim=1)
            # A positive trace gap flags missing directional appearance energy,
            # not a measured wavelength, actual geometry or split permission.
            gap = (target_tensor[:, 0] + target_tensor[:, 2]
                   - render_tensor[:, 0] - render_tensor[:, 2]).clamp_min(0)
            bands.append(dict(
                radius_px=radius, valid_pixels=int(valid.sum()),
                visible_mass=mass.cpu(), supported=enough.cpu(),
                target_tensor=target_tensor.cpu(),
                render_tensor=render_tensor.cpu(),
                residual_tensor=residual_tensor.cpu(),
                positive_trace_gap=gap.cpu()))
    return dict(schema='sharp2.frequency_evidence/1',
                status='diagnostic_only' if bands else 'insufficient_support',
                rows=len(colors), raster_hw=list(target.shape[:2]), bands=bands,
                geometry_published=False, F_ready=False,
                independent_view_validated=False, native_parity_verified=False,
                tensor_order=['xx', 'xy', 'yy'],
                coordinate_units='evaluation_raster_pixels',
                color_space='linear_rgb', min_mass=min_mass)
