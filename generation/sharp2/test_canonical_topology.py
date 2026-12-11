import numpy as np
import pytest
from canonical_topology import match


def inputs():
    # Vertex 0 and 2 have different UVs on either side of the seam.
    f = np.array([[0,1,2], [0,2,3]])
    uv = np.array([[[0.,0.],[1,0],[1,1]], [[2.,0.],[2,1],[3,1]]])
    return f, uv


def test_permutation_and_seam():
    f, uv = inputs()
    r = match(f, uv, np.array([[3,2,0],[1,2,0]]), vertex_count=4)
    np.testing.assert_array_equal(r['reference_face'], [1,0])
    np.testing.assert_array_equal(r['reference_corner'], [[2,1,0],[1,2,0]])
    np.testing.assert_array_equal(r['corner_uv'], [uv[1,[2,1,0]],uv[0,[1,2,0]]])
    np.testing.assert_array_equal(r['winding'], [-1,1])
    assert r['report']['reversed_winding'] == 1
    assert r['report']['anatomical_binding_qualified'] is False
    assert r['report']['reference_topology_sha256'] != r['report']['posed_topology_sha256']
    assert r['report']['common_face_set_sha256'] == match(f,uv,f,vertex_count=4)['report']['common_face_set_sha256']


def test_same_order():
    f,uv=inputs()
    r=match(f,uv,f,vertex_count=4)
    np.testing.assert_array_equal(r['corner_uv'],uv)
    np.testing.assert_array_equal(r['winding'],[1,1])


@pytest.mark.parametrize('bad', ['duplicate','different','missing','degenerate','range','float','uv_nan','uv_flat'])
def test_rejections(bad):
    f,uv=inputs(); p=f.copy()
    if bad=='duplicate': p[1]=p[0][::-1]
    if bad=='different': p[1]=[1,2,3]
    if bad=='missing': p=p[:1]
    if bad=='degenerate': p[1]=[0,0,3]
    if bad=='range': p[0,0]=4
    if bad=='float': p=p.astype(float)
    if bad=='uv_nan': uv[0,0,0]=np.nan
    if bad=='uv_flat': uv[0,2]=uv[0,1]
    with pytest.raises(ValueError): match(f,uv,p,vertex_count=4)


def test_cli(tmp_path, monkeypatch):
    import json
    import sys
    from canonical_topology import main
    f,uv=inputs()
    r=tmp_path/'ref.npz';p=tmp_path/'posed.npz';o=tmp_path/'out.npz'
    np.savez(r,faces=f,corner_uv=uv,vertex_count=np.array(4))
    np.savez(p,faces=f[::-1],vertices=np.zeros((4,3)))
    monkeypatch.setattr(sys,'argv',['canonical_topology',str(r),str(p),'--output',str(o)])
    main()
    with np.load(o,allow_pickle=False) as x:
        np.testing.assert_array_equal(x['corner_uv'],uv[::-1])
        assert json.loads(x['report_json'].item())['geometry_published'] is False
    with pytest.raises(FileExistsError): main()
