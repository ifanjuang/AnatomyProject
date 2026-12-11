from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)

    if args and args[0] == "--run-batch":
        if len(args) != 2:
            print(
                "--run-batch requires exactly one batch JSON path",
                file=sys.stderr,
            )
            return 2
        from .batch_cli import main as batch_main
        return batch_main([args[1]])

    from .ui import run_ui
    return run_ui()


if __name__ == "__main__":
    raise SystemExit(main())
