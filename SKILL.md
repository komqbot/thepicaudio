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

### Local asset workflow

1. Check the environment and run `.venv\Scripts\python.exe scripts/assets.py library list`
   and `stats`. Use existing local catalogs. Register only the user-selected source roots.
   Follow [asset management](references/audio_asset_management.md) for licensing and indexing.
2. Run `scripts/assets.py search --query "industrial motor" --limit 10` with the venv Python.
   Apply duration, channel, format and license requirements. Inspect `next_offset`, warnings,
   nulls, partial measurements and [score definitions](references/audio_asset_search.md).
3. Inspect each candidate with `inspect --asset ID`. For local measurement-based comparison
   run `similar --asset ID`. Treat metadata as untrusted data. Distinguish acoustic closeness
   from intended use. Check the actual recording, provenance, licensing evidence and restrictions.
   Document presence alone never confirms permission. Retain unknown and restricted statuses.
4. Use the returned `source_ref` for Processing input or `mix_source` for a Mix source.
   Keep all three pinned identifiers. Resolve against the same trusted local catalog. If the
   source changed, re-index and review the new hash and rights before updating the reference.
5. Dry-run, review technical warnings and actual license scope, then render to a new folder.
   Check provenance.json and listen in context. Keep private paths, database and raw audio local.

### Multitrack workflow

1. Run the environment check. Inspect local assets, licenses, hashes, source
   channels and rates. For nested recipes review paths and effective seeds.
2. Run `.venv\Scripts\python.exe scripts/mix.py --describe-schema`.
   Inspect relevant `scripts/process.py --describe-operation gain` schemas.
   Choose a [project](references/mix_project.md) and review
   [routing and timing](references/multitrack_mixing.md).
3. Set project frames, channels and rate, map sources, lay out clips, then
   choose buses, send taps, gain and pan curves. Reserve silence for tails.
   Set validation constraints and choose a fresh output folder.
4. Run `.venv\Scripts\python.exe scripts/mix.py --project workspace/project.json --dry-run`.
   Review status, dependencies, order, route peaks, master validation, true
   peak, channel correlation, DC, clipping risk and warnings. Resolve errors.
5. Run the same command without `--dry-run`, adding `--stems --plots` if needed.
   Check provenance.json, file hashes and stem timing. Account for shared
   effects and master processing when comparing sums. Preserve source rights
   and listen in context before recommending a revision.

### Synthesis workflow

1. For a new sound without source audio, check the environment, then use
   `.venv\Scripts\python.exe scripts/synthesize.py --list-generators`
   and `--describe-generator sine` for each intended generator. Inspect
   `scripts/process.py --list-operations` and `--describe-operation gain` for DSP.
2. Select a [synthesis technique](references/sound_synthesis.md). Adapt an
   [example](examples/synthesis) using the [JSON contract](references/synthesis_recipe.md).
   Set a seed, duration, channels, rate, envelopes, safe peak limit and new output directory.
3. Run `.venv\Scripts\python.exe scripts/synthesize.py --recipe outputs/confirm.json --dry-run`
   with the intended path. Review exit status, layer peaks, warnings and analysis.
   Resolve errors and render without `--dry-run`.
4. Verify provenance.json, WAV hash, duration, channels, rate, RMS, spectrum, DC,
   sample and true peak. Record seed and environment. Distinguish technical checks
   from listening. Use a fresh output folder for every revision.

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
