from __future__ import annotations

import argparse
import json
import sys

from .job import load_job
from .orchestrator import Baker


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Human Asset Baker orchestrator")
    parser.add_argument("job", help="Path to a Human Asset Baker job JSON file")
    parser.add_argument("--dry-run", action="store_true", help="Build and print the task plan without launching workers")
    args = parser.parse_args(argv)

    try:
        job = load_job(args.job)
        manifest = Baker(job, dry_run=args.dry_run).run()
    except Exception as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2

    if args.dry_run:
        print(json.dumps(manifest, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
