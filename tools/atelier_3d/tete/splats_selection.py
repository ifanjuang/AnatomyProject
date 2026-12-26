"""Ajouter uniquement les moteurs de splats sélectionnés à une tête existante, sans recalcul du mesh."""
import json, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import splats_choix

def principal(R, config):
    L = splats_choix.demandes(config)
    if not L: raise ValueError('aucun moteur sélectionné')
    erreurs = []
    for m in L:
        print(f'Splats : {m}', flush=True)
        args = splats_choix.commande_creation(R, m, config)
        r = subprocess.run([sys.executable, '-I', '-u', '-X', 'utf8', *map(str,args)])
        if r.returncode: erreurs.append(m)
    if erreurs: sys.exit('Moteurs en échec : ' + ', '.join(erreurs))

if __name__ == '__main__':
    principal(Path(sys.argv[1]), json.loads(sys.argv[2]))
