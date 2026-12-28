"""Contrat de navigation entre le serveur de calcul et React, sans GPU."""
import ast
from pathlib import Path
from unittest.mock import Mock


def test_point_entree_react():
    source = (Path(__file__).parents[1] / 'tete/atelier.py').read_text(encoding='utf8')
    assert 'atelier.html' not in source
    cls = next(node for node in ast.parse(source).body if isinstance(node, ast.ClassDef) and node.name == 'A')
    method = next(node for node in cls.body if getattr(node, 'name', '') == 'do_GET')
    import urllib.parse
    scope = vars(urllib.parse).copy()
    exec(compile(ast.Module(body=[method], type_ignores=[]), 'atelier.py', 'exec'), scope)
    for route in ('/', '/studio.html', '/pbr_webgpu.html'):
        handler = Mock(path=route)
        scope['do_GET'](handler)
        handler.send_response.assert_called_once_with(302)
        handler.send_header.assert_called_once_with('Location', 'http://127.0.0.1:8000/')
        handler.end_headers.assert_called_once()
