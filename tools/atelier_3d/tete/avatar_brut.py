"""Avatar photo sans le detail des photos : FlexAvatar tel quel (512 px). usage : avatar_brut.py <dossier tete>   lit travail/avatar/vues.pt, ecrit splats/avatar_photo.ply (worker)"""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import torch; from pathlib import Path; from scipy.spatial.transform import Rotation; from calage_rayons import ecrire_ply
R = Path(sys.argv[1]); v = torch.load(R / 'travail/avatar/vues.pt', weights_only=False)['vues'][0]; T = v['T'].double().numpy(); n = lambda k: v[k].double().numpy(); q = n('q')
M = Rotation.from_quat(q[:, [1, 2, 3, 0]]).as_matrix(); Q = Rotation.from_matrix(T[:3, :3] @ M).as_quat()[:, [3, 0, 1, 2]]
(R / 'splats').mkdir(exist_ok=True); ecrire_ply(R / 'splats/avatar_photo.ply', n('P') @ T[:3, :3].T + T[:3, 3], (n('f')[:, 0] * .28209479177387814 + .5).clip(0, 1), n('o')[:, 0], n('s'), Q); print('splats', len(q))
