"""Un nom jamais défini n'échoue qu'à l'exécution, parfois après six minutes de calcul : on le cherche avant."""
import builtins
import dis
from pathlib import Path
from types import CodeType

ICI = Path(__file__).resolve().parents[1]
CONNUS = set(dir(builtins)) | {'__file__', '__name__', '__doc__', '__annotations__', '__conditional_annotations__'}


def absents(f):
    texte = f.read_text(encoding='utf-8-sig')
    if 'import *' in texte or 'globals()' in texte or 'exec(' in texte: return set()
    definis, lus, pile = set(CONNUS), set(), [(compile(texte, f.name, 'exec'), True)]
    while pile:
        c, module = pile.pop(); pile += [(x, False) for x in c.co_consts if isinstance(x, CodeType)]
        for i in dis.get_instructions(c):
            if i.opname in ('STORE_NAME', 'STORE_GLOBAL', 'DELETE_NAME') : definis.add(i.argval)
            elif i.opname in ('LOAD_GLOBAL', 'LOAD_NAME'): lus.add(i.argval)
    return lus - definis


def test_aucun_nom_absent():
    mauvais = {f.relative_to(ICI).as_posix(): sorted(a) for f in ICI.rglob('*.py') if (a := absents(f))}
    assert not mauvais, mauvais
