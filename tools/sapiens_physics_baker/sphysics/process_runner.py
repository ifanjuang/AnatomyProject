from __future__ import annotations

import os
import signal
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Sequence

from .events import emit, forward_worker_line


@dataclass(frozen=True)
class ProcessResult:
    returncode: int


def run_isolated(
    *,
    task: str,
    argv: Sequence[str],
    cwd: str | os.PathLike[str] | None = None,
    env: Mapping[str, str] | None = None,
) -> ProcessResult:
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)

    creationflags = 0
    start_new_session = os.name != "nt"
    if os.name == "nt":
        creationflags = subprocess.CREATE_NEW_PROCESS_GROUP  # type: ignore[attr-defined]

    emit("worker_start", task=task, argv=list(argv), cwd=str(cwd) if cwd else None)

    proc = subprocess.Popen(
        list(argv),
        cwd=str(Path(cwd)) if cwd else None,
        env=merged_env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        creationflags=creationflags,
        start_new_session=start_new_session,
    )

    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            forward_worker_line(task, line)
        rc = proc.wait()
    except KeyboardInterrupt:
        emit("worker_cancel", task=task)
        _terminate_process_tree(proc)
        raise

    emit("worker_exit", task=task, returncode=rc)
    return ProcessResult(returncode=rc)


def _terminate_process_tree(proc: subprocess.Popen[str]) -> None:
    if proc.poll() is not None:
        return
    try:
        if os.name == "nt":
            proc.send_signal(signal.CTRL_BREAK_EVENT)
        else:
            os.killpg(proc.pid, signal.SIGTERM)
        proc.wait(timeout=5)
        return
    except Exception:
        pass
    try:
        proc.kill()
    except OSError:
        pass
