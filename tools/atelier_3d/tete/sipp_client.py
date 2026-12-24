"""Envoie une photo et les mesures a un SIPP 2.0 qui tourne sur ce poste (docker compose up), puis rapporte son paquet.
usage : sipp_client.py --photo p.png --sortie dossier --sexe female|male --masse kg --taille m [--url http://127.0.0.1:8080] [--tissus hit|soma|smpl]
Les tissus internes rendus sont une estimation statistique depuis la surface : donnee inferee, jamais une mesure."""
import argparse, json, sys, time, uuid, zipfile
from pathlib import Path
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen


def local(url):
    """la photo d'une personne ne part que vers ce poste"""
    u = urlparse(url)
    if u.scheme != 'http' or u.hostname not in ('127.0.0.1', 'localhost'): raise ValueError('SIPP : adresse locale seulement (http://127.0.0.1:port)')
    return url.rstrip('/')


def formulaire(champs, photo):
    b = uuid.uuid4().hex; L = [f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in champs.items()]
    L.append(f'--{b}\r\nContent-Disposition: form-data; name="image_file"; filename="photo.png"\r\nContent-Type: image/png\r\n\r\n'.encode() + Path(photo).read_bytes() + f'\r\n--{b}--\r\n'.encode())
    return b''.join(L), f'multipart/form-data; boundary={b}'


def main(argv=None):
    a = argparse.ArgumentParser()
    for k in ('photo', 'sortie', 'sexe'): a.add_argument('--' + k, required=True)
    a.add_argument('--masse', type=float, required=True); a.add_argument('--taille', type=float, required=True)
    a.add_argument('--url', default='http://127.0.0.1:8080'); a.add_argument('--tissus', default='hit', choices=('hit', 'soma', 'smpl')); a = a.parse_args(argv)
    base = local(a.url); corps, type_ = formulaire({'mode': 'PICTURE_DIRECT_OPENSIM', 'gender': a.sexe, 'body_mass_kg': a.masse, 'height_m': a.taille, 'tissue_model': a.tissus}, a.photo)
    try: j = json.load(urlopen(Request(base + '/api/jobs', corps, {'Content-Type': type_}), timeout=120))
    except OSError as x: sys.exit(f'SIPP ne répond pas sur {base} (docker compose up dans son dossier) : {x}')
    q = urlencode({'token': j['access_token']}); vu = None
    while True:
        e = json.load(urlopen(f"{base}/api/jobs/{j['job_id']}?{q}", timeout=60))
        if e.get('current_step') != vu: vu = e.get('current_step'); print(e.get('status'), vu, flush=True)
        if e.get('status') == 'completed': break
        if e.get('status') in ('failed', 'error', 'cancelled'): sys.exit(f"SIPP : {e.get('error') or e.get('status')}")
        time.sleep(5)
    S = Path(a.sortie); S.mkdir(parents=True, exist_ok=True); z = S / 'sipp.zip'
    z.write_bytes(urlopen(f"{base}/api/jobs/{j['job_id']}/download/package?{q}", timeout=600).read())
    with zipfile.ZipFile(z) as f: f.extractall(S / 'sipp')                    # zipfile neutralise les chemins sortants
    (S / 'provenance.json').write_text(json.dumps(dict(origine='inferee', moteur='SIPP 2.0', tissus=a.tissus, masse_kg=a.masse, taille_m=a.taille), indent=1), encoding='utf-8')


if __name__ == '__main__': main()
