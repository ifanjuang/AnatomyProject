"""CPU-only source decoding shared between metadata preview and inference."""
import numpy as np


def upright_frame(frame):
    rgb=frame.to_ndarray(format='rgb24')
    rotation=getattr(frame,'rotation',0) or 0
    if rotation%90: raise ValueError('Unsupported video rotation (rectify source first)')
    return np.ascontiguousarray(np.rot90(rgb,int(rotation)//90)) if rotation else rgb


def upright_rgb(im):
    from PIL import Image,ImageOps
    im=ImageOps.exif_transpose(im)
    if im.mode.startswith('I;16'):
        im=Image.fromarray((np.asarray(im,dtype=np.uint16)>>8).astype(np.uint8))
    elif im.mode in ('I','F'):
        raise ValueError('Unsupported integer or float image; convert to a color-managed RGB image first')
    return np.array(im.convert('RGB'),copy=True)
