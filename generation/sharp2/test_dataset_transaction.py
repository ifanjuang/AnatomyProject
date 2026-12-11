from pathlib import Path
import pytest
from dataset_transaction import staged_dataset


def test_rollback(tmp_path):
    dst=tmp_path/'out'; dst.mkdir(); (dst/'old').write_text('old')
    with pytest.raises(RuntimeError):
        with staged_dataset(dst,overwrite=True) as stage:
            stage.mkdir(); (stage/'new').write_text('new'); raise RuntimeError('failure')
    assert (dst/'old').read_text()=='old'
    assert list(tmp_path.iterdir())==[dst]


def test_publish(tmp_path):
    dst=tmp_path/'out'; dst.mkdir(); (dst/'old').touch()
    with staged_dataset(dst,overwrite=True) as stage:
        stage.mkdir(); (stage/'new').touch()
    assert (dst/'new').exists() and not (dst/'old').exists()
    assert list(tmp_path.iterdir())==[dst]


def test_no_overwrite(tmp_path):
    dst=tmp_path/'out'; dst.mkdir()
    with pytest.raises(FileExistsError):
        with staged_dataset(dst): pass
