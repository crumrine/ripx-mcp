"""MCP access to RipX through its local RipScript bridge."""
import json
import math
import os
import shutil
import subprocess
import time
import uuid
from pathlib import Path

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("RipX")
FOLDER = Path.home() / ".ripx-mcp"
STATUS = FOLDER / "status.json"


def read_status(path=STATUS, now=None):
    try:
        data = json.loads(path.read_text())
        updated = data["updated_at"]
        if not isinstance(updated, (int, float)) or not math.isfinite(updated):
            raise ValueError("invalid timestamp")
        age = (time.time() if now is None else now) - updated
        if age < -5 or age > 10:
            return {"connected": False, "reason": "RipScript status is stale; start the bridge in RipX."}
        if data["rip"] is not None and not isinstance(data["rip"], dict):
            raise ValueError("invalid rip")
        return {"connected": True, "rip": data["rip"], "updated_at": updated,
                "bridge_version": data.get("bridge_version", 1)}
    except (OSError, ValueError, KeyError, TypeError):
        return {"connected": False, "reason": "No valid RipScript status; start the bridge in RipX."}


def submit(operation, **arguments):
    status = read_status()
    if not status["connected"] or status.get("bridge_version") not in (2, 3):
        raise ValueError("Open a Rip and start the current RipScript bridge first")
    if operation != "inspect_layers" and status.get("bridge_version") != 3:
        raise ValueError("Restart the version 3 RipScript bridge for this operation")
    rip = status["rip"] or {}
    if operation not in ("list_rips", "open_rip", "close_rip") and not rip.get("file_name"):
        raise ValueError("Current Rip has no identifiable file name")
    job_id = uuid.uuid4().hex
    folder = FOLDER / "jobs"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    job = {"operation": operation, "created_at": time.time(), "rip_name": rip.get("name"),
           "rip_file": rip.get("file_name"), **arguments}
    temporary = folder / (job_id + ".tmp")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as output:
        json.dump(job, output, allow_nan=False)
    temporary.replace(folder / (job_id + ".pending.json"))
    return {"job_id": job_id, "state": "queued", "rip": rip.get("name")}


@mcp.tool()
def ripx_status() -> dict:
    """Get the current Rip and bridge status."""
    return read_status()


@mcp.tool()
def ripx_inspect_layers() -> dict:
    """Queue inspection of instrument names and note counts in the current Rip."""
    return submit("inspect_layers")


@mcp.tool()
def ripx_list_rips() -> dict:
    """List Rips in the current RipX list."""
    return submit("list_rips")


@mcp.tool()
def ripx_open_rip(path: str) -> dict:
    """Add an existing absolute .rip file to the RipX list; it may not become the current Rip."""
    source = Path(path).expanduser()
    if not source.is_absolute() or not source.is_file() or source.suffix.lower() != ".rip":
        raise ValueError("path must be an existing absolute .rip file")
    return submit("open_rip", path=str(source))


@mcp.tool()
def ripx_close_rip(path: str) -> dict:
    """Remove a Rip from the list by path. RipX saves it first if modified."""
    source = Path(path).expanduser()
    if not source.is_absolute() or source.suffix.lower() != ".rip":
        raise ValueError("path must be an absolute .rip path")
    return submit("close_rip", path=str(source))


@mcp.tool()
def ripx_inspect_notes(start: float, end: float, instrument: str = "", offset: int = 0,
                       limit: int = 100, harmonics: bool = False) -> dict:
    """Queue a paginated note inventory, optionally including harmonic levels and pitches."""
    if not all(math.isfinite(x) for x in (start, end)) or not 0 <= start < end:
        raise ValueError("invalid time range")
    if not 0 <= offset or not 1 <= limit <= 100:
        raise ValueError("invalid pagination; limit must be 1 to 100")
    return submit("inspect_notes", start=start, end=end, instrument=instrument,
                  offset=offset, limit=limit, harmonics=harmonics)


@mcp.tool()
def ripx_audition(start: float, end: float) -> dict:
    """Play a time range of the current Rip through RipX's configured audio output."""
    if not all(math.isfinite(x) for x in (start, end)) or not 0 <= start < end:
        raise ValueError("invalid time range")
    return submit("audition", start=start, end=end)


@mcp.tool()
def ripx_save_copy(destination: str) -> dict:
    """Save the current Rip to copy.rip inside a new destination directory."""
    path = Path(destination).expanduser()
    if not path.is_absolute() or path.exists() or not path.parent.is_dir():
        raise ValueError("destination must be a new absolute path with an existing parent")
    return submit("save_copy", destination=str(path))


