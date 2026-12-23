"""Controle d'acces commun aux serveurs locaux de l'atelier."""
from urllib.parse import urlparse


def local(port, entetes):
    """refuse une page web exterieure qui viserait un serveur local (nom d'hote detourne ou requete croisee)"""
    ok = {f'{h}:{port}' for h in ('127.0.0.1', 'localhost')}; o = entetes.get('Origin')
    return entetes.get('Host') in ok and (o is None or urlparse(o).netloc in ok)
