"""UI-independent conversion of source pixels and RmlUI image clicks."""
import math


def display_pixel(mx,my,left,top,width,height,source_w,source_h):
    if not all(math.isfinite(v) for v in (mx,my,left,top,width,height)) or min(width,height,source_w,source_h)<=0:
        raise ValueError('Image bounds unavailable')
    u=(mx-left)/width; v=(my-top)/height
    if not 0<=u<=1 or not 0<=v<=1:raise ValueError('Outside image')
    return u*(source_w-1),v*(source_h-1)


def make_reference(a,b,distance,unit,w,h):
    from .calibration import normalized_reference
    if min(w,h)<2:raise ValueError('Invalid source image size')
    def pixel(text):
        x,y=map(float,text.split(',')); return x/(w-1),y/(h-1)
    return normalized_reference(pixel(a),pixel(b),float(distance)*{'m':1.,'cm':.01,'mm':.001}[unit])
