from __future__ import annotations

import json
import sys
import time
from typing import Any

EVENT_PREFIX = "SPHYSICS_EVENT="


def emit(event: str, *, task: str | None = None, **payload: Any) -> None:
    data: dict[str, Any] = {
        "event": event,
        "time": time.time(),
    }
    if task is not None:
        data["task"] = task
    data.update(payload)
    print(EVENT_PREFIX + json.dumps(data, separators=(",", ":"), ensure_ascii=False), flush=True)


def forward_worker_line(task: str, line: str) -> None:
    stripped = line.rstrip("\r\n")
    if stripped.startswith(EVENT_PREFIX):
        try:
            data = json.loads(stripped[len(EVENT_PREFIX):])
            data["task"] = task
            print(EVENT_PREFIX + json.dumps(data, separators=(",", ":"), ensure_ascii=False), flush=True)
            return
        except json.JSONDecodeError:
            pass
    emit("log", task=task, message=stripped)
