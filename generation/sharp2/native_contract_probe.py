"""Small native-library contract tests, no model downloads and no CUDA required.

These complement (not replace) the native CUDA raster probe and image smoke test.
"""
from pathlib import Path
import argparse
import json
import tempfile


def probe_sharp():
    import torch
    from sharp.utils.gaussians import Gaussians3D, load_ply, save_ply
    # Nontrivial channels, including values either side of the transfer-function toe.
    colors = torch.tensor([[[.001, .18, .8], [.5, .003, .95]]], dtype=torch.float32)
    original = Gaussians3D(
        mean_vectors=torch.tensor([[[.1, .2, 2.], [-.3, .2, 3.]]]),
        singular_values=torch.tensor([[[.02, .03, .04], [.01, .02, .05]]]),
        quaternions=torch.tensor([[[1., 0., 0., 0.], [1., 0., 0., 0.]]]),
        colors=colors,
        opacities=torch.tensor([[.4, .7]]),
    )
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'roundtrip.ply'
        save_ply(original, 100., (48, 64), path)
        from enhanced_ply import inspect,write,to_linear
        from ply_audit import columns
        from refine_direct import rgb_from_sh,RGB_FIELDS
        import numpy as np
        vertices,_=inspect(path,100.,64,48)
        torch.testing.assert_close(torch.from_numpy(to_linear(rgb_from_sh(columns(vertices,RGB_FIELDS))))[None],colors,atol=3e-6,rtol=3e-6)
        state=dict(ids=np.arange(2,dtype=np.int64),means=original.mean_vectors[0].numpy(),scales=original.singular_values[0].numpy(),quats=original.quaternions[0].numpy(),colors=colors[0].numpy(),opacities=original.opacities[0].numpy())
        candidate=Path(tmp)/'bridge.ply';write(candidate,state,100.,64,48)
        bridged,bridged_meta=load_ply(candidate)
        torch.testing.assert_close(bridged.colors,colors,atol=3e-6,rtol=3e-6)
        assert bridged_meta.color_space=='linearRGB'
        del vertices
        result, meta = load_ply(path)
        if meta.color_space != 'linearRGB':
            raise AssertionError(f'SHARP load_ply returned inconsistent color space: {meta.color_space!r}')
        # Do not silently flatten the result or convert a second time.
        torch.testing.assert_close(result.colors, colors, atol=3e-6, rtol=3e-6)
        torch.testing.assert_close(result.mean_vectors, original.mean_vectors, atol=1e-6, rtol=1e-6)
        torch.testing.assert_close(result.singular_values, original.singular_values, atol=1e-6, rtol=1e-6)
        torch.testing.assert_close(result.opacities, original.opacities, atol=1e-6, rtol=1e-6)
    return {'status':'passed','color_space':meta.color_space,'max_color_error':float((result.colors-colors).abs().max())}


def probe_sapiens_processor():
    import torch
    import transformers
    from transformers import Sapiens2ImageProcessor
    from types import SimpleNamespace
    from sapiens_hf_export import REVIEWED_TRANSFORMERS
    if transformers.__version__ not in REVIEWED_TRANSFORMERS:
        raise RuntimeError(f'Unreviewed Transformers version: {transformers.__version__}')
    processor = Sapiens2ImageProcessor()
    xyz = torch.tensor([[[[.25,.5],[.75,1.]],[[.5,.75],[1.,1.25]],[[2.,2.],[2.,2.]]]],dtype=torch.float32)
    outputs = SimpleNamespace(pointmaps=xyz,scales=torch.tensor([[.5]]))
    result = processor.post_process_pointmap_estimation(outputs, target_sizes=[(2,2)], do_remove_padding=False)
    torch.testing.assert_close(result[0]['pointmap'],xyz[0]/.5,atol=1e-6,rtol=1e-6)
    torch.testing.assert_close(outputs.pointmaps,xyz)
    return {'status':'passed','transformers':transformers.__version__,'scale_divisor':.5,'weights_loaded':False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('contract',choices=['sharp','sapiens'])
    a=p.parse_args()
    print(json.dumps(probe_sharp() if a.contract=='sharp' else probe_sapiens_processor()))

if __name__=='__main__':main()
