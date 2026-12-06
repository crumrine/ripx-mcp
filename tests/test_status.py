import json
import tempfile
import unittest
from pathlib import Path

from ripx_mcp.server import read_status


class StatusTests(unittest.TestCase):
    def test_missing_stale_and_fresh_status(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "status.json"
            self.assertFalse(read_status(path, now=100)["connected"])
            path.write_text(json.dumps({"updated_at": 80, "rip": None}))
            self.assertFalse(read_status(path, now=100)["connected"])
            path.write_text(json.dumps({"updated_at": 99, "rip": {"name": "Example"}}))
            self.assertEqual(read_status(path, now=100)["rip"]["name"], "Example")
            path.write_text('{"updated_at": NaN, "rip": null}')
            self.assertFalse(read_status(path, now=100)["connected"])
