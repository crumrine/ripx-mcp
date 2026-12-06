"""Read-only MCP access to the status published by RipX's RipScript."""
import json
import math
import time
from pathlib import Path

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("RipX")
STATUS = Path.home() / ".ripx-mcp" / "status.json"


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
        return {"connected": True, "rip": data["rip"], "updated_at": updated}
    except (OSError, ValueError, KeyError, TypeError):
        return {"connected": False, "reason": "No valid RipScript status; start the bridge in RipX."}


@mcp.tool()
def ripx_status() -> dict:
    """Get the current Rip name, tempo, time range and bar count, or bridge status."""
    return read_status()


def main():
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
