"""JSON synthesis CLI."""
import argparse
import json
import sys
from pathlib import Path

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.sound_synthesis import GENERATORS, describe
from scripts.synthesis_recipe import run


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--recipe", type=Path)
    mode.add_argument("--list-generators", action="store_true")
    mode.add_argument("--describe-generator")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    log = {}
    try:
        if args.list_generators:
            result = list(GENERATORS)
        elif args.describe_generator is not None:
            result = describe(args.describe_generator)
        else:
            result = run(args.recipe, args.dry_run, log)
        print(json.dumps(result, allow_nan=False))
        return 0
    except Exception as exc:
        print(json.dumps(dict(error=str(exc))), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
