import json
import pytest
from master_asset import build, verify
from test_ue_texture_exchange import source
from metric_integrity import digest


def test_master_exact_and_unbound(source,tmp_path):
    out=tmp_path/'master';r=build(source,out)
    assert r==verify(out)
    assert digest(out/'runtime/surface.ply')==digest(source/'surface.ply')
    assert r['uv_sets']['UV0']['status']=='available'
    assert r['uv_sets']['UV1']['status']=='not_bound'
    assert r['uv_sets']['UV2']['status']=='not_built'
    assert r['policy']['background_gaussians_added']==0
    assert not r['policy']['full_sharp_composite']
    with pytest.raises(ValueError):build(source,out)


def test_tampered_payload(source,tmp_path):
    out=tmp_path/'master';build(source,out)
    p=out/'runtime/texture.sptx';a=bytearray(p.read_bytes());a[-1]^=1;p.write_bytes(a)
    with pytest.raises(ValueError,match='identity mismatch'):verify(out)


def test_false_uv_claim(source,tmp_path):
    out=tmp_path/'master';r=build(source,out);r['uv_sets']['UV1']['status']='available'
    (out/'master.json').write_text(json.dumps(r))
    with pytest.raises(ValueError,match='manifest'):verify(out)


def test_path_override_rejected(source,tmp_path):
    out=tmp_path/'master';r=build(source,out);r['runtime']['resource']='../../outside'
    (out/'master.json').write_text(json.dumps(r))
    with pytest.raises(ValueError,match='manifest'):verify(out)


def test_duplicate_json_rejected(source,tmp_path):
    out=tmp_path/'master';build(source,out);p=out/'master.json'
    p.write_text('{"schema":"sharp2.master/1",'+p.read_text()[1:])
    with pytest.raises(ValueError,match='duplicate'):verify(out)


def test_tampered_source_transaction(source,tmp_path):
    with (source/'photo.png').open('ab') as f:f.write(b'x')
    out=tmp_path/'master'
    with pytest.raises(ValueError,match='seal mismatch'):build(source,out)
    assert not out.exists()
