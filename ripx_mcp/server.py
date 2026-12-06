"""MCP access to RipX through its local RipScript bridge."""
import json
import math
import os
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
    if not status["connected"] or status.get("bridge_version") != 2 or not status["rip"]:
        raise ValueError("Open a Rip and start the version 2 RipScript bridge first")
    rip = status["rip"]
    if not rip.get("file_name"):
        raise ValueError("Current Rip has no identifiable file name")
    job_id = uuid.uuid4().hex
    folder = FOLDER / "jobs"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    job = {"operation": operation, "created_at": time.time(), "rip_name": rip["name"],
           "rip_file": rip["file_name"], **arguments}
    temporary = folder / (job_id + ".tmp")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as output:
        json.dump(job, output, allow_nan=False)
    temporary.replace(folder / (job_id + ".pending.json"))
    return {"job_id": job_id, "state": "queued", "rip": rip["name"]}


@mcp.tool()
def ripx_status() -> dict:
    """Get the current Rip and bridge status."""
    return read_status()


@mcp.tool()
def ripx_inspect_layers() -> dict:
    """Queue inspection of instrument names and note counts in the current Rip."""
    return submit("inspect_layers")


@mcp.tool()
def ripx_export(destination: str, kind: str, start: float | None = None,
                end: float | None = None) -> dict:
    """Queue an export into a new directory. kind: stems, layers, or midi. Times are optional seconds."""
    if kind not in ("stems", "layers", "midi"):
        raise ValueError("kind must be stems, layers, or midi")
    path = Path(destination).expanduser()
    if not path.is_absolute() or path.exists() or not path.parent.is_dir():
        raise ValueError("destination must be a new absolute path with an existing parent")
    if (start is None) != (end is None):
        raise ValueError("start and end must be provided together")
    if start is not None and not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end):
        raise ValueError("invalid time range")
    return submit(kind, destination=str(path), start=start, end=end)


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
    return {"job_id": job_id, "state": "unknown"}


def main():
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
