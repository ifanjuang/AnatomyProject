from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class ScaleObservation:
    source: str
    meters_per_unit: float
    confidence: float
    kind: str
    authoritative: bool = False
    note: str | None = None
    frame_index: int | None = None

    @staticmethod
    def from_height(
        *,
        source: str,
        measured_height_units: float,
        target_height_m: float,
        confidence: float,
        kind: str = "estimated",
        authoritative: bool = False,
        note: str | None = None,
        frame_index: int | None = None,
    ) -> "ScaleObservation":
        if measured_height_units <= 0.0:
            raise ValueError("measured_height_units must be > 0")
        if target_height_m <= 0.0:
            raise ValueError("target_height_m must be > 0")
        return ScaleObservation(
            source=source,
            meters_per_unit=target_height_m / measured_height_units,
            confidence=confidence,
            kind=kind,
            authoritative=authoritative,
            note=note,
            frame_index=frame_index,
        )


@dataclass(frozen=True)
class ScaleResolution:
    meters_per_unit: float
    confidence: float
    status: str
    primary_source: str
    used_sources: tuple[str, ...]
    relative_spread: float
    warnings: tuple[str, ...]

    def to_dict(self) -> dict:
        return {
            "meters_per_unit": self.meters_per_unit,
            "confidence": self.confidence,
            "status": self.status,
            "primary_source": self.primary_source,
            "used_sources": list(self.used_sources),
            "relative_spread": self.relative_spread,
            "warnings": list(self.warnings),
        }


_SOURCE_PRIORITY = {
    "user_height": 100,
    "known_reference": 100,
    "depthpro2": 90,
    "ml-sharp": 85,
    "sapiens_pointmap": 75,
    "sam3d_body_mhr": 60,
    "sapiens_pose_prior": 35,
}


def _priority(source: str) -> int:
    return _SOURCE_PRIORITY.get(source.lower(), 50)


def _valid(observation: ScaleObservation) -> bool:
    return (
        math.isfinite(observation.meters_per_unit)
        and observation.meters_per_unit > 0.0
        and math.isfinite(observation.confidence)
        and observation.confidence > 0.0
    )


def _weighted_log_mean(observations: list[ScaleObservation]) -> float:
    total = sum(max(1e-6, o.confidence) for o in observations)
    return math.exp(
        sum(
            max(1e-6, o.confidence) * math.log(o.meters_per_unit)
            for o in observations
        )
        / total
    )


def resolve_scale(
    observations: Iterable[ScaleObservation],
    *,
    warn_relative_disagreement: float = 0.05,
) -> ScaleResolution:
    valid = [o for o in observations if _valid(o)]
    if not valid:
        raise ValueError("No valid scale observations")

    # Explicit user/reference calibration is never averaged away by learned priors.
    explicit = [
        o
        for o in valid
        if o.source.lower() in {"user_height", "known_reference"}
    ]
    if explicit:
        chosen = max(explicit, key=lambda o: (o.confidence, _priority(o.source)))
        return ScaleResolution(
            meters_per_unit=chosen.meters_per_unit,
            confidence=min(1.0, chosen.confidence),
            status="user_calibrated",
            primary_source=chosen.source,
            used_sources=(chosen.source,),
            relative_spread=0.0,
            warnings=(),
        )

    authoritative = [o for o in valid if o.authoritative]
    candidates = authoritative if authoritative else valid

    # Lower-confidence anthropometric priors validate a metric provider but do not
    # pull its scale away when a true/metric source is available.
    if authoritative:
        best_priority = max(_priority(o.source) for o in authoritative)
        candidates = [
            o for o in authoritative
            if _priority(o.source) >= best_priority - 10
        ]

    scale = _weighted_log_mean(candidates)
    deviations = [
        abs(o.meters_per_unit - scale) / scale
        for o in candidates
    ]
    spread = max(deviations) if deviations else 0.0

    primary = max(
        candidates,
        key=lambda o: (_priority(o.source), o.confidence),
    )

    warnings: list[str] = []
    if spread > warn_relative_disagreement:
        warnings.append("scale_sources_disagree")

    if authoritative:
        status = "metric"
        confidence = min(
            0.99,
            max(o.confidence for o in candidates)
            * max(0.25, 1.0 - spread),
        )
    else:
        status = "estimated"
        confidence = min(
            0.80,
            max(o.confidence for o in candidates)
            * max(0.25, 1.0 - spread),
        )
        warnings.append("absolute_scale_is_prior_based")

    return ScaleResolution(
        meters_per_unit=scale,
        confidence=confidence,
        status=status,
        primary_source=primary.source,
        used_sources=tuple(o.source for o in candidates),
        relative_spread=spread,
        warnings=tuple(dict.fromkeys(warnings)),
    )


def robust_subject_scale_for_video(
    observations: Iterable[ScaleObservation],
    *,
    minimum_confidence: float = 0.25,
) -> ScaleResolution:
    valid = [
        o for o in observations
        if _valid(o) and o.confidence >= minimum_confidence
    ]
    if not valid:
        raise ValueError("No valid video scale observations")

    # One subject should not grow/shrink from frame to frame. Robustly lock the
    # clip to the median log-scale, then report temporal spread.
    logs = sorted(math.log(o.meters_per_unit) for o in valid)
    middle = len(logs) // 2
    if len(logs) % 2:
        log_scale = logs[middle]
    else:
        log_scale = 0.5 * (logs[middle - 1] + logs[middle])
    scale = math.exp(log_scale)

    spread = max(
        abs(o.meters_per_unit - scale) / scale
        for o in valid
    )

    primary = max(
        valid,
        key=lambda o: (_priority(o.source), o.confidence),
    )
    authoritative = any(o.authoritative for o in valid)
    warnings = []
    if spread > 0.05:
        warnings.append("temporal_scale_jitter_detected")
    if not authoritative:
        warnings.append("absolute_scale_is_prior_based")

    return ScaleResolution(
        meters_per_unit=scale,
        confidence=min(
            0.95 if authoritative else 0.75,
            max(o.confidence for o in valid) * max(0.25, 1.0 - spread),
        ),
        status="metric" if authoritative else "estimated",
        primary_source=primary.source,
        used_sources=tuple(dict.fromkeys(o.source for o in valid)),
        relative_spread=spread,
        warnings=tuple(warnings),
    )
