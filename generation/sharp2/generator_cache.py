"""Content-addressed cache wrapper for GeneratorProvider outputs."""
from __future__ import annotations
import json
from pathlib import Path

from artifact_cache import publish_entry, restore_entry, stage_key
from pipeline import Cache, digest, file_digest
from generator_provider import GeneratedArtifact, GenerationResult
from telemetry import stage_metrics


def generation_key(cache: Cache, *, workflow: dict, bindings: dict, values: dict, input_image: Path | None,
                   input_images: dict[str, Path] | None = None, provider: str, fingerprint: str):
    parents = []
    if input_image is not None:
        parents.append(("input_image", file_digest(input_image)))
    for key, path in sorted((input_images or {}).items()):
        parents.append((f"input_image:{key}", file_digest(path)))
    config = {
        "provider": provider,
        "workflow": digest(workflow),
        "bindings": digest(bindings),
        "values": values,
    }
    return stage_key(cache, "generation", config=config, parents=parents, version=fingerprint)


def generate_cached(provider, *, cache_root: Path, fingerprint: str, workflow: dict, bindings: dict,
                    values: dict, output_dir: Path, input_image: Path | None = None,
                    input_images: dict[str, Path] | None = None) -> GenerationResult:
    cache = Cache(cache_root)
    key = generation_key(cache, workflow=workflow, bindings=bindings, values=values,
                         input_image=input_image, input_images=input_images,
                         provider=provider.name, fingerprint=fingerprint)
    restored = restore_entry(cache, key, output_dir)
    if restored is not None:
        artifacts = [GeneratedArtifact(
            filename=Path(x["local_path"]).name,
            subfolder="", kind=x.get("kind") or "output", node_id=x.get("node_id"),
            local_path=Path(x["local_path"]),
        ) for x in restored["artifacts"]]
        meta = dict(restored.get("metadata") or {})
        meta.update({"cache_hit": True, "cache_key": key})
        (Path(output_dir) / "generator-report.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
        return GenerationResult(provider=provider.name, job_id="cache:" + key[:16], artifacts=artifacts, metadata=meta)

    with stage_metrics() as metrics:
        kwargs = dict(workflow=workflow, bindings=bindings, values=values,
                      input_image=input_image, output_dir=output_dir)
        if input_images:
            kwargs["input_images"] = input_images
        result = provider.generate(**kwargs)
    rows = [{"local_path": str(a.local_path), "kind": a.kind, "node_id": a.node_id} for a in result.artifacts if a.local_path]
    meta = dict(result.metadata)
    meta.update({"cache_hit": False, "cache_key": key, "telemetry": metrics})
    publish_entry(cache, key, artifacts=rows, metadata=meta)
    (Path(output_dir) / "generator-report.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return GenerationResult(provider=result.provider, job_id=result.job_id, artifacts=result.artifacts, metadata=meta)
