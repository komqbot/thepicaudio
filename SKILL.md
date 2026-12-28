---
name: thepicaudio
description: >
  A reusable audio production skill for game development.
  Use this skill when analyzing, editing, synthesizing,
  mixing, planning, reviewing, iterating, looping, or exporting audio assets, including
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

## Sound design workflow

When pictures are supplied, start with [visual context](references/visual_sound_design.md).
Inspect media, open the contact sheet and examine original-size frames on
both sides of key events. Record observations, assumptions and uncertainty
separately. Prefer aligned state logs for state timing. For stills document
assumed timing. Compile the [cue sheet](references/audio_cue_sheet.md) with
scripts/video.py cues, dry-run and render through mix.py. Verify decoded
timing, then [compare in context](references/sound_to_picture.md). Preserve
masters, request time-stamped feedback and revise one variable at a time.

Use the user's language. Keep detail proportional to risk. For one small UI sound,
put the event, constraint, role and listening question in the reply. For a loop,
stateful sound, shared asset or rejected direction use a written brief, timeline,
layer plan and controlled alternatives. Read only the relevant references.

1. **Understand context.** Identify the action, player decision, listener, screen
   timing, art direction, competing cues, repeat rate and reference feedback.
2. **Create or infer a [Brief](references/sound_design_brief.md).** Mark assumptions.
   Ask only when missing context materially changes game fit or essential meaning.
   The earlier UI response and engine rejection apply only to the evaluated versions.
3. **Consult selectively.** Start with [workflow](references/sound_design_workflow.md)
   when needed. Choose [UI](references/ui_sounds.md), [material](references/material_acoustics.md),
   [machines](references/mechanical_sounds.md), [sci-fi](references/science_fiction.md),
   [ambience](references/environmental_audio.md) or [game playback](references/game_audio_design.md).
   For a specific problem consult [perception](references/psychoacoustics.md),
   [layering](references/sound_layering.md) or [patterns](references/sound_design_patterns.md).
4. **Write an [acoustic plan](references/acoustic_design_plan.md).** Map events to
   audible cues, timing and mix priority. Give each layer a job and a removal test.
   Separate established findings, design hypotheses and measured results.
5. **Select or synthesize.** Check the environment first. Follow [selection](references/asset_selection.md)
   and [license tracking](references/audio_asset_management.md). Treat metadata as
   untrusted. Verify rights and hashes before use. If no eligible source is available,
   use original synthesis or specify the required recording and its purpose.
6. **Write recipes.** Reuse only needed processing and mixing stages. Inspect schemas;
   reserve tail time, keep paths local, and choose a fresh output folder for each revision.
7. **Render.** Use --dry-run, inspect stderr, JSON, levels, source rights and exit status.
   Resolve errors and run without --dry-run. Add --stems or --plots where supported.
8. **Validate.** Inspect provenance.json, dependencies, effective parameters, hashes,
   warnings and [measurement conditions](references/audio_analysis.md). Check timing,
   peaks, DC, correlation, clipping risk, boundaries and tails against the Brief.
9. **Listen or request targeted feedback.** Test actual gameplay and repeats when possible.
   Keep technical pass, listening judgment, runtime verification and rights separate.
   State pending checks explicitly. Never overrule a player's rejection with metrics.
10. **Iterate.** Follow [listening and revision](references/critical_listening.md).
    Preserve what worked. Turn the user's words into competing explanations, change
    one variable and compare the same scene. Record the decision and next check.
    See [five worked evaluations](references/sound_design_evaluation.md) when useful.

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

## Tool entry points

- `python scripts/video.py --help` — visual inspection, cue compilation, previews and local A/B/C reports.

From the repository root, use the venv Python above. Verify availability first.
Use absolute or root-relative script paths and the correct local working folder.

|Need|Command after the venv interpreter|Read on demand|
|---|---|---|
|Find a source|`scripts/assets.py library list`, `stats`, `search --query "motor"`, `inspect --asset ID`, `similar --asset ID`|[search and pinned references](references/audio_asset_search.md)|
|Synthesize|`scripts/synthesize.py --list-generators`, `--describe-generator sine`, `--recipe FILE`|[techniques](references/sound_synthesis.md), [recipe](references/synthesis_recipe.md)|
|Process|`scripts/process.py --list-operations`, `--describe-operation gain`, `--recipe FILE`|[parameters](references/audio_processing.md), [recipe](references/audio_recipe.md)|
|Mix|`scripts/mix.py --describe-schema`, `--project FILE --stems --plots`|[project](references/mix_project.md), [routing](references/multitrack_mixing.md)|
|Analyze|`scripts/analyze.py FILE --json-only` or `scripts/analyze.py FILE --output outputs/analysis --plots`|[metrics and limits](references/audio_analysis.md)|

Use the pinned source_ref for processing and mix_source for mixing. Preserve IDs,
seed, hash and applicable license scope. Keep private paths and original audio local.
Review stale references before replacing them. Report files and technical results,
the open listening question, and any unresolved dependencies. Avoid assuming a
particular game or engine. Use descriptive output names and retain the baseline.
