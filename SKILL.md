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

## Output Requirements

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
