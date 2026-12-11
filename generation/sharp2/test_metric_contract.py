import math
import numpy as np
from metric_contract import prepare_injection_depth,injection_scale_diagnostic,SHARP_INJECTION_CORRECTION

def test_prepare_injection_depth_replaces_nan_inf_and_nonpositive():
    d=np.array([[1.,np.nan],[np.inf,0.]],np.float32)
    out,far=prepare_injection_depth(d)
    assert far==1.0
    assert np.isfinite(out).all() and (out>0).all()
    assert np.allclose(out,1.)

def test_injection_scale_diagnostic_recovers_documented_offset():
    d=np.linspace(1.,10.,10000)
    layer0=d*3.4
    z=np.concatenate([layer0,layer0*1.05])
    r=injection_scale_diagnostic(z,d)
    assert r['status']=='passed'
    assert math.isclose(r['measured_distribution_scale'],3.4,rel_tol=1e-6)
    assert math.isclose(r['applied_correction'],SHARP_INJECTION_CORRECTION)
