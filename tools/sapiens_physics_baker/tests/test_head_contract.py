import pytest

from sphysics.workers import head_contract as hc


def job(**kw):
    j = {"schema": hc.JOB_SCHEMA,
         "photos": [{"path": "photos/a.jpg", "focal_px": 3200.0, "focal_source": "exif"},
                    {"path": "photos/b.jpg"},
                    {"path": "photos/c.jpg", "focal_px": 1500, "focal_source": "manual"}]}
    j.update(kw)
    return j


def manifest(**kw):
    m = {"schema": hc.MANIFEST_SCHEMA,
         "mesh": {"path": "head.obj", "topology": "flame2023", "vertices": 5023,
                  "faces": 9976, "pose": "rest"},
         "maps": {k: f"maps/{k}.png" for k in hc.REQUIRED_MAPS},
         "texel_provenance": {"observed": .6, "inferred": .3, "generated": .1},
         "cameras": [{"focal_px": 3200.0, "focal_source": "exif"}]}
    m.update(kw)
    return m


def test_defaults_applied():
    out = hc.validate_job(job())
    assert out["options"] == hc.DEFAULT_OPTIONS
    assert out["photos"][1] == {"path": "photos/b.jpg", "focal_px": None,
                                "focal_source": "estimated"}
    assert out["flags"] == dict.fromkeys(hc.QUALIFICATION_FLAGS, False)


def test_override_and_unknown_option():
    out = hc.validate_job(job(options={"relief_median": True, "relief": 0.5}))
    assert out["options"]["relief_median"] and out["options"]["relief"] == .5
    with pytest.raises(ValueError, match="unknown options"):
        hc.validate_job(job(options={"magic": 1}))


@pytest.mark.parametrize("path", ["C:/photos/a.jpg", "/home/x/a.jpg", "../a.jpg", "Q:a.jpg", ""])
def test_paths_must_be_relative(path):
    with pytest.raises(ValueError):
        hc.validate_job(job(photos=[{"path": path}]))


def test_focal_rules():
    with pytest.raises(ValueError):
        hc.validate_job(job(photos=[{"path": "a.jpg", "focal_source": "exif"}]))
    with pytest.raises(ValueError):
        hc.validate_job(job(photos=[{"path": "a.jpg", "focal_px": 900}]))
    with pytest.raises(ValueError):
        hc.validate_job(job(photos=[{"path": "a.jpg", "focal_px": float("nan"),
                                     "focal_source": "manual"}]))


def test_median_needs_three_photos():
    with pytest.raises(ValueError, match="3 photos"):
        hc.validate_job(job(photos=[{"path": "a.jpg"}, {"path": "b.jpg"}],
                            options={"relief_median": True}))


def test_duplicates_and_principal():
    with pytest.raises(ValueError, match="duplicate"):
        hc.validate_job(job(photos=[{"path": "a.jpg"}, {"path": "./a.jpg"}]))
    with pytest.raises(ValueError, match="principal"):
        hc.validate_job(job(principal=3))


def test_flags_cannot_be_raised():
    with pytest.raises(ValueError, match="stay false"):
        hc.validate_job(job(flags={"geometry_published": True}))
    with pytest.raises(ValueError, match="stay false"):
        hc.validate_manifest(manifest(flags={"F_ready": 1}))


def test_manifest_ok_and_flags_forced():
    out = hc.validate_manifest(manifest())
    assert out["flags"] == dict.fromkeys(hc.QUALIFICATION_FLAGS, False)


@pytest.mark.parametrize("change", [
    {"mesh": {"path": "h.obj", "topology": "flame2023", "vertices": 5000, "faces": 9976, "pose": "rest"}},
    {"mesh": {"path": "h.obj", "topology": "flame2023", "vertices": 5023, "faces": 9976, "pose": "posed"}},
    {"maps": {"albedo": "a.png"}},
    {"texel_provenance": {"observed": .5, "inferred": .3, "generated": .1}},
    {"cameras": []},
    {"cameras": [{"focal_px": 100, "focal_source": "guess"}]},
])
def test_manifest_rejects(change):
    with pytest.raises(ValueError):
        hc.validate_manifest(manifest(**change))
