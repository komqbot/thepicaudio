# Try a sound in context

Run these commands with the installed Python from the toolkit root. Start with a writable copy and fresh output names. Recipes resolve their paths relative to the JSON. Keep the example tree together when copying. Each command emits JSON or a local path.

|Question|Command|Inspect|
|---|---|---|
|Can I distinguish confirmation from navigation?| `python scripts/synthesize.py --recipe examples/synthesis/ui-confirm.json` | `examples/synthesis/render-ui-confirm/ui-confirm.wav` |
|What carries an impact?| `python scripts/mix.py --project examples/mechanical-impact.mix.json --stems` | Compare the processed attack and synthetic body in take-mechanical-impact |
|How do layers change at startup?| `python scripts/mix.py --project examples/design/startup.mix.json --stems` | Solo the contact and rotor exports in take-startup |
|How does repetition feel?| `python scripts/mix.py --project examples/ui-sequence.mix.json` | Compare the spacing in take-ui-sequence with the single confirmation |

For a local catalog experiment use a new ID and point the library at the generated render-ui-confirm directory. Follow the [registration instructions](../README.md) and change the search query to "confirm". No commercial recordings are required. The [design cases](../references/sound_design_evaluation.md) are exercises with assumed contexts.

## Picture timing in under a minute of footage

Run `python examples/compare.py` once in a fresh workspace. It calls [scene.py](scene.py) to make a silent three-second test pattern, compiles [the picture cues](picture/dock.cues.json) against [state.csv](picture/state.csv), renders stems through the mixer and writes three timing variants. The orange rectangle meets the line at 1 s. The contact target moves by −100, 0 or +100 ms while the continuous sound stays fixed. Open `outputs/timing/review/index.html` with its sibling files. Loop 0.7–1.3 s and record which version seems aligned before checking the separate key. Retain the original WAVs. For a new run choose a fresh working copy.

For a real shot, inspect the frames first, align event clocks, replace the brief and cue data, then follow the [picture guide](../references/sound_to_picture.md). Confirm rights before sharing previews or reports. The example uses local procedural effects and a generated test pattern.
