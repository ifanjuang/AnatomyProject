"""Suivi de points sur une video, sans fenetre : moteur de tools/motion_tracker, points poses dans la page. worker, -I ; la pose passe par venv-mp.
usage : suivi.py <travail.json> [pose <sortie.json> <debut> <fin> <cadence>]
travail.json : {"video", "sortie", "debut": s, "duree": s, "camera": "auto|fixe|mobile", "pose": bool, "ips": cadence reelle ou 0, "mm_par_px": 0, "points": [{"nom", "x", "y" (0 a 1), "reference": bool}]}
Ecrit suivi.mp4 (video et traces), suivi.csv, suivi.json, courbe.png, resume.json. Distances en pixels tant qu'aucune echelle n'est donnee."""
import json, os, subprocess, sys
from dataclasses import replace
from pathlib import Path
import numpy as np
T = Path(__file__).resolve().parent; sys.path[:0] = [str(T), str(T.parents[1] / 'motion_tracker')]
COULEURS = [(196, 225, 120), (120, 180, 255), (255, 170, 120), (150, 230, 255), (230, 150, 255), (140, 255, 170), (255, 220, 130), (180, 180, 255), (120, 255, 255), (255, 150, 180), (200, 255, 200), (210, 210, 210)]


def principal(J):
    import cv2; from motion_tracker import engine, engines, export
    O = Path(J['sortie']); O.mkdir(parents=True, exist_ok=True); n, fps = engine.video_info(J['video']); a = int(J['debut'] * fps); z = min(n, a + max(2, int(J['duree'] * fps)))
    if z - a < 5: raise ValueError('Extrait trop court.')
    if z - a > 3000: raise ValueError('Extrait trop long : 3000 images au plus.')
    F, fps, t = engine.load_video(J['video'], first=a, last=z, with_times=True); h, l = F[0].shape; print(f'{len(F)} images', flush=True)
    P = [engine.Track(p['nom'], 'reference' if p.get('reference') else 'point', {0: [p['x'] * l, p['y'] * h]}) for p in J['points']]; pr = engine.Project(J['video'], P, mm_per_px=J['mm_par_px'] or 1., scale_source='mesuree' if J['mm_par_px'] else 'absente', fps=J['ips'] or 0., camera=J['camera']); pose = None
    if J['pose']:
        f = O / 'pose.json'; q = subprocess.run([J['mp'], '-I', '-X', 'utf8', __file__, sys.argv[1], 'pose', str(f), str(a), str(z), str(pr.fps or fps)], capture_output=True, text=True, encoding='utf-8', errors='replace')
        if q.returncode: raise ValueError('Pose introuvable : ' + q.stderr.strip()[-200:])
        pose = json.loads(f.read_text(encoding='utf-8')); print('pose trouvée', flush=True)
        if sum(x is not None for x in pose['landmarks_px']) < .6 * len(F): raise ValueError('Corps trop peu visible pour la pose : décocher la pose.')
    r = engine.run(pr, F, fps, pose=pose, times=t); fps = r['fps']; print('points suivis', flush=True); d = export.payload(pr, r, engines.analyse(pr, r, None, pose), pose); export.write_json(O / 'suivi.json', d); export.write_csv(O / 'suivi.csv', d)
    K = {k: np.array([[np.nan, np.nan] if p is None else p for p in np.asarray(v['position'], object).tolist()], float) for k, v in r['tracks'].items()}; ref = next((p.name for p in P if p.role == 'reference'), None); cam = np.asarray(r['camera'])
    def fixe(X): return np.stack([(np.linalg.pinv(c) @ [*x, 1])[:2] if np.isfinite(x).all() else [np.nan] * 2 for c, x in zip(cam, X)])
    if all(np.isfinite(v).all(1).sum() < .3 * len(F) for k, v in K.items() if k != ref) or ref and np.isfinite(K[ref]).all(1).sum() < .3 * len(F): raise ValueError('Points perdus tout de suite : placer sur un détail net et contrasté.')
    S = {k: fixe(v) for k, v in K.items()}; M = {k: v - S[ref] if ref and k != ref else v for k, v in S.items()}; M = {k: v - v[np.isfinite(v).all(1)][0] for k, v in M.items() if np.isfinite(v).all(1).any()}
    import av; cap = cv2.VideoCapture(J['video']); cap.set(cv2.CAP_PROP_ORIENTATION_AUTO, 1); [cap.grab() for _ in range(a)]; e = min(1., 1280 / max(l, h)); W, H = int(l * e) // 2 * 2, int(h * e) // 2 * 2
    with av.open(str(O / 'suivi.mp4'), 'w') as c:
        s = c.add_stream('libx264', rate=max(1, round(fps))); s.width, s.height, s.pix_fmt = W, H, 'yuv420p'
        for i in range(len(F)):
            ok, im = cap.read()
            if not ok: break
            im = cv2.resize(im, (W, H))
            for (k, X), co in zip(K.items(), COULEURS):
                q = X[max(0, i - 40):i + 1] * [W / l, H / h]; q = q[np.isfinite(q).all(1)]
                if len(q) > 1: cv2.polylines(im, [q.astype(np.int32)], False, co, 2, cv2.LINE_AA)
                if np.isfinite(X[i]).all(): u = tuple((X[i] * [W / l, H / h]).astype(int)); cv2.circle(im, u, 5, co, -1, cv2.LINE_AA); cv2.putText(im, k.encode('ascii', 'replace').decode(), (u[0] + 8, u[1] - 6), 0, .5, co, 1, cv2.LINE_AA)
            for p in s.encode(av.VideoFrame.from_ndarray(im[..., ::-1].copy(), format='rgb24')): c.mux(p)
        for p in s.encode(): c.mux(p)
    u = 'mm' if J['mm_par_px'] else 'px'; g = J['mm_par_px'] or 1.; G = np.full((520, 960, 3), 24, np.uint8); y = {k: -v[:, 1] * g for k, v in M.items() if k != ref}; am = max([np.nanmax(np.abs(v)) for v in y.values()] + [1e-6]); R = {}
    cv2.putText(G, f'Vertical move, {u} (up is positive)' + (f', relative to {ref}' if ref else ''), (56, 26), 0, .55, (220, 220, 220), 1, cv2.LINE_AA); cv2.line(G, (56, 270), (940, 270), (90, 90, 90), 1)
    for s_ in (1, -1): cv2.putText(G, f'{s_ * am:.3g}', (6, 274 - s_ * 210), 0, .42, (170, 170, 170), 1, cv2.LINE_AA)
    cv2.putText(G, f'0 to {len(F) / fps:.2f} s', (820, 500), 0, .45, (170, 170, 170), 1, cv2.LINE_AA)
    for i, ((k, v), co) in enumerate(zip(((k, y[k]) for k in y), [c for p, c in zip(P, COULEURS) if p.name != ref])):
        q = np.c_[56 + np.arange(len(v)) / max(len(v) - 1, 1) * 884, 270 - v / am * 205]; b = np.isfinite(q).all(1)
        for j in np.flatnonzero(b[1:] & b[:-1]): cv2.line(G, tuple(q[j].astype(int)), tuple(q[j + 1].astype(int)), co, 2, cv2.LINE_AA)
        cv2.putText(G, k.encode('ascii', 'replace').decode(), (60 + 150 * (i % 6), 48 + 16 * (i // 6)), 0, .45, co, 1, cv2.LINE_AA); w = v[np.isfinite(v)]; R[k] = {'range': round(float(np.ptp(w)), 2) if len(w) else None, 'lost': int((~np.isfinite(v)).sum())}
    cv2.imwrite(str(O / 'courbe.png'), G); ck = r.get('camera_check') or {}; out = {'images': len(F), 'fps': round(float(fps), 2), 'unit': u, 'reference': ref, 'points': R, 'camera_fixed': None if ck.get('fixe') is None else bool(ck['fixe']), 'metric_validated': False}; (O / 'resume.json').write_text(json.dumps(out), encoding='utf-8'); print('OK', json.dumps(out))


if __name__ == '__main__':
    try:
        J = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
        if len(sys.argv) > 2: from motion_tracker import pose as po; Path(sys.argv[3]).write_text(json.dumps(po.detect(J['video'], J['modele'], float(sys.argv[6]), int(sys.argv[4]), int(sys.argv[5]))), encoding='utf-8')
        else: principal(J)
    except ValueError as e: sys.exit(str(e))
