"""Experimental gsplat 1.6 sparse SH0 raster on a frozen single-camera projection.
Dense rasterization remains the transaction authority. Never reuse after a
geometry, opacity, camera, or topology change. No projection is done here.
"""
import torch


class SparseColorRaster:
    def __init__(self, ops, meta, pixels, n_gaussians):
        required = ('means2d','conics','opacities','radii','depths','gaussian_ids','camera_ids',
                    'width','height','tile_width','tile_height','tile_size','n_cameras')
        if any(k not in meta for k in required) or int(meta['n_cameras']) != 1 or int(meta.get('n_batches',1)) != 1:
            raise ValueError('single-camera packed projection metadata required')
        self.ops = ops
        self.n = int(n_gaussians)
        self.width,self.height,self.tile_size,self.tw,self.th = (int(meta[k]) for k in ('width','height','tile_size','tile_width','tile_height'))
        if min(self.width,self.height,self.tile_size,self.n)<=0 or (self.tw,self.th)!=((self.width+self.tile_size-1)//self.tile_size,(self.height+self.tile_size-1)//self.tile_size):
            raise ValueError('invalid sparse raster grid')
        self.means = meta['means2d'].detach(); self.conics = meta['conics'].detach(); self.opacity = meta['opacities'].detach()
        radii=meta['radii'].detach(); depths=meta['depths'].detach(); ids=meta['gaussian_ids']; cams=meta['camera_ids']
        nnz=len(self.means); device=self.means.device
        if nnz==0 or self.means.shape!=(nnz,2) or self.conics.shape!=(nnz,3) or self.opacity.shape!=(nnz,) or radii.shape!=(nnz,2) or depths.shape!=(nnz,) or ids.shape!=(nnz,) or cams.shape!=(nnz,):
            raise ValueError('invalid packed sparse projection')
        if any(t.device!=device for t in (self.conics,self.opacity,radii,depths,ids,cams)) or not bool((cams==0).all()) or not bool(((ids>=0)&(ids<self.n)).all()):
            raise ValueError('invalid packed camera or Gaussian IDs')
        self.ids=ids.long()
        if pixels.device!=device or pixels.ndim!=2 or pixels.shape[1]!=2 or not len(pixels) or pixels.dtype not in (torch.int32,torch.int64):
            raise ValueError('nonempty integer (row,col) pixels on projection device required')
        if not bool(((pixels[:,0]>=0)&(pixels[:,0]<self.height)&(pixels[:,1]>=0)&(pixels[:,1]<self.width)).all()):
            raise ValueError('sparse pixels outside grid')
        if torch.unique(pixels[:,0].long()*self.width+pixels[:,1]).numel()!=len(pixels):
            raise ValueError('duplicate sparse pixels')
        self.pixels=pixels.to(torch.int32).contiguous(); self.image_ids=torch.zeros(len(pixels),dtype=torch.int32,device=device)
        with torch.no_grad():
            self.tiles,tile_mask,self.bits,self.cumsum,self.pixel_map=ops.build_sparse_tile_layout(self.pixels,self.image_ids,1,self.tile_size,self.tw,self.th)
            self.offsets,self.flatten=ops.isect_tiles_sparse(self.means,radii,depths,tile_mask,self.tiles,1,self.tile_size,self.tw,self.th,image_ids=cams.to(torch.int32))

    def __call__(self, colors):
        if colors.shape!=(self.n,3) or colors.device!=self.means.device or colors.dtype!=self.means.dtype:
            raise ValueError('colors must match frozen projection device, dtype and original Gaussian order')
        rgb,alpha=self.ops.rasterize_to_pixels_sparse(self.means,self.conics,colors[self.ids],self.opacity,self.image_ids,self.tiles,self.offsets,self.flatten,self.bits,self.cumsum,self.pixel_map,self.width,self.height,self.tile_size,self.tw,self.th,packed=True)
        if rgb.shape!=(len(self.pixels),3) or alpha.shape!=(len(self.pixels),1):
            raise RuntimeError('invalid sparse raster output')
        return rgb,alpha
