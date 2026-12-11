import pytest
from qualify_7g import DEFAULT_CASES,camera_args,case_args,validate_cases


def test_camera_policy_and_explicit_crop_focal(tmp_path):
    meta=dict(height=1200,width=800,focal_px=0)
    args,r=camera_args(DEFAULT_CASES[1],meta)
    assert args==[] and r['requested_source']=='dp2_estimated'
    args,r=camera_args({**DEFAULT_CASES[1],'focal':60.,'focal_unit':'hfov'},meta)
    assert args==['--focal','60.0','--focal-unit','hfov'] and r['requested_focal_px']==pytest.approx(692.820323)
    args,r=camera_args(DEFAULT_CASES[0],{**meta,'focal_px':1200.})
    assert not args and r['requested_source']=='metadata'
    with pytest.raises(ValueError,match='cropped'):camera_args(DEFAULT_CASES[1],{**meta,'focal_px':1200.})
    validate_cases(DEFAULT_CASES)
    with pytest.raises(ValueError):validate_cases([DEFAULT_CASES[0]]*2)
    a=case_args(DEFAULT_CASES[0],tmp_path/'job',tmp_path/'out',1000000,3000000)
    assert '--coherent' in a and '--perspective-attribution' in a and '3000000' in a


def test_explicit_ignore_and_physical_focal():
    m=dict(height=4608,width=3456,focal_px=10963.)
    args,r=camera_args(dict(camera_policy='crop',ignore_focal_metadata=True),m)
    assert args==['--ignore-focal-metadata'] and r['requested_focal_px'] is None
    assert r['requested_source']=='dp2_estimated'
    args,r=camera_args(dict(camera_policy='metadata',focal=45,focal_unit='mm',sensor_width_mm=13),m)
    assert r['requested_focal_px']==pytest.approx(11963.076923)
    with pytest.raises(ValueError):camera_args(dict(ignore_focal_metadata='false'),m)


def test_exact_image_alternatives(tmp_path):
    from qualify_7g import resolve_case_image
    first=tmp_path/'first.png'; second=tmp_path/'second.png'; third=tmp_path/'third.png'
    second.touch(); c=dict(image=str(first),image_alternatives=[str(second),str(third)])
    assert resolve_case_image(c)==second
    third.touch()
    with pytest.raises(ValueError,match='Ambiguous'):resolve_case_image(c)
    first.touch(); assert resolve_case_image(c)==first
