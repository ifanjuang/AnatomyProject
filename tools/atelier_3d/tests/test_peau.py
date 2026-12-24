"""apercu PBR : mesures de geometrie du mode WebGPU et fichiers servis"""
import shutil, subprocess
from pathlib import Path
import pytest

TETE = Path(__file__).parents[1] / 'tete'

ESSAI = """
import { epaisseurs, creux } from './peau_geo.mjs';
import assert from 'node:assert/strict';
// deux plaques face a face distantes de 4 mm, et un sommet isole sans rien en face
const carre = z => [-.01, -.01, z, .01, -.01, z, .01, .01, z, -.01, .01, z];
const pos = Float32Array.from([...carre(0), ...carre(-.004), 1, 1, 1]);
const nor = Float32Array.from([...Array(4).fill([0, 0, 1]).flat(), ...Array(4).fill([0, 0, -1]).flat(), 0, 0, 1]);
const index = Uint32Array.from([0, 1, 2, 0, 2, 3, 4, 6, 5, 4, 7, 6]);
const e = epaisseurs(pos, nor, index, .03);
for (let i = 0; i < 8; i++) assert.ok(Math.abs(e[i] - .004) < 1e-5, 'sommet ' + i + ' : ' + e[i]);
assert.ok(Math.abs(e[8] - .03) < 1e-6);
// normal map : a plat = blanc ; un trou (les bords penchent vers son centre) = sombre ; une bosse = blanc
const L = 5, carte = sens => { const d = new Uint8ClampedArray(L * L * 4); for (let y = 0; y < L; y++) for (let x = 0; x < L; x++) {
  const nx = sens * Math.sign(2 - x) * .3, ny = sens * Math.sign(y - 2) * .3; d.set([(nx + 1) * 127.5, (ny + 1) * 127.5, 255, 255], 4 * (y * L + x)); } return d; };
assert.equal(creux(carte(0), L, L)[12], 255);
assert.ok(creux(carte(1), L, L)[12] < 150, 'trou');
assert.equal(creux(carte(-1), L, L)[12], 255, 'bosse');
"""


def test_epaisseur_et_creux(tmp_path):
    node = shutil.which('node')
    if not node: pytest.skip('node absent')
    shutil.copy(TETE / 'peau_geo.js', tmp_path / 'peau_geo.mjs')
    (tmp_path / 'essai.mjs').write_text(ESSAI, encoding='utf-8')
    r = subprocess.run([node, str(tmp_path / 'essai.mjs')], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr


def test_fichiers_servis():
    """chaque module importe par les deux visionneuses est servi par le studio"""
    import re
    serveur = (TETE / 'studio_serveur.py').read_text(encoding='utf-8')
    for page in ('studio.html', 'pbr_webgpu.html'):
        for f in re.findall(r"from '(/[\w.]+\.js)'", (TETE / page).read_text(encoding='utf-8')):
            assert (TETE / f[1:]).is_file() and f"'{f}'" in serveur, f
    assert "'/pbr_webgpu.html'" in serveur
