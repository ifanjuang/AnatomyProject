"""Lecture des modèles tenseur par tenseur : mêmes valeurs que safetensors, sans ouvrir le fichier d'un bloc."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tete'))
import sapiens2_modeles as M
torch = pytest.importorskip('torch'); st = pytest.importorskip('safetensors.torch')


def test_memes_valeurs(tmp_path):
    T = {'a': torch.randn(3, 5), 'b': torch.randn(4, 2).to(torch.bfloat16), 'c': torch.randn(7).half(),
         'd': torch.arange(6).reshape(2, 3), 'e': torch.tensor(2.5), 'f': torch.tensor([True, False])}
    f = tmp_path / 'm.safetensors'; st.save_file(T, f, metadata={'format': 'pt'})
    with M.Lecteur(str(f), framework='pt', device='cpu') as L:
        assert set(L.keys()) == set(T)
        for k, t in T.items():
            assert L.get_tensor(k).dtype == t.dtype and torch.equal(L.get_tensor(k), t), k
            assert list(L.get_slice(k).get_shape()) == list(t.shape)
        assert torch.equal(L.get_slice('a')[1:3], T['a'][1:3])


def test_fichier_coupe(tmp_path):
    f = tmp_path / 'm.safetensors'; st.save_file({'a': torch.ones(100)}, f); f.write_bytes(f.read_bytes()[:-8])
    with pytest.raises(OSError): M.Lecteur(str(f)).get_tensor('a')
