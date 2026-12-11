"""Low-overhead stage telemetry. CUDA metrics are optional and never initialize CUDA implicitly."""
from __future__ import annotations
import os, time
from contextlib import contextmanager


def _rss_bytes():
    try:
        import psutil  # optional
        return int(psutil.Process(os.getpid()).memory_info().rss)
    except Exception:
        return None


def _cuda_snapshot(torch_module=None):
    t = torch_module
    if t is None:
        return {}
    try:
        if not t.cuda.is_available() or not t.cuda.is_initialized():
            return {}
        return {
            "cuda_allocated_bytes": int(t.cuda.memory_allocated()),
            "cuda_reserved_bytes": int(t.cuda.memory_reserved()),
            "cuda_peak_allocated_bytes": int(t.cuda.max_memory_allocated()),
            "cuda_peak_reserved_bytes": int(t.cuda.max_memory_reserved()),
        }
    except Exception:
        return {}


@contextmanager
def stage_metrics(torch_module=None):
    start = time.perf_counter()
    rss0 = _rss_bytes()
    if torch_module is not None:
        try:
            if torch_module.cuda.is_available() and torch_module.cuda.is_initialized():
                torch_module.cuda.reset_peak_memory_stats()
        except Exception:
            pass
    result = {}
    try:
        yield result
    finally:
        result["wall_seconds"] = time.perf_counter() - start
        rss1 = _rss_bytes()
        if rss0 is not None:
            result["rss_start_bytes"] = rss0
        if rss1 is not None:
            result["rss_end_bytes"] = rss1
            if rss0 is not None:
                result["rss_delta_bytes"] = rss1 - rss0
        result.update(_cuda_snapshot(torch_module))
