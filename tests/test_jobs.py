import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from ripx_mcp import server


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.folder = self.home / '.ripx-mcp'
        self.jobs = self.folder / 'jobs'
        self.rip = SimpleNamespace(name='Test', file_name='/test.rip', tempo=120,
            start=0, end=5, number_of_bars=2,
            notes=[SimpleNamespace(instrument='Piano'), SimpleNamespace(instrument='Piano')],
            time_range=lambda **args: args, export=self.export)
        self.view = SimpleNamespace(rip=self.rip, bind=lambda event, fn: setattr(self, 'tick', fn))
        code = Path('ripscript/run.py').read_text()
        namespace = {'ripx': SimpleNamespace(current_view=self.view), 'EXPORT_OPTION_SEPARATE_STEMS': 1,
            'EXPORT_OPTION_SEPARATE_LAYERS': 2, 'MIDINOTES': 3, 'WAV24': 4, 'EXPORT_SUCCESS': 0}
        exec(compile(code, 'ripscript/run.py', 'exec'), namespace)
        self.home_patch = patch.dict(os.environ, {'HOME': str(self.home)})
        self.home_patch.start()
        self.addCleanup(self.home_patch.stop)
        namespace['ripscript']()
        self.folder_patch = patch.object(server, 'FOLDER', self.folder)
        self.folder_patch.start()
        self.addCleanup(self.folder_patch.stop)
        self.status_patch = patch.object(server, 'read_status', lambda: {
            'connected': True, 'bridge_version': 3,
            'rip': {'name': self.rip.name, 'file_name': self.rip.file_name}})
        self.status_patch.start()
        self.addCleanup(self.status_patch.stop)

    def export(self, **kwargs):
        path = Path(kwargs['file'])
        if kwargs['type'] == 3:
            path.write_bytes(b'MThd')
        else:
            path.mkdir()
            (path / 'Piano.wav').write_bytes(b'RIFF')
        return 0

    def test_inspection_and_exports(self):
        job = server.ripx_inspect_layers()
        self.tick(None)
        result = server.ripx_job(job['job_id'])
        self.assertEqual(result['layers'], [{'name': 'Piano', 'notes': 2}])
        for kind in ('stems', 'layers', 'midi'):
            destination = str(self.home / kind)
            job = server.ripx_export(destination, kind, 0, 3)
            self.tick(None)
            result = server.ripx_job(job['job_id'])
            self.assertEqual(result['state'], 'complete')
            self.assertTrue(Path(result['output']).exists())
            with self.assertRaises(ValueError):
                server.ripx_export(destination, kind)

    def test_note_inspection_returns_harmonics(self):
        harmonic = SimpleNamespace(multiple=1, volume=SimpleNamespace(db=-8), pitch=SimpleNamespace(midi_number=60))
        self.rip.notes = [SimpleNamespace(instrument='Piano', start=.25, end=.5,
            pitch=SimpleNamespace(midi_number=60), percussion=False, volume=SimpleNamespace(db=-4),
            slices=SimpleNamespace(harmonics=[harmonic]))]
        job = server.ripx_inspect_notes(0, 1, instrument='Piano', harmonics=True)
        self.tick(None)
        result = server.ripx_job(job['job_id'])
        self.assertEqual(result['total'], 1)
        self.assertEqual(result['notes'][0]['harmonics'][0]['volume_db'], -8)

    def test_changed_rip_and_expired_request_do_not_export(self):
        destination = self.home / 'output'
        job = server.ripx_export(str(destination), 'midi')
        self.rip.name = 'Changed'
        self.tick(None)
        self.assertEqual(server.ripx_job(job['job_id'])['state'], 'failed')
        self.assertFalse(destination.exists())
        job = server.ripx_export(str(destination), 'midi')
        pending = self.jobs / (job['job_id'] + '.pending.json')
        data = json.loads(pending.read_text())
        data['created_at'] = time.time() - 61
        pending.write_text(json.dumps(data))
        self.tick(None)
        self.assertEqual(server.ripx_job(job['job_id'])['state'], 'failed')
        self.assertFalse(destination.exists())

    def test_success_without_output_is_failure(self):
        self.rip.export = lambda **kwargs: 0
        job = server.ripx_export(str(self.home / 'empty'), 'midi')
        self.tick(None)
        self.assertEqual(server.ripx_job(job['job_id'])['state'], 'failed')

    def test_rejects_invalid_inputs(self):
        for start, end in [(None, 2), (float('nan'), 3), (4, 3)]:
            with self.assertRaises(ValueError):
                server.ripx_export(str(self.home / 'output'), 'midi', start, end)
        with self.assertRaises(ValueError):
            server.ripx_job('../bad')
