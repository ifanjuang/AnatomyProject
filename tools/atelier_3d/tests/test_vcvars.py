import sys
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tete'))
import chemins


def test_variable_prioritaire(monkeypatch):
    monkeypatch.setenv('TETE_VCVARS', 'X:/vc.bat'); assert chemins._vcvars() == 'X:/vc.bat'


def test_autre_disque_par_vswhere(monkeypatch, tmp_path):
    vs = tmp_path / 'VS'; b = vs / 'VC/Auxiliary/Build/vcvars64.bat'; b.parent.mkdir(parents=True); b.write_text('')
    w = tmp_path / 'Microsoft Visual Studio/Installer/vswhere.exe'; w.parent.mkdir(parents=True); w.write_text('')
    monkeypatch.delenv('TETE_VCVARS', raising=False); monkeypatch.setenv('ProgramFiles(x86)', str(tmp_path))
    vrai = chemins.os.path.isfile; monkeypatch.setattr(chemins.os.path, 'isfile', lambda p: False if str(p).startswith('C:/Program Files/Microsoft') else vrai(p))
    monkeypatch.setattr(chemins.subprocess, 'run', lambda *a, **k: SimpleNamespace(stdout=f'\n{vs}\n'))
    assert Path(chemins._vcvars()) == b


def test_sans_vswhere(monkeypatch, tmp_path):
    monkeypatch.delenv('TETE_VCVARS', raising=False); monkeypatch.setenv('ProgramFiles(x86)', str(tmp_path)); assert chemins._vcvars().endswith('vcvars64.bat')
