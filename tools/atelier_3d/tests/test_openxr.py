"""Traduction GNM -> OpenXR avec un faux modele : ordre des composantes, somme des curseurs, empreintes."""
import hashlib, io, json, sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tete'))
import openxr  # noqa: E402

META = {'input_dimension': 3, 'output_dimension': 2, 'input_expression_names': ['c', 'a', 'b'], 'output_blendshape_names': ['jaw', 'smile']}


def test_telecharge_et_refuse_un_fichier_different(tmp_path, monkeypatch):
    contenus = {'metadata.json': json.dumps(META).encode(), 'model.tflite': b'modele'}
    monkeypatch.setattr(openxr, 'EMPREINTES', {k: hashlib.sha256(v).hexdigest() for k, v in contenus.items()})
    vus = []
    def ouvre(url, timeout): vus.append(url); return io.BytesIO(contenus[url.rsplit('/', 1)[1]])
    openxr.fichiers(tmp_path, ouvre); openxr.fichiers(tmp_path, ouvre); assert len(vus) == 2          # pas de second telechargement
    (tmp_path / 'model.tflite').write_bytes(b'altere'); contenus['model.tflite'] = b'autre'
    with pytest.raises(ValueError, match='empreinte'): openxr.fichiers(tmp_path, ouvre)
    assert (tmp_path / 'model.tflite').read_bytes() == b'altere'


def test_expression_affichee_dans_l_ordre_du_modele(tmp_path, monkeypatch):
    (tmp_path / 'studio').mkdir()
    np.savez(tmp_path / 'studio/expressions_gnm.npz', noms=np.array(['sourire', 'moue']), C=np.array([[1., 0, 0], [0, 2, 0]]), composantes=np.array(['a', 'b', 'c']))
    pm = tmp_path / 'metadata.json'; pm.write_text(json.dumps(META), encoding='utf-8')
    monkeypatch.setattr(openxr, 'fichiers', lambda d: [pm, tmp_path / 'm'])
    n = openxr.principal(tmp_path, tmp_path / 's.json', {'sourire': .5, 'moue': 1, 'inconnu': 3}, moteur=lambda p: lambda x: x[0, 1:])      # rend (a, b)
    E = json.loads((tmp_path / 's.json').read_text(encoding='utf-8'))['expressions']
    assert n == 4 and E['affichee'] == {'jaw': .5, 'smile': 2.0} and E['neutre'] == {'jaw': 0.0, 'smile': 0.0}


def test_refuse_une_autre_version_de_gnm():
    with pytest.raises(ValueError, match='v4.0'): openxr.reordonne(np.zeros(2), ['a', 'b'], ['a', 'z'])


def test_les_morphs_gardent_leurs_coefficients():
    source = (Path(openxr.__file__).parent / 'expressions.py').read_text(encoding='utf-8')
    bloc = source[source.index('class Morphs(list):'):source.index('def lire_glb')]
    espace = {}; exec(bloc, espace); m = espace['Morphs']()
    m.pile += [np.array([1., 0]), np.array([0., 2])]; m.append(('a', 'yeux')); m.append(('b', 'photo'))
    assert m.gnm['a'].tolist() == [1, 2] and 'b' not in m.gnm and len(m) == 2
