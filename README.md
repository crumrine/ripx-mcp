# RipX MCP

A local MCP bridge for **RipX DAW PRO**. Inspect Rips, notes and harmonics; audition passages; export stems and MIDI; and create edited Rip copies with before/after audio. The bridge and RipX must run on the same computer.

## Setup

1. In RipX DAW PRO, open **Panels → RipScripts**. Use the panel's create-script control, choose **Blank**, and name it `RipX MCP`.
2. In the RipScript Editor, replace the generated code with [`ripscript/run.py`](ripscript/run.py), save, and run it with Command-R on macOS (Ctrl-R on Windows). Run it again after restarting RipX. When upgrading, stop the old RipScript, replace its code in the editor, and run the new one; RipX may cache script contents even when the file changes on disk.
3. Install Python 3.10+ and this package, for example `python -m pip install .` from this directory. The optional saturation tool also requires FFmpeg with the `asoftclip` filter on PATH.
4. Configure your MCP client with a stdio server command of `ripx-mcp` (use its full path if the client cannot find it). For Codex, add:

   ```toml
   [mcp_servers.ripx]
   command = "/absolute/path/to/ripx-mcp"
   ```

## Tools

- `ripx_status` reports the current Rip and bridge version. A snapshot more than 10 seconds old is disconnected. New tools require version 3 of the RipScript.
- `ripx_list_rips` lists Rips, including sound palettes. `ripx_open_rip` adds an existing `.rip` file to the list; it does not guarantee that file becomes the current Rip. Name collisions are rejected. `ripx_close_rip` removes the specified Rip from the list; **RipX saves it first if modified**.
- `ripx_inspect_layers` returns note instrument names and counts. `ripx_inspect_notes` lists notes in a time range with instrument, pitch, timing and level; optional harmonic detail includes harmonic number, pitch and level. Pagination limits each response to 100 notes. The layer inventory does not report empty layers, mute or solo states, unpitched material without notes, or stem-group assignments.
- `ripx_audition` plays a time range through RipX's current audio output. `ripx_save_copy` exports the current Rip to a new directory.
- `ripx_export` exports `stems`, `layers`, `mix`, `midi`, or `midi_layers` to a new directory. Audio can be WAV 16/24/32-bit or FLAC 16/32-bit, at 6–192 kHz; MIDI can be simple or detailed. Optional start and end times select a range. RipX exports audible layers according to its current mute, solo and stem-group settings.
- `ripx_preview_edit` saves an isolated Rip copy, applies an edit to matching notes, then exports `before.wav` and `after.wav`. Select an instrument, time range and optional pitch range; a note is included when its onset falls within that range. Actions are `gain` (dB), `transpose` (semitones), `move` (seconds), `quantize` (grid interval in seconds from time zero), `stretch` (duration multiplier), `delete`, and `harmonic_gain` (dB applied to an existing harmonic). `max_notes` bounds the selection. Results report matching and affected counts. The comparison WAVs are not loudness-matched. The copied Rip is saved and removed from the RipX list; the original is not edited by this operation.
- `ripx_saturate` renders a separate 24-bit WAV from an existing audio file using FFmpeg's oversampled soft clipper and a 0–24 dB drive with simple gain compensation. **This is not RipX's native Saturation effect.** The input is not modified; compare by ear at matched loudness.
- `ripx_job` reads a queued job by ID. Jobs are asynchronous; poll until `complete` or `failed`. Do not automatically resubmit an uncertain job. RipX checks the active Rip's name and file path before starting project-specific operations. Jobs waiting over 60 seconds fail without running. A job left `running` after RipX quits has an uncertain outcome; inspect its output before deciding what to do.

Destinations must be new absolute directories with existing parents. They are created exclusively; an existing destination is never intentionally overwritten. A failed or interrupted operation may leave partial files there. Exports and copies use the current project state at execution time, including unsaved edits; the bridge does not freeze the project while a job is waiting. A Rip copy is a separate creative candidate and requires listening review.

## Current limitations

The RipScript API included with RipX 9 does not document starting the audio ripper, selecting separation settings or controlling the native Saturation effect. Open or separate source audio in RipX first. The bridge does not expose split/join, automatic cleanup, stem-group or mute/solo controls, or adding new harmonics. Harmonic gain changes existing harmonics only. Short preview exports are not a full sound-on review.

Status and job receipts, including current Rip names and paths, are stored under `~/.ripx-mcp` with user-only permissions by default. Your MCP client and other processes running as your user can read them. Audio stays local unless your client or other software shares it. Remove old receipts when no longer needed.

Tested on macOS with RipX DAW PRO 9.0.0 using short passages from a real Rip. Other platforms and versions are untested. Not affiliated with Hit'n'Mix.
