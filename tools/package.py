"""Build a source-only skill archive from an explicit, reviewed inventory."""
import hashlib
import io
import json
import re
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo
from tempfile import TemporaryDirectory
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
NAME = "thepicaudio"
VERSION = "v0.1.0-alpha"


def collect():
    files = {}
    for name in (ROOT/"release-files.txt").read_text(encoding="utf8").splitlines():
        path = ROOT/name
        if (not re.fullmatch(r"[\w./-]+", name) or name in files
                or path.relative_to(ROOT).as_posix() != name
                or path.resolve()!=path or not path.is_file() or path.stat().st_size>1_000_000
                or path.suffix not in (".md",".txt",".py",".html",".json",".csv",".ps1")
                and name!="LICENSE"):
            raise ValueError(f"Unexpected release entry {name}")
        data = path.read_bytes()
        content = data.decode("utf8")
        if "\0" in content or re.search(r"(?i)(?:[a-z]:[\\/]|/)(?:users|home)[\\/]|BEGIN .*PRIVATE KEY|github_pat_|ghp_\w{24}|sk-[\w-]{24}",content):
            raise ValueError(f"Inspect sensitive material in {name}")
        if name.endswith(".json"):
            json.loads(content)
        files[name] = data
    return files


def verify(files):
    skill = files["SKILL.md"].decode().replace("\r\n","\n")
    if not skill.startswith("---\n") or skill.split("---",2)[1].splitlines()[1] != "name: "+NAME:
        raise ValueError("Check skill name/frontmatter")
    if not re.search(r"^description:\s+\S",skill,re.M):
        raise ValueError("Missing skill description")
    for path,data in files.items():
        if not path.endswith(".md"):
            continue
        for link in re.findall(r"\]\(([^ )]+)",data.decode()):
            target = link.split("#")[0]
            if not target or target.startswith(("https://","http://","mailto:")):
                continue
            rel = ((ROOT/path).parent/target).resolve().relative_to(ROOT).as_posix()
            if rel not in files and not any(f.startswith(rel+"/") for f in files):
                raise ValueError(f"Unpackaged link: {path} -> {target}")
    for cmd in re.findall(r"scripts/[\w-]+\.(?:py|ps1)",skill):
        if cmd not in files:
            raise ValueError(cmd)


def main():
    files = collect()
    verify(files)
    for row in files['requirements.txt'].decode().splitlines():
        project, version = row.split("==")
        if f"/{project}/{version}/" not in files["THIRD_PARTY_NOTICES.md"].decode():
            raise ValueError(f"Check the license inventory for {project}")
    buf = io.BytesIO()
    with ZipFile(buf,"w") as z:
        for name,data in sorted(files.items()):
            z.writestr(ZipInfo(NAME+"/"+name),data,compress_type=ZIP_DEFLATED)
    with TemporaryDirectory() as tmp, ZipFile(buf) as z:
        z.extractall(tmp)
        root = Path(tmp)/NAME
        extracted = {p.relative_to(root).as_posix():p.read_bytes() for p in root.rglob("*") if p.is_file()}
        if extracted!=files or len(z.namelist())!=len(files):
            raise ValueError("Archive differs from manifest")
        verify(extracted)
        for script,arg in [("synthesize","--list-generators"),("assets","--help"),
                           ("mix","--describe-schema"),("video","schema"),("process","--list-operations")]:
            subprocess.run([sys.executable,"scripts/"+script+".py",arg],cwd=root,check=True,stdout=subprocess.DEVNULL)
    out = ROOT/"dist"/f"ThePicAudio-{VERSION}.zip"
    out.parent.mkdir(exist_ok=True)
    with out.open("xb") as stream:
        stream.write(buf.getvalue())
    print(len(files),out.name,hashlib.sha256(buf.getvalue()).hexdigest())


if __name__=="__main__":
    main()
