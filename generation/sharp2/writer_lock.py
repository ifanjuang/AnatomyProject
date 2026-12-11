"""Non-blocking process lock released by OS on crash (Windows/POSIX).

The marker file stays in place to preserve the locked inode. A legacy directory
lock is not silently removed: its owner cannot be established reliably.
"""
import os
from contextlib import contextmanager
from pathlib import Path

@contextmanager
def exclusive_writer(path):
    path=Path(path)
    if path.is_dir():
        raise RuntimeError('legacy checkpoint lock directory; verify no old writer before manual removal')
    fd=os.open(path,os.O_CREAT|os.O_RDWR,0o600)
    locked=False
    try:
        if os.name=='nt':
            import msvcrt
            # Lock one byte; Windows permits a lock past EOF. Do not truncate.
            os.lseek(fd,0,os.SEEK_SET)
            try: msvcrt.locking(fd,msvcrt.LK_NBLCK,1)
            except OSError as exc: raise RuntimeError('checkpoint writer active') from exc
        else:
            import fcntl
            try: fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError as exc: raise RuntimeError('checkpoint writer active') from exc
        locked=True
        yield
    finally:
        try:
            if locked:
                if os.name=='nt':
                    os.lseek(fd,0,os.SEEK_SET); msvcrt.locking(fd,msvcrt.LK_UNLCK,1)
                else: fcntl.flock(fd,fcntl.LOCK_UN)
        finally: os.close(fd)
