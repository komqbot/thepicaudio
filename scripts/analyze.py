import argparse
import json
import sys
from pathlib import Path
from tempfile import mkdtemp

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.audio_analysis import analyze


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("inputs", nargs="+", type=Path)
    parser.add_argument("--output", type=Path, default=Path("outputs/analysis"))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--plots", action="store_true")
    mode.add_argument("--json-only", action="store_true")
    args = parser.parse_args()
    failed = False
    for path in args.inputs:
        try:
            report, display = analyze(path)
            payload = json.dumps(report, allow_nan=False, ensure_ascii=True)
            if args.json_only:
                print(payload)
            else:
                args.output.mkdir(parents=True, exist_ok=True)
                folder = Path(mkdtemp(prefix=path.stem + "-", dir=args.output))
                if args.plots:
                    from scripts.audio_plots import render
                    render(folder, report, display)
                target = folder / "analysis.json"
                target.write_text(payload, encoding="utf-8")
                print(target)
            del display
        except Exception as error:
            failed = True
            print(json.dumps(dict(source=str(path), error=str(error))), file=sys.stderr)
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
