# ThePicAudio

**AI-assisted Sound Design Toolkit · v0.1.0-alpha** · [한국어](README.ko.md)

Design a cue, render it locally and compare it against the same scene. Use the Python CLI directly or let an agent write reviewable JSON. Choose your own game engine and assistant. The first examples use procedural effects and a generated test scene. No paid service or sound library is required.

## First sound on Windows

Use 64-bit CPython 3.12, PowerShell, a writable folder and access to binary wheels. Git is optional with the release ZIP. Extract it, open the directory containing SKILL.md and skip the first two commands. Review the setup script first. It creates .venv, installs pinned wheels including imageio-ffmpeg, checks dependencies and exercises the audio and video tools. Pass -Python with an absolute interpreter path if the launcher is missing.

### PowerShell

```powershell
git clone https://github.com/komqbot/thepicaudio.git
cd thepicaudio
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/setup.ps1
$py = (Resolve-Path .venv/Scripts/python.exe).Path
& $py scripts/check_environment.py
```

```powershell
New-Item -ItemType Directory -Path outputs/first
Copy-Item examples/synthesis outputs/first/synthesis -Recurse
& $py scripts/synthesize.py --recipe outputs/first/synthesis/ui-confirm.json --dry-run
& $py scripts/synthesize.py --recipe outputs/first/synthesis/ui-confirm.json
& $py scripts/analyze.py outputs/first/synthesis/render-ui-confirm/ui-confirm.wav --json-only
```

Play the WAV at a comfortable level. Can you distinguish confirmation from moving focus? Use a fresh folder for each revision. Keep the original input, recipes and provenance together privately.

## Pick a workflow

|Goal|How to work|Example|
|---|---|---|
|Design a new sound|Define the event, listener, timing and failure condition. Synthesize a seeded source or inspect eligible recordings.|[UI, machinery and stems](examples/README.md)|
|Shape an existing clip|Analyze level, spectrum and transients. Apply ordered operations and compare before and after.|[Processing recipes](references/audio_recipe.md)|
|Build a scene|Place clips on a sample timeline, automate tracks and route sends through buses. Render master and stems.|[Mix project](references/mix_project.md)|
|Judge timing|Inspect actual frames and state events. Compile cues to a mix. Compare MP4 previews and collect feedback.|[Picture review](references/sound_to_picture.md)|

For example, run `& $py examples/compare.py` and open `outputs/timing/review/index.html`. Decide which contact aligns with the orange block before checking the blind key. For a captured scene run `& $py scripts/video.py contact-sheet --input scene.mp4 --interval 0.5`. Open the sheet and verify adjacent frames. A still image informs material and perspective. Record assumed timing separately. See the [visual guide](references/visual_sound_design.md).

### Find a recording

Test the catalog with your first render. For an external library replace $library with its absolute folder and use a new ID. Keep the library outside the repository.

```powershell
$library = (Resolve-Path outputs/first/synthesis/render-ui-confirm).Path
& $py scripts/assets.py library add --id local --name "Local sounds" --root $library
& $py scripts/assets.py index --library local --profile light
& $py scripts/assets.py search --query confirm --limit 5
```

Check the license and listen before using a result. Inspect the JSON for source references. Keep your SQLite index and paths private. [Catalog](references/audio_asset_management.md) · [Ranking and similarity](references/audio_asset_search.md)

## Use an assistant

Install one reviewed copy with SKILL.md directly inside thepicaudio. For a clone, choose the destination below as the clone path. For a ZIP, place the extracted folder there. Run setup in that folder. Restart the client if needed and verify discovery before giving it files.

- **Codex** — `~/.agents/skills/thepicaudio` or `.agents/skills/thepicaudio` inside a trusted project. Invoke `$thepicaudio`. This workflow has been used locally. Fresh ZIP discovery in a separate account is untested.
- **Claude Code** — `~/.claude/skills/thepicaudio` or project `.claude/skills/thepicaudio`. Try `/thepicaudio`. Installation follows the documented layout. Execution is untested.
- **ChatGPT web** — where enabled, open Skills → Add → Upload from your computer. Check the file requirements in the current dialog.
- **Claude web** — enable code execution where available, open Customize → Skills, choose upload and select the ZIP containing the skill folder. Both web environments are untested. Uploading instructions does not install a local Python environment or connect private drives. Review files before upload.

[Codex](https://developers.openai.com/codex/skills/) · [Claude Code](https://code.claude.com/docs/en/skills) · [ChatGPT](https://help.openai.com/en/articles/20001066-skills-in-chatgpt) · [Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude)

For another assistant, supply [SKILL.md](SKILL.md) and the relevant references. Request JSON and run the CLI locally if the assistant lacks tools. Keep the game's Audio Design Guide in a separate private folder. Example request:

> Read the supplied guide's UI section. The action becomes irreversible at the second flash. Keep dialogue clear. Give me two variants that differ only in attack timing. Render to fresh folders and report what still needs listening.

## Compatibility and limits

Windows x64 with CPython 3.12 is the primary alpha target. Windows tests used cached wheels. Clean public-index installation and hosted CI remain to be confirmed. Linux and macOS are experimental and untested. With matching wheels, try the following from the root.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: -r requirements.txt
.venv/bin/python -m pip check
.venv/bin/python scripts/check_environment.py
```

Check FFmpeg codec availability if encoding fails. Use a compatible build through IMAGEIO_FFMPEG_EXE. Long files and many layers require substantial RAM. Picture comparisons target short sections up to 60 seconds. Browser seeking, playback latency and listening quality require device checks. The local report UI and many detailed references are Korean. Alpha formats may evolve. Review [analysis limits](references/audio_analysis.md) and [security](SECURITY.md).

## License and participation

[MIT](LICENSE) applies to original code and writing. Review [third-party notices](THIRD_PARTY_NOTICES.md), especially Pedalboard, before redistribution. Contributions with small synthetic reproductions are welcome. [Contributing](CONTRIBUTING.md) · [Changes](CHANGELOG.md) · [Roadmap](ROADMAP.md)

For maintainers, run `python tools/package.py` from a reviewed clone with the environment active to build the source ZIP under dist. The repository includes tests and release tooling. The Skill ZIP is for local execution.
