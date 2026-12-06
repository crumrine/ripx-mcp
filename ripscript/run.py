"""
Description: RipX MCP bridge
Category: My RipScripts
"""
import json
import math
import os
import time


def ripscript():
	folder = os.path.expanduser("~/.ripx-mcp")
	jobs = os.path.join(folder, "jobs")
	os.makedirs(jobs, mode=0o700, exist_ok=True)
	view = ripx.current_view

	def write_json(path, data):
		temporary = path + ".tmp"
		fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
		with os.fdopen(fd, "w") as output:
			json.dump(data, output)
		os.replace(temporary, path)

	def update(event):
		rip = ripx.current_view.rip
		data = {"updated_at": time.time(), "bridge_version": 2, "rip": None}
		if rip is not None:
			data["rip"] = {"name": rip.name, "file_name": rip.file_name, "tempo": rip.tempo,
				"start": rip.start, "end": rip.end, "bars": rip.number_of_bars}
		write_json(os.path.join(folder, "status.json"), data)
		for filename in sorted(os.listdir(jobs)):
			if not filename.endswith(".pending.json"):
				continue
			pending = os.path.join(jobs, filename)
			running = pending.replace(".pending.json", ".running.json")
			try:
				os.rename(pending, running)
			except FileNotFoundError:
				continue
			result = {"state": "failed"}
			try:
				with open(running) as source:
					job = json.load(source)
				if time.time() - job["created_at"] > 60:
					raise ValueError("Request expired before RipX could start it")
				if rip is None or rip.name != job["rip_name"] or rip.file_name != job["rip_file"]:
					raise ValueError("The current Rip changed; request was not run")
				if job["operation"] == "inspect_layers":
					counts = {}
					for note in rip.notes:
						name = note.instrument or "(unassigned)"
						counts[name] = counts.get(name, 0) + 1
					result = {"state": "complete", "layers": [{"name": name, "notes": count} for name, count in sorted(counts.items())]}
				elif job["operation"] in ("stems", "layers", "midi"):
					destination = job["destination"]
					if not os.path.isabs(destination) or not os.path.isdir(os.path.dirname(destination)):
						raise ValueError("Destination must be an absolute path with an existing parent")
					selection = 0
					if job.get("start") is not None:
						start, end = job["start"], job["end"]
						if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end):
							raise ValueError("Invalid time range")
						selection = rip.time_range(start=start, end=end)
					os.mkdir(destination, 0o700)
					kind = job["operation"]
					path = os.path.join(destination, "notes.mid" if kind == "midi" else kind)
					options = {"stems": EXPORT_OPTION_SEPARATE_STEMS, "layers": EXPORT_OPTION_SEPARATE_LAYERS, "midi": 0}[kind]
					code = rip.export(file=path, type=MIDINOTES if kind == "midi" else WAV24,
						sample_rate=48000 if kind != "midi" else 0, channels=2,
						selection=selection, options=options)
					if code != EXPORT_SUCCESS:
						raise RuntimeError("RipX export failed (code: %s); output may be incomplete in %s" % (code, destination))
					if kind == "midi":
						valid = os.path.isfile(path) and os.path.getsize(path) > 0
					else:
						valid = os.path.isdir(path) and any(name.lower().endswith(".wav") and os.path.getsize(os.path.join(path, name)) > 0 for name in os.listdir(path))
					if not valid:
						raise RuntimeError("RipX reported success but produced no output in %s" % destination)
					result = {"state": "complete", "output": path, "operation": kind}
				else:
					raise ValueError("Unknown operation")
			except Exception as error:
				result["error"] = str(error)
			write_json(running.replace(".running.json", ".result.json"), result)
			os.remove(running)
			break

	view.bind("<Timer-1000>", update)
