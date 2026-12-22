"""usage : bake_vue.py <dossier_vue> <nom> <cam.npz> <image>.  Bake : (1) peau seule (cheveux exclus), (2) profondeur Sapiens2 alignee (scale+decalage) a la place de l'enveloppe du maillage, (3) nettoyage des bords (ouverture morphologique, retire seulement)."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); import chemins as _ch; RAC = _ch.RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, os, io, json, zipfile, numpy as np, cv2
sys.path.insert(0, (_ch.SHARP2 + ""))
from PIL import Image, ImageOps
from scipy import ndimage as ndi
import observed_uv_bake as ob
from camera_contract import intrinsics, resize_crop
from mhr_evidence import raster_envelope
from mouth_guard import measured_guard
from depth_align import auto_depth_tolerance, SCHEMA
OUT, NAME, CAMF, IMGF = sys.argv[1:5]
CAM = np.load(CAMF); Xc = CAM["Xc"].astype(np.float64); K = CAM["K"].astype(np.float64); uvp = CAM["uv"]
A = np.load((RAC + r"\Face3D\RealDenseFace\weights\flame\flame_assets.npz"))
f = A["faces"].astype(np.int64); uv = A["uvs"][A["uv_faces"]].astype(np.float64)
emb = np.load(io.BytesIO(zipfile.ZipFile((RAC + r"\FLAME\zips\mediapipe_landmark_embedding.zip")).read("mediapipe_landmark_embedding.npz")))
fi, bc, li = emb["lmk_face_idx"].astype(int), emb["lmk_b_coords"], emb["landmark_indices"].astype(int)
INNER = [78,95,88,178,87,14,317,402,318,324,308,191,80,81,82,13,312,311,310,415]
rgb = np.array(ImageOps.exif_transpose(Image.open(IMGF)).convert("RGB")); H, W = rgb.shape[:2]
_u = CAM["uv"]; X0 = max(int(_u[:, 0].min()) - 120, 0); X1 = min(int(_u[:, 0].max()) + 121, W); Y0 = max(int(_u[:, 1].min()) - 120, 0); Y1 = min(int(_u[:, 1].max()) + 121, H)
rgb = rgb[Y0:Y1, X0:X1]; H, W = rgb.shape[:2]; K = K.copy(); K[0, 2] -= X0; K[1, 2] -= Y0; uvp = uvp - [X0, Y0]
print("recadrage", (X0, Y0, X1, Y1), (H, W), flush=True)
L = np.array(json.load(open(os.path.join(OUT, "mp.json")))[NAME]["L"]) - [X0, Y0]; iod = float(np.linalg.norm(L[468] - L[473]))
s = np.load(os.path.join(OUT, f"seg_{NAME}.npz")); a, b = s["crop_xy"]; sg = s["seg"]; _s = np.zeros((Y1 + 5000, X1 + 5000), np.uint8); _s[b:b+sg.shape[0], a:a+sg.shape[1]] = sg; seg = _s[Y0:Y1, X0:X1]
pos = {int(l): (bc[i][:, None] * uvp[A["faces"][fi[i]]]).sum(0) for i, l in enumerate(li)}
mesh_mouth = np.array([pos[i] for i in INNER]); skin = np.isin(seg, [3, 24, 25]); lips = np.isin(seg, [22, 24, 25])
gcore, grep = measured_guard(skin, lips, iod, mesh_mouth, L[INNER]); removed = skin & ~gcore
print("GUARD", json.dumps({k: grep[k] for k in ("action", "offset_iod", "removed_pixels")}, default=float), flush=True)
scale = min(1.0, np.sqrt(0.98 * 1_100_000 / (H * W))); h, w = int(round(H * scale)), int(round(W * scale))
Kg = resize_crop(np.eye(3), w / W, h / H) @ intrinsics(K)
near, _ = raster_envelope(Xc, f, Kg, (h, w)); menv = np.isfinite(near) & (near > 0)
# peau seule, erodee de 0,8 % IOD au pleine resolution, reduite en exigeant une couverture totale
er = max(3, int(round(0.008 * iod * 2))); sk_er = ndi.binary_erosion(skin & ~removed, structure=np.ones((3, 3), bool), iterations=er // 2 + 1)
skin_g = cv2.resize(sk_er.astype(np.float32), (w, h), interpolation=cv2.INTER_AREA) >= 0.999
# profondeur Sapiens2 : z du pointmap sur le recadrage -> grille de la photo, puis alignement affine sur l'enveloppe du maillage
S = np.load(os.path.join(OUT, "sapiens_raw_0.npz")); sx0, sy0 = S["crop_xy"] - [X0, Y0]; Zs = S["points"][..., 2].astype(np.float32); Al = S["alpha"]
ok_s = np.isfinite(Zs) & (Zs > 0) & (Al > .5)
M = np.array([[1 / scale, 0, -sx0 - 0.5 + 0.5 / scale * 0 ], [0, 1 / scale, -sy0]], np.float64)   # grille -> pixel recadrage
gx = (np.arange(w) + .5) / scale - .5 - sx0; gy = (np.arange(h) + .5) / scale - .5 - sy0
mx, my = np.meshgrid(gx.astype(np.float32), gy.astype(np.float32))
Zg = cv2.remap(np.where(ok_s, Zs, 0).astype(np.float32), mx, my, cv2.INTER_NEAREST, borderValue=0); Vg = cv2.remap(ok_s.astype(np.uint8), mx, my, cv2.INTER_NEAREST, borderValue=0).astype(bool) & (Zg > 0)
fitm = Vg & menv & skin_g; zs, zm = Zg[fitm], near[fitm]; keep = np.ones(len(zs), bool)
for _ in range(6):
    X = np.stack([zs[keep], np.ones(keep.sum())], 1); a1, b1 = np.linalg.lstsq(X, zm[keep], rcond=None)[0]; r = zm - (a1 * zs + b1); keep = np.abs(r) < 3 * (1.4826 * np.median(np.abs(r[keep] - np.median(r[keep]))) + 1e-9)
rel = np.abs(r[keep]) / zm[keep]
print("alignement sapiens->maillage: a=%.4f b=%.4f n=%d residu relatif median=%.4f p90=%.4f" % (a1, b1, keep.sum(), np.median(rel), np.percentile(rel, 90)), flush=True)
zsap = np.where(Vg, a1 * Zg + b1, 1.0).astype(np.float64)
_t = Xc[f]; _n = np.cross(_t[:, 1] - _t[:, 0], _t[:, 2] - _t[:, 0]); VN = np.zeros_like(Xc)
for _k in range(3): np.add.at(VN, f[:, _k], _n)
VN /= np.linalg.norm(VN, axis=1, keepdims=True)
MINCOS = float(os.environ.get("MINCOS", ".25")); SIZE = (int(os.environ.get("BAKE_TAILLE", "1024")),) * 2; res = {"alignement": dict(a=float(a1), b=float(b1), n=int(keep.sum()), residu_rel_median=float(np.median(rel)), residu_rel_p90=float(np.percentile(rel, 90)))}
def cleanup(st, rgbo):
    o = st == 1; o2 = ndi.binary_opening(o, structure=np.ones((5, 5), bool)); lab, n = ndi.label(o2)
    if n: sz = ndi.sum(o2, lab, range(1, n + 1)); o2 &= np.isin(lab, 1 + np.flatnonzero(sz >= 300))
    drop = o & ~o2; st = st.copy(); st[drop] = 2; r = rgbo.copy(); r[drop] = 0; return st, r, int(drop.sum())
TOLA = auto_depth_tolerance(dict(schema=SCHEMA, residual_rel_median=float(np.median(rel)))); print("tolerance auto", TOLA, flush=True)
runs = {"H_auto": (Vg & skin_g & menv, zsap, TOLA)}
for tag, (c, z, tol) in runs.items():
    data, rep = ob.bake(Xc, f, uv, np.ones(len(f), bool), rgb, np.where(c, z, 1.0), c, Kg, size=SIZE, depth_tol=tol, min_cos=MINCOS, vertex_normals=VN, occlusion_tol=min(1e-4, tol), max_work=200_000_000)
    if os.environ.get("SANS_GARDE_OEIL") != "1":   # la segmentation compte l'oeil dans la peau : le blanc et l'iris ne doivent pas etre poses sur la paupiere (ouverture de la photo, elargie). Les globes gardent leur couleur
        oeil = np.zeros((H, W), np.uint8); [cv2.fillPoly(oeil, [np.round(L[i][:, :2]).astype(np.int32)], 1) for i in ([33, 246, 161, 160, 159, 158, 157, 173, 133, 155, 154, 153, 145, 144, 163, 7], [263, 466, 388, 387, 386, 385, 384, 398, 362, 382, 381, 380, 374, 373, 390, 249])]
        n_o = max(2, int(round(.012 * iod))); oeil = cv2.dilate(oeil, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * n_o + 1,) * 2)) > 0
        vf = (f >= 3931).all(1); px = np.nan_to_num(data["source_px"], nan=-1.0); q = np.clip(np.round(px).astype(int), 0, [W - 1, H - 1]); hors = (data["provenance"] == 1) & ~vf[np.maximum(data["face"], 0)] & oeil[q[..., 1], q[..., 0]]
        data["provenance"][hors] = 2; data["rgb"][hors] = 0; print("OEIL retire de la peau :", int(hors.sum()), "texels, marge", n_o, "px", flush=True)
    st, ro, dropped = cleanup(data["provenance"], data["rgb"])
    res[tag] = dict(observed=int((st == 1).sum()), unknown=int((st == 2).sum()), ambiguous=int((st == 3).sum()), retire_par_nettoyage=dropped, rejected=rep["rejected"], depth_tol=tol)
    Image.fromarray(ro).save(os.path.join(OUT, f"v5_atlas_{tag}.png"))
    col = np.zeros(st.shape + (3,), np.uint8); col[st == 1] = (60, 170, 80); col[st == 2] = (200, 60, 60); col[st == 3] = (230, 200, 40); Image.fromarray(col).save(os.path.join(OUT, f"v5_provenance_{tag}.png"))
    np.savez_compressed(os.path.join(OUT, f"v5_bake_{tag}.npz"), provenance=st, face=data["face"], incidence=data["incidence"], source_px=data["source_px"])
    print(tag, json.dumps(res[tag]), flush=True)
res["guard"] = dict(action=grep["action"], offset_iod=grep["offset_iod"]); res["min_cos"] = MINCOS; res["drapeaux"] = dict(metric_validated=False, independent_view_validated=False, geometry_published=False, F_ready=False)
json.dump(res, open(os.path.join(OUT, "bake_v5.json"), "w"), indent=1); print("V2_DONE")
