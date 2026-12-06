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
		data = {"updated_at": time.time(), "bridge_version": 3, "rip": None}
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
				if job["operation"] not in ("list_rips", "open_rip", "close_rip") and (rip is None or rip.name != job["rip_name"] or rip.file_name != job["rip_file"]):
					raise ValueError("The current Rip changed; request was not run")
				if job["operation"] == "list_rips":
					result = {"state": "complete", "rips": [{"name": item.name, "file_name": item.file_name} for item in ripx.riplist.rips]}
				elif job["operation"] == "open_rip":
					path = job["path"]
					if not os.path.isabs(path) or not os.path.isfile(path) or not path.lower().endswith(".rip"):
						raise ValueError("path must be an existing absolute .rip file")
					name = os.path.splitext(os.path.basename(path))[0]
					items = list(ripx.riplist.rips)
					if any(os.path.realpath(item.file_name) == os.path.realpath(path) for item in items if item.file_name):
						result = {"state": "complete", "already_open": True, "path": path}
					elif any(item.name == name for item in items):
						raise ValueError("A Rip with the same name is already in the list")
					else:
						opened = ripx.riplist.add_rip(file=path)
						if opened is None or os.path.realpath(opened.file_name) != os.path.realpath(path):
							raise RuntimeError("RipX did not confirm the requested file")
						result = {"state": "complete", "already_open": False, "path": path, "name": opened.name}
				elif job["operation"] == "close_rip":
					path = os.path.realpath(job["path"])
					items = [item for item in ripx.riplist.rips if item.file_name and os.path.realpath(item.file_name) == path]
					if len(items) != 1: raise ValueError("Expected exactly one matching open Rip")
					items[0].remove()
					result = {"state": "complete", "path": path, "note": "RipX saves modified Rips when removing them"}
				elif job["operation"] == "inspect_layers":
					counts = {}
					for note in rip.notes:
						name = note.instrument or "(unassigned)"
						counts[name] = counts.get(name, 0) + 1
					result = {"state": "complete", "layers": [{"name": name, "notes": count} for name, count in sorted(counts.items())]}
				elif job["operation"] == "inspect_notes":
					matched = []
					for note in rip.notes:
						if job.get("instrument") and note.instrument != job["instrument"]: continue
						if note.end <= job["start"] or note.start >= job["end"]: continue
						info = {"instrument": note.instrument, "start": note.start, "end": note.end,
							"pitch": note.pitch.midi_number, "percussion": note.percussion,
							"volume_db": note.volume.db}
						matched.append((info, note))
					matched.sort(key=lambda n: (n[0]["start"], n[0]["pitch"]))
					page = matched[job["offset"]:job["offset"] + job["limit"]]
					if job.get("harmonics"):
						for info, note in page:
							info["harmonics"] = [{"multiple": h.multiple, "volume_db": h.volume.db,
								"pitch": h.pitch.midi_number} for h in note.slices.harmonics]
					result = {"state": "complete", "total": len(matched),
						"notes": [info for info, note in page]}
				elif job["operation"] == "audition":
					rip.time_range(start=job["start"], end=job["end"]).play()
					result = {"state": "complete", "start": job["start"], "end": job["end"]}
				elif job["operation"] == "save_copy":
					destination = job["destination"]
					if not os.path.isabs(destination) or not os.path.isdir(os.path.dirname(destination)):
						raise ValueError("Destination must be an absolute path with an existing parent")
					os.mkdir(destination, 0o700)
					path = os.path.join(destination, "copy.rip")
					code = rip.export(file=path, type=RIP)
					if code != EXPORT_SUCCESS or not os.path.isfile(path) or os.path.getsize(path) == 0:
						raise RuntimeError("RipX failed to save a copy; output may be incomplete in %s" % destination)
					result = {"state": "complete", "output": path}
				elif job["operation"] == "preview_edit":
					destination = job["destination"]
					if not os.path.isabs(destination) or not os.path.isdir(os.path.dirname(destination)):
						raise ValueError("Destination must be an absolute path with an existing parent")
					os.mkdir(destination, 0o700)
					path = os.path.join(destination, "ripx-mcp-" + filename[:32] + ".rip")
					if rip.export(file=path, type=RIP) != EXPORT_SUCCESS or not os.path.isfile(path):
						raise RuntimeError("Could not save the isolated Rip copy")
					before = os.path.join(destination, "before.wav")
					selection = rip.time_range(start=job["start"], end=job["end"])
					if rip.export(file=before, type=WAV24, sample_rate=48000, channels=2, selection=selection) != EXPORT_SUCCESS:
						raise RuntimeError("Could not export the before comparison")
					clone = ripx.riplist.add_rip(file=path)
					if clone is None or os.path.realpath(clone.file_name) != os.path.realpath(path) or os.path.realpath(clone.file_name) == os.path.realpath(rip.file_name):
						raise RuntimeError("Could not verify the isolated Rip copy")
					try:
						notes = [note for note in clone.notes if note.instrument == job["instrument"]
							and job["start"] <= note.start < job["end"]
							and job["pitch_min"] <= note.pitch.midi_number <= job["pitch_max"]]
						if not notes or len(notes) > job["max_notes"]:
							raise ValueError("Selection contains %d notes; limit is %d" % (len(notes), job["max_notes"]))
						if job["action"] == "move" and any(note.start + job["amount"] < 0 for note in notes):
							raise ValueError("Moving would place a note before zero")
						affected = 0
						clone.undo_begin()
						try:
							for note in notes:
								if job["action"] == "gain": note.adjust_volume(by=job["amount"])
								elif job["action"] == "transpose": note.adjust_pitch(by=job["amount"])
								elif job["action"] == "move": note.move_to(time=note.start + job["amount"])
								elif job["action"] == "quantize": note.move_to(time=round(note.start / job["amount"]) * job["amount"])
								elif job["action"] == "stretch": note.stretch(duration=note.duration * job["amount"])
								elif job["action"] == "delete": note.delete()
								elif job["action"] == "harmonic_gain":
									if job["harmonic"] <= note.number_of_harmonics:
										harmonic = note.slices.harmonic(job["harmonic"])
										harmonic.volume.db += job["amount"]
									else: continue
								else: raise ValueError("Unknown action")
								affected += 1
						finally:
							clone.undo_end()
						after = os.path.join(destination, "after.wav")
						selection = clone.time_range(start=job["start"], end=job["end"])
						if clone.export(file=after, type=WAV24, sample_rate=48000, channels=2, selection=selection) != EXPORT_SUCCESS:
							raise RuntimeError("Could not export the after comparison")
						result = {"state": "complete", "rip_copy": path, "before": before, "after": after, "notes": len(notes), "affected": affected}
					finally:
						clone.remove()
				elif job["operation"] in ("stems", "layers", "mix", "midi", "midi_layers"):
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
					is_midi = kind in ("midi", "midi_layers")
					separate = kind in ("stems", "layers", "midi_layers")
					audio_format = job.get("audio_format", "wav24")
					extension = ".mid" if is_midi else (".flac" if audio_format.startswith("flac") else ".wav")
					path = os.path.join(destination, kind if separate else ("notes" if is_midi else "mix") + extension)
					options = {"stems": EXPORT_OPTION_SEPARATE_STEMS, "layers": EXPORT_OPTION_SEPARATE_LAYERS,
						"midi_layers": EXPORT_OPTION_SEPARATE_LAYERS, "midi": 0, "mix": 0}[kind]
					file_type = (MIDI if job.get("midi_detail") == "detailed" else MIDINOTES) if is_midi else globals()[audio_format.upper()]
					code = rip.export(file=path, type=file_type,
						sample_rate=0 if is_midi else job.get("sample_rate", 48000), channels=2,
						selection=selection, options=options)
					if code != EXPORT_SUCCESS:
						raise RuntimeError("RipX export failed (code: %s); output may be incomplete in %s" % (code, destination))
					if separate:
						valid = os.path.isdir(path) and any(name.lower().endswith(extension) and os.path.getsize(os.path.join(path, name)) > 0 for name in os.listdir(path))
					else:
						valid = os.path.isfile(path) and os.path.getsize(path) > 0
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
