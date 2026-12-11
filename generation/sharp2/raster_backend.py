"""Lazy gsplat adapter. Capability detection is not a CUDA compatibility test."""
import inspect
import importlib

class RasterBackend:
    def __init__(self, module=None, sparse_module=None):
        native = module is None
        module = importlib.import_module('gsplat') if module is None else module
        self.fn = module.rasterization
        self.top_contributors = getattr(module, 'rasterize_top_contributing_gaussian_ids', None)
        self.version = str(getattr(module, '__version__', 'unknown'))
        self.parameters = inspect.signature(self.fn).parameters
        if sparse_module is None and native:
            try:
                sparse_module=importlib.import_module('gsplat.cuda._wrapper')
            except ImportError:
                sparse_module=None
        self.sparse_ops=sparse_module if all(callable(getattr(sparse_module,k,None)) for k in ('build_sparse_tile_layout','isect_tiles_sparse','rasterize_to_pixels_sparse')) else None

    def prepare_sparse_colors(self, meta, pixels, n_gaussians):
        if self.sparse_ops is None:
            raise RuntimeError('gsplat sparse raster API unavailable; migrate and run native probe')
        from sparse_raster import SparseColorRaster
        return SparseColorRaster(self.sparse_ops,meta,pixels,n_gaussians)

    def capabilities(self):
        return {'version': self.version, 'explicit_options': sorted(self.parameters),
                'cuda_verified': False, 'visibility_verified': False,
                'native_top_contributors_available': callable(self.top_contributors),
                'sparse_color_api_available': self.sparse_ops is not None, 'sparse_cuda_verified': False}

    def __call__(self, means, quats, scales, opacities, colors, viewmats, Ks, width, height, **options):
        unsupported = set(options) - self.parameters.keys()
        if unsupported:
            raise RuntimeError(f'gsplat {self.version}: unverified options {sorted(unsupported)}')
        result = self.fn(means, quats, scales, opacities, colors, viewmats, Ks, width, height, **options)
        if not isinstance(result, tuple) or len(result) != 3:
            raise RuntimeError('Unexpected gsplat rasterization result')
        rgb, alpha, meta = result
        if rgb.shape[:-1] != alpha.shape[:-1] or alpha.shape[-1] != 1 or tuple(rgb.shape[-3:-1]) != (height,width):
            raise RuntimeError('Unexpected raster dimensions')
        return rgb, alpha, meta
