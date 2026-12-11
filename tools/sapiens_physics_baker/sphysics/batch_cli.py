from __future__ import annotations

import argparse
import json
import sys

from .batch_job import load_batch_job
from .batch_orchestrator import BatchBaker


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Human Asset Baker batch scheduler"
    )
    parser.add_argument(
        "batch",
        help="Path to a humanasset.batch.v1 JSON file",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Plan provider-major execution without launching workers",
    )
    args = parser.parse_args(argv)

    try:
        job = load_batch_job(args.batch)
        result = BatchBaker(job, dry_run=args.dry_run).run()
    except Exception as exc:
        print(
            json.dumps({"error": str(exc)}, ensure_ascii=False),
            file=sys.stderr,
        )
        return 2

    if args.dry_run:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
