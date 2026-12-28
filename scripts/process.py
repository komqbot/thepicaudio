"""JSON CLI for ThePicAudio recipes."""
import argparse
import json
import sys
from pathlib import Path

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.audio_processing import OPERATIONS
from scripts.audio_recipe import run


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--recipe", type=Path)
    mode.add_argument("--list-operations", action="store_true")
    mode.add_argument("--describe-operation")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--plots", action="store_true")
    args = parser.parse_args()
    log = {}
    try:
        if args.list_operations:
            result = sorted(OPERATIONS)
        elif args.describe_operation is not None:
            result = dict(op=args.describe_operation, params=OPERATIONS[args.describe_operation][0])
        else:
            result = run(args.recipe, args.dry_run, args.plots, log)
        print(json.dumps(result, allow_nan=False))
        return 0
    except Exception as exc:
        log.setdefault("errors", []).append(str(exc))
        print(json.dumps(log), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
