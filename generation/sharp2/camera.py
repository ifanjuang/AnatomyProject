"""Metadata-only camera inspection. No inference imports."""
from pathlib import Path
import math

def focal_metadata(path):
    from PIL import Image
    with Image.open(path) as im:
        w,h=im.size; ex=im.getexif(); orientation=ex.get(274,1)
        try: sub=ex.get_ifd(34665)
        except Exception: sub={}
        def get(k): return sub.get(k,ex.get(k))
        def positive(k):
            try:
                x=float(get(k)); return x if math.isfinite(x) and x>0 else None
            except (ValueError,TypeError,ZeroDivisionError): return None
        mm=positive(37386); eq=positive(41989); res=positive(41486); unit=get(41488)
        f=0.; source='auto'
        if mm and res and unit in (2,3,4,5):
            f=mm*res/{2:25.4,3:10.,4:1.,5:.001}[unit]; source='EXIF focal plane resolution'
        elif eq:
            f=eq*math.hypot(w,h)/math.hypot(36,24); source='EXIF 35mm equivalent (approximate)'
        if orientation in (5,6,7,8): w,h=h,w
        def label(k):
            value=get(k)
            if isinstance(value,bytes): value=value.decode('utf-8',errors='replace')
            return str(value).strip().strip('\x00').strip() if value is not None else ''
        return dict(width=w,height=h,focal_px=f,source=source,focal_mm=mm,
                    focal_eq_mm=eq,orientation=orientation,has_exif=bool(ex or sub),
                    make=label(271),camera_model=label(272),lens_model=label(42036),
                    aperture=positive(33437))


def focal_factor(unit,w,h,sensor_w=36.,sensor_h=24.):
    if unit=='px': return 1.
    if unit=='mm': return math.hypot(w,h)/math.hypot(sensor_w,sensor_h)
    return {'hfov':w,'vfov':h,'dfov':math.hypot(w,h)}[unit]/2

def to_pixels(value,unit,w,h):
    if unit=='auto': return 0.
    v=float(value)
    if not math.isfinite(v) or v<=0: raise ValueError('Positive focal required')
    if unit=='px': return v
    if not w or not h: raise ValueError('Select source first')
    k=focal_factor(unit,w,h)
    if unit=='mm': return v*k
    if v>=180: raise ValueError('FOV must be below 180 degrees')
    return k/math.tan(math.radians(v)/2)

def from_pixels(f,unit,w,h):
    if unit=='px': return f
    k=focal_factor(unit,w,h)
    return f/k if unit=='mm' else math.degrees(2*math.atan(k/f))
