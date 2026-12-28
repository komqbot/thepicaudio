---
name: thepicaudio
description: >
  A reusable audio production skill for game development.
  Use this skill when analyzing, editing, synthesizing,
  mixing, looping, or exporting audio assets, including
  sound effects, ambience, UI sounds, and procedural audio.
---

# ThePicAudio

## Purpose

Produce high-quality, reusable audio assets for games
through reproducible, script-based audio processing.

## Core Principles

- Never overwrite original audio assets.
- Preserve source information and licensing metadata.
- Prefer reproducible processing over manual operations.
- Validate generated audio before delivery.
- Avoid clipping and unintended audio artifacts.
- Do not claim subjective audio quality without listening.
- Communicate with the user in their preferred language.

## Workflow

1. Understand the requested audio and its intended use.
2. Inspect available source audio files.
3. Design an audio processing pipeline.
4. Execute the pipeline using available tools.
5. Analyze and validate the resulting audio.
6. Export the processed audio for user review.
7. Refine the result based on user feedback.

## Tools

Prefer the following tools when available:

- Python
- NumPy
- SciPy
- SoundFile
- Pedalboard
- librosa
- FFmpeg

Do not assume that a tool is installed.
Verify availability before using it.

### Windows environment

From the repository root, run `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/setup.ps1`
with 64-bit Python 3.12 available. Use `.venv\Scripts\python.exe` for scripts.
Before processing, run `.venv\Scripts\python.exe scripts/check_environment.py`
and resolve any nonzero exit. Locate FFmpeg via `imageio_ffmpeg.get_ffmpeg_exe()`.

## Output Requirements

### Recipe workflow

1. Check the environment and inspect source metadata, licensing and analysis.
2. Run `.venv\Scripts\python.exe scripts/process.py --list-operations` and
   `--describe-operation pitch_shift` (substitute each intended operation).
   Check [operation conditions](references/audio_processing.md).
3. Write a [versioned recipe](references/audio_recipe.md) near the source.
   Use relative paths, a fresh output folder and explicit validation limits.
4. Run `.venv\Scripts\python.exe scripts/process.py --recipe workspace/recipe.json --dry-run`.
   Check the exit status and JSON. Resolve errors before running without
   `--dry-run`. Use `--plots` when visual comparison helps.
5. Inspect provenance.json, including hashes, applied parameters, validation,
   warnings, before/after and delta. Distinguish intermediate float peaks from
   playback clipping risk. Preserve licensing records and review by ear.

Run `.venv\Scripts\python.exe scripts/analyze.py input.wav --json-only` for
one JSON line per successful input. Pass additional paths for batches.
Use `--output outputs/analysis --plots` instead of `--json-only` for a saved
report and six PNGs. Check stderr and exit status. Review warnings, nulls
and [measurement conditions](references/audio_analysis.md) before making
decisions. Never infer artistic quality or audible defects from metrics alone.

- Preserve original source files.
- Use descriptive output filenames.
- Record processing parameters.
- Report technical validation results.
- Clearly distinguish verified properties from
  subjective sound quality.

## Game Audio

Support engine-independent audio production.

Do not assume a specific game engine unless the
user explicitly identifies one.
