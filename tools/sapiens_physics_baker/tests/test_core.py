from pathlib import Path

from sphysics.cache import cache_key
from sphysics.orchestrator import _expand_token


def test_cache_key_is_stable():
    a = cache_key("abc", "sapiens.normal", {"model": "1b", "x": 1})
    b = cache_key("abc", "sapiens.normal", {"x": 1, "model": "1b"})
    assert a == b


def test_cache_key_changes_with_model():
    a = cache_key("abc", "sapiens.normal", {"model": "1b"})
    b = cache_key("abc", "sapiens.normal", {"model": "5b"})
    assert a != b


def test_expand_external_tokens():
    value = _expand_token(
        "{image}|{output}|{device}",
        image=Path("input.jpg"),
        output=Path("out"),
        device="cuda:0",
    )
    assert value == "input.jpg|out|cuda:0"
