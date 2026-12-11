"""Sapiens Physics Baker orchestration package.

The orchestrator intentionally imports no torch/CUDA/ML packages.
Heavy inference is executed in disposable child processes.
"""

__version__ = "1.1.0"
ASSET_SCHEMA = "sphysics.asset.v1"
JOB_SCHEMA = "sphysics.job.v1"
