from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol


@dataclass(frozen=True)
class GeneratedArtifact:
    filename: str
    subfolder: str = ""
    kind: str = "output"
    node_id: str | None = None
    local_path: Path | None = None


@dataclass
class GenerationResult:
    provider: str
    job_id: str
    artifacts: list[GeneratedArtifact] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


class GeneratorProvider(Protocol):
    name: str

    def generate(self, *, workflow: dict[str, Any], bindings: dict[str, Any],
                 values: dict[str, Any], output_dir: Path,
                 input_image: Path | None = None,
                 input_images: dict[str, Path] | None = None) -> GenerationResult:
        ...
