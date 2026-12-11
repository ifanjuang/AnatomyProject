"""Stage complete datasets on the destination filesystem before publication."""
from contextlib import contextmanager
from pathlib import Path
import tempfile
import shutil

@contextmanager
def staged_dataset(destination, *, overwrite=False):
    dst = Path(destination).absolute()
    dst.parent.mkdir(parents=True, exist_ok=True)
    lock = dst.parent / ('.' + dst.name + '.sharp2-lock')
    lock.mkdir()  # exclusive among cooperating writers
    work = None
    try:
        if dst.is_symlink() or (dst.exists() and not dst.is_dir()):
            raise ValueError('destination must be a real directory')
        if dst.exists() and not overwrite:
            raise FileExistsError(dst)
        work = Path(tempfile.mkdtemp(prefix='.'+dst.name+'-stage-', dir=dst.parent))
        stage, backup = work/'dataset', work/'previous'
        yield stage
        if not stage.is_dir():
            raise RuntimeError('missing staged dataset')
        if dst.exists():
            if not overwrite: raise FileExistsError(dst)
            dst.rename(backup)
        try:
            stage.rename(dst)
        except BaseException:
            if backup.exists(): backup.rename(dst)
            raise
    finally:
        # Preserve a backup if rollback itself failed; never destroy recovery data.
        if work is not None and not (work/'previous').exists():
            shutil.rmtree(work, ignore_errors=True)
        elif work is not None and dst.exists() and not (work/'dataset').exists():
            shutil.rmtree(work, ignore_errors=True)
        lock.rmdir()
