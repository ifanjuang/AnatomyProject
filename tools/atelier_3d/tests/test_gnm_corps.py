"""Ajustement d'un corps sur des mesures, sur un faux modele (une colonne) : pas de poids dans le depot."""
import sys
from pathlib import Path

import numpy as np

T = Path(__file__).resolve().parents[1] / 'tete'
sys.path.insert(0, str(T))
import gnm_corps  # noqa: E402


def colonne():
    """boite de 0,2 x 1,7 x 0,2 m ; une composante l'allonge, une autre l'elargit"""
    V = np.array([[x, y, z] for y in (0, 1.7) for x in (-.1, .1) for z in (-.1, .1)], float)
    Q = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    Tri = np.array([t for q in Q for t in ((q[0], q[1], q[2]), (q[0], q[2], q[3]))])
    B = np.stack([V * [0, .1, 0], V * [.2, 0, .2]])
    return gnm_corps.Corps({'template_vertex_positions': V, 'vertex_identity_basis': B, 'template_joint_positions': np.zeros((1, 3)), 'joint_identity_basis': np.zeros((2, 1, 3)),
                            'identity_names': np.array(['skel_000', 'body_000']), 'joint_names': np.array(['hips']), 'vertex_groups': np.ones((1, 8)), 'vertex_group_names': np.array(['skin']),
                            'triangles': Tri, 'skinning_weights': np.ones((1, 8))})


def test_stature_et_masse_atteintes():
    c = colonne()
    assert c.mesure(np.zeros(2), ['stature_cm', 'masse_kg']) == {'stature_cm': 170.0, 'masse_kg': c.mesure(np.zeros(2), ['masse_kg'])['masse_kg']}
    cibles = {'stature_cm': 180.0, 'masse_kg': 90.0}
    obtenu = c.mesure(gnm_corps.ajuste(c, cibles, regularisation=.05), list(cibles))
    assert abs(obtenu['stature_cm'] - 180) < .5 and abs(obtenu['masse_kg'] - 90) < 1.5


def test_le_moteur_de_corps_est_un_reglage():
    import json
    assert json.loads((T / 'config.json').read_text(encoding='utf-8'))['corps_moteur'] == 'sam3d'
    assert "'corps_moteur': ('sam3d', 'gnm', 'anny')" in (T / 'atelier.py').read_text(encoding='utf-8')
    assert "opt.corps_moteur = v" in (T / 'atelier.js').read_text(encoding='utf-8')