@mcp.tool()
def ripx_export(destination: str, kind: str, start: float | None = None,
                end: float | None = None, audio_format: str = "wav24",
                sample_rate: int = 48000, midi_detail: str = "simple") -> dict:
    """Queue an export into a new directory. kind: stems, layers, mix, midi, or midi_layers."""
    if kind not in ("stems", "layers", "mix", "midi", "midi_layers"):
        raise ValueError("invalid export kind")
    if audio_format not in ("wav16", "wav24", "wav32", "flac16", "flac32"):
        raise ValueError("invalid audio format")
    if not 6000 <= sample_rate <= 192000 or midi_detail not in ("simple", "detailed"):
        raise ValueError("invalid sample rate or MIDI detail")
    path = Path(destination).expanduser()
    if not path.is_absolute() or path.exists() or not path.parent.is_dir():
        raise ValueError("destination must be a new absolute path with an existing parent")
    if (start is None) != (end is None):
        raise ValueError("start and end must be provided together")
    if start is not None and not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end):
        raise ValueError("invalid time range")
    return submit(kind, destination=str(path), start=start, end=end, audio_format=audio_format,
                  sample_rate=sample_rate, midi_detail=midi_detail)


@mcp.tool()
def ripx_preview_edit(destination: str, instrument: str, start: float, end: float,
                      action: str, amount: float = 0, harmonic: int = 1,
                      pitch_min: float = 0, pitch_max: float = 127, max_notes: int = 100) -> dict:
    """Edit selected notes in a new Rip copy and export before/after WAVs. Actions: gain, transpose, move, quantize, stretch, delete, harmonic_gain."""
    path = Path(destination).expanduser()
    if not path.is_absolute() or path.exists() or not path.parent.is_dir():
        raise ValueError("destination must be a new absolute directory with an existing parent")
    if not instrument or action not in ("gain", "transpose", "move", "quantize", "stretch", "delete", "harmonic_gain"):
        raise ValueError("instrument and valid action are required")
    if not all(math.isfinite(x) for x in (start, end, amount, pitch_min, pitch_max)) or not 0 <= start < end or not 0 <= pitch_min <= pitch_max <= 127:
        raise ValueError("invalid time or pitch range")
    bounds = {"gain": (-24, 12), "harmonic_gain": (-24, 12), "transpose": (-24, 24), "move": (-5, 5), "quantize": (0.01, 5), "stretch": (0.25, 4), "delete": (0, 0)}
    if not bounds[action][0] <= amount <= bounds[action][1] or not 1 <= harmonic <= 48 or not 1 <= max_notes <= 1000:
        raise ValueError("amount, harmonic, or max_notes is out of range")
    return submit("preview_edit", destination=str(path), instrument=instrument, start=start, end=end,
                  action=action, amount=amount, harmonic=harmonic, pitch_min=pitch_min,
                  pitch_max=pitch_max, max_notes=max_notes)


@mcp.tool()
def ripx_saturate(source: str, destination: str, drive_db: float = 6.0) -> dict:
    """Make a new 24-bit WAV using FFmpeg soft clipping. This is not RipX's native saturation."""
    source_path = Path(source).expanduser()
    target = Path(destination).expanduser()
    if not source_path.is_absolute() or not source_path.is_file():
        raise ValueError("source must be an existing absolute audio file")
    if not target.is_absolute() or target.exists() or not target.parent.is_dir():
        raise ValueError("destination must be a new absolute directory with an existing parent")
    if not math.isfinite(drive_db) or not 0 <= drive_db <= 24:
        raise ValueError("drive_db must be between 0 and 24")
    executable = shutil.which("ffmpeg")
    if not executable:
        raise RuntimeError("FFmpeg with the asoftclip filter is required")
    target.mkdir(mode=0o700)
    output = target / "saturated.wav"
    filters = f"volume={drive_db}dB,asoftclip=type=tanh:oversample=4,volume={-drive_db}dB"
    process = subprocess.run([executable, "-nostdin", "-v", "error", "-n", "-i", str(source_path),
                              "-af", filters, "-c:a", "pcm_s24le", str(output)],
                             capture_output=True, text=True, timeout=600)
    if process.returncode or not output.is_file() or not output.stat().st_size:
        raise RuntimeError(f"FFmpeg failed; partial output may be in {target}: {process.stderr[-1000:]}")
    return {"output": str(output), "drive_db": drive_db, "processor": "FFmpeg asoftclip"}


@mcp.tool()
def ripx_job(job_id: str) -> dict:
    """Read a queued, running, completed, or failed job by its ID. Never retries an export."""
    if len(job_id) != 32 or any(c not in "0123456789abcdef" for c in job_id):
        raise ValueError("invalid job ID")
    folder = FOLDER / "jobs"
    result = folder / (job_id + ".result.json")
    if result.exists():
        return {"job_id": job_id, **json.loads(result.read_text())}
    for state in ("running", "pending"):
        if (folder / (job_id + "." + state + ".json")).exists():
            return {"job_id": job_id, "state": state}
    if result.exists():
        return {"job_id": job_id, **json.loads(result.read_text())}
    return {"job_id": job_id, "state": "unknown"}


def main():
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
