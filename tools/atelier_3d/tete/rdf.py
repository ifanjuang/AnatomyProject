"""RealDenseFace sur une liste de photos + camera. usage (venv-rdf) : rdf.py <job.json>   job = {nom: {photo, dossier, focale (px, optionnel : sinon estimee)}}"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, os, json
os.chdir((RAC + '/Face3D/RealDenseFace')); sys.path.insert(0, os.getcwd())
import common.fix_chumpy  # noqa
import cv2, numpy as np, torch
from camera import PerspectiveCamera
from tracker import FaceBoxConfig, FLAMEConfig, GNFlameOptimizer, GNFlameOptimizerConfig, RealDenseFaceInferenceConfig, RealDenseFaceInferencer, load_fitting_config
torch.set_grad_enabled(False)
job = json.load(open(sys.argv[1], encoding='utf-8'))
fc = FLAMEConfig(flame_model_path="weights/flame/flame2023.pkl", flame_assets_path="weights/flame/flame_assets.npz", num_expressions=100)
inf = RealDenseFaceInferencer(RealDenseFaceInferenceConfig(model_config_path="configs/model/vitb.yaml", model_weights_path="weights/realdenseface/vitb.pth", flame=fc, device="cuda", compile_model=False), FaceBoxConfig(model_weights_path="weights/facebox/face_box.pth", device="cuda"))
oc = load_fitting_config("configs/fitting/single_image.yaml", GNFlameOptimizerConfig, flame=fc, device="cuda"); opt = GNFlameOptimizer(oc)
for name, j in job.items():
    try:
        bgr = cv2.imdecode(np.fromfile(j['photo'], np.uint8), cv2.IMREAD_COLOR); rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB); H, W = rgb.shape[:2]
        if j.get('focale'):                                  # focale imposee (px) : camera fixe, plus de recherche du champ
            fov = 2 * np.arctan(H / 2 / float(j['focale']))
            fit = opt.fit_frame(inf.infer_image(rgb, face_bbox=None), camera=PerspectiveCamera(fov_y=fov, rot=oc.camera_rotation, pos=oc.camera_position, width=W, height=H))
        else:
            fit = opt.fit_frame(inf.infer_image(rgb, face_bbox=None), camera=None); fov = np.radians(float(fit.camera_fov_y))
        V, _ = opt.decode(fit); V = V.detach().cpu()
        u = PerspectiveCamera(fov_y=fov, rot=oc.camera_rotation, pos=oc.camera_position, width=W, height=H).project_points(V.to('cuda'), in_viewport=True)[0].detach().cpu().numpy()[:, :2]
        c = PerspectiveCamera(fov_y=fov, rot=np.diag([1., -1, -1]).astype(np.float32), pos=np.array([0, 0, 1.], np.float32), width=W, height=H)
        Xc = (torch.nn.functional.pad(V, [0, 1], value=1) @ c.get_w2v.cpu().T)[:, :3].numpy(); K = c.intrisics.cpu().numpy(); p = Xc @ K.T; p = p[:, :2] / p[:, 2:]
        err = float(np.abs(p - u).max())
        if err > 2: raise RuntimeError(f'camera incoherente, erreur {err:.1f} px')
        np.savez(os.path.join(j['dossier'], 'cam.npz'), Xc=Xc, K=K, uv=u, vertices=V.numpy())
        np.savez(os.path.join(j['dossier'], 'dump.npz'), bbox0=np.array([u[:, 0].min(), u[:, 1].min(), u[:, 0].max(), u[:, 1].max()]))
        print('OK', name, 'largeur visage px', int(np.ptp(u[:, 0])), 'erreur px %.2f' % err, 'focale px %.0f' % K[0, 0], '(imposee)' if j.get('focale') else '(estimee)', flush=True)
    except Exception as e: print('ECHEC', name, type(e).__name__, e, flush=True)
