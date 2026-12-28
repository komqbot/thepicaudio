"""Make three timing variants from local synthetic layers. Run from the toolkit root."""
import json
from pathlib import Path
import shutil
import subprocess
import sys


def cli(name, *args):
    subprocess.run([sys.executable, f"scripts/{name}.py", *args], check=True,
                   stdout=subprocess.DEVNULL)


def main():
    work = Path("outputs/timing")
    work.mkdir(parents=True)
    movie = Path("outputs/gate.mp4")
    if not movie.exists():
        subprocess.run([sys.executable, "examples/scene.py"], check=True)
    shutil.copytree("examples/design/signals", work/"signals")
    base = json.loads(Path("examples/picture/dock.cues.json").read_text(encoding="utf8"))
    masters = []
    for label, offset in (("center",0),("early",-.1),("late",.1)):
        sheet = work/f"{label}.json"
        project = work/f"{label}.mix.json"
        base["cues"][1]["offset_s"] = offset
        base["export"]["output"] = label+"/master.wav"
        sheet.write_text(json.dumps(base,indent=2),encoding="utf8")
        cli("video","cues","--input",movie,"--cue-sheet",sheet,
            "--states","examples/picture/state.csv","--output",project)
        cli("mix","--project",project,"--stems")
        masters.append(work/label/"master.wav")
    cli("video","compare","--video",movie,"--audio",*masters,"--match","--blind",
        "--cue-sheet",work/"center.json","--states","examples/picture/state.csv",
        "--output",work/"review")
    print(work/"review/index.html")


if __name__=="__main__":
    main()
