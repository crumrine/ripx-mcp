"""
Description: Read-only status bridge for RipX MCP
Category: My RipScripts
"""
import json
import os
import time


def ripscript():
	folder = os.path.expanduser("~/.ripx-mcp")
	os.makedirs(folder, mode=0o700, exist_ok=True)
	view = ripx.current_view

	def update(event):
		rip = ripx.current_view.rip
		data = {"updated_at": time.time(), "rip": None}
		if rip is not None:
			data["rip"] = {"name": rip.name, "tempo": rip.tempo,
				"start": rip.start, "end": rip.end, "bars": rip.number_of_bars}
		temporary = os.path.join(folder, "status.tmp")
		fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
		with os.fdopen(fd, "w") as output:
			json.dump(data, output)
		os.replace(temporary, os.path.join(folder, "status.json"))

	view.bind("<Timer-2000>", update)
