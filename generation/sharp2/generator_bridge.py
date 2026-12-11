from __future__ import annotations

import argparse
import json
from pathlib import Path

from comfy_provider import ComfyProvider, ComfyError, _json_value, load_json
from generator_cache import generate_cached
from runtime_graph import RuntimeGraph


def parse_sets(items: list[str]) -> dict[str, object]:
    out: dict[str, object] = {}
    for item in items:
        if "=" not in item:
            raise ValueError(f"--set expects NAME=VALUE, got: {item}")
        k, v = item.split("=", 1)
        if not k:
            raise ValueError("empty --set name")
        out[k] = _json_value(v)
    return out


def parse_image_binds(items: list[str]) -> dict[str, Path]:
    out: dict[str, Path] = {}
    for item in items:
        if "=" not in item:
            raise ValueError(f"--image-bind expects NAME=PATH, got: {item}")
        key, value = item.split("=", 1)
        if not key or not value:
            raise ValueError(f"invalid --image-bind: {item}")
        if key == "input_image":
            raise ValueError("use --input-image for the primary input_image binding")
        path = Path(value).expanduser()
        if not path.is_file():
            raise ValueError(f"image bind not found for {key}: {path}")
        out[key] = path
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Sharp2 generator bridge (ComfyUI API workflow)")
    p.add_argument("--provider", choices=["comfy"], default="comfy")
    p.add_argument("--workflow", help="ComfyUI workflow exported in API format")
    p.add_argument("--bindings", help="Sharp2-to-workflow binding JSON")
    p.add_argument("--input-image")
    p.add_argument("--image-bind", action="append", default=[], metavar="NAME=PATH",
                   help="upload an additional image and bind its remote filename to NAME")
    p.add_argument("--output")
    p.add_argument("--url", default="http://127.0.0.1:8188")
    p.add_argument("--timeout", type=float, default=3600.0)
    p.add_argument("--set", action="append", default=[], metavar="NAME=VALUE")
    p.add_argument("--check", action="store_true", help="only verify ComfyUI connectivity")
    p.add_argument("--cache", help="content-addressed generation cache root")
    p.add_argument("--cache-fingerprint", help="explicit immutable Comfy/model revision for safe cache reuse")
    p.add_argument("--runtime-graph", help="append stage result to a runtime graph JSON")
    a = p.parse_args(argv)
    try:
        provider = ComfyProvider(a.url, timeout=a.timeout)
        if a.check:
            print(json.dumps(provider.health(), indent=2))
            return 0
        if not a.workflow or not a.bindings or not a.output:
            raise ValueError("--workflow, --bindings and --output are required unless --check is used")
        workflow=load_json(a.workflow); bindings=load_json(a.bindings); values=parse_sets(a.set)
        input_image=Path(a.input_image) if a.input_image else None; input_images=parse_image_binds(a.image_bind); output_dir=Path(a.output)
        if a.cache:
            if not a.cache_fingerprint:
                raise ValueError("--cache-fingerprint is required when --cache is enabled")
            result = generate_cached(provider, cache_root=Path(a.cache), fingerprint=a.cache_fingerprint,
                                     workflow=workflow, bindings=bindings, values=values,
                                     input_image=input_image, input_images=input_images, output_dir=output_dir)
        else:
            result = provider.generate(workflow=workflow, bindings=bindings, values=values,
                                       input_image=input_image, input_images=input_images, output_dir=output_dir)
        if a.runtime_graph:
            meta=result.metadata; RuntimeGraph(a.runtime_graph).add(stage="generation", key=meta.get("cache_key", result.job_id), parents=[],
                status="cache_hit" if meta.get("cache_hit") else "completed", metrics=meta.get("telemetry",{}),
                outputs=[str(x.local_path) for x in result.artifacts if x.local_path])
        print(json.dumps(result.metadata, indent=2, ensure_ascii=False))
        return 0
    except (ComfyError, ValueError, OSError, json.JSONDecodeError) as e:
        print(f"ERROR: {e}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
