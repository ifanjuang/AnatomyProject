import struct
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from groom_alembic import EMPTY, write_groom  # noqa: E402


def sample(count=5, length=4):
    points = np.random.default_rng(0).random((count, length, 3)) * 10
    return points, [0, 3], np.zeros((count, 2)), np.full((count, length), 0.01), np.full(points.shape, 0.2)


def test_every_pointer_stays_inside_the_file(tmp_path):
    path = tmp_path / "hair.abc"
    points, *rest = sample()
    write_groom(path, points, *rest)
    raw = path.read_bytes()
    assert raw[:8] == b"Ogawa\xff\x00\x01"
    blocks, stack, seen = [], [struct.unpack_from("<Q", raw, 8)[0]], set()
    while stack:
        pointer = stack.pop()
        offset = pointer & ~EMPTY
        if not offset or pointer in seen:
            continue
        seen.add(pointer)
        size = struct.unpack_from("<Q", raw, offset)[0]
        if pointer & EMPTY:
            assert offset + 8 + size <= len(raw)
            blocks.append(raw[offset + 8:offset + 8 + size])
        else:
            assert offset + 8 + 8 * size <= len(raw)
            stack.extend(struct.unpack_from(f"<{size}Q", raw, offset + 8))
    payload = points.astype("<f4").tobytes()
    assert any(block[16:] == payload for block in blocks)
    names = b"".join(blocks)
    for name in (b"groom_guide", b"groom_root_uv", b"groom_width", b"groom_color", b"groom_version_major"):
        assert name in names


def test_bad_input_is_refused(tmp_path):
    points, guides, uv, width, color = sample()
    with pytest.raises(ValueError):
        write_groom(tmp_path / "a.abc", points, [], uv, width, color)
    with pytest.raises(ValueError):
        write_groom(tmp_path / "b.abc", points, guides, uv, width[:, :2], color)
