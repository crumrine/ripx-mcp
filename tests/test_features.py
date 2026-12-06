import math
import shutil
import struct
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from ripx_mcp import server


class FeatureTests(unittest.TestCase):
    def test_inspection_and_edit_validation(self):
        with patch.object(server, 'submit', return_value={'state': 'queued'}) as submit:
            server.ripx_inspect_notes(0, 1, 'Piano', harmonics=True)
            self.assertEqual(submit.call_args.args[0], 'inspect_notes')
            with self.assertRaises(ValueError):
                server.ripx_inspect_notes(0, 1, limit=101)
            with self.assertRaises(ValueError):
                server.ripx_inspect_notes(1, 0)
            with tempfile.TemporaryDirectory() as root:
                target = str(Path(root) / 'candidate')
                server.ripx_preview_edit(target, 'Piano', 0, 1, 'harmonic_gain', -3, 2)
                self.assertEqual(submit.call_args.kwargs['harmonic'], 2)
                with self.assertRaises(ValueError):
                    server.ripx_preview_edit(target, '', 0, 1, 'delete')
                with self.assertRaises(ValueError):
                    server.ripx_preview_edit(target, 'Piano', 0, 1, 'quantize', 0)
                with self.assertRaises(ValueError):
                    server.ripx_preview_edit(target, 'Piano', 0, 1, 'gain', 100)

    @unittest.skipUnless(shutil.which('ffmpeg'), 'FFmpeg unavailable')
    def test_saturation_creates_new_file_and_preserves_source(self):
        with tempfile.TemporaryDirectory() as root:
            source = Path(root) / 'source.wav'
            with wave.open(str(source), 'wb') as wav:
                wav.setparams((1, 2, 48000, 4800, 'NONE', 'not compressed'))
                wav.writeframes(b''.join(struct.pack('<h', int(12000 * math.sin(i * .1))) for i in range(4800)))
            original = source.read_bytes()
            result = server.ripx_saturate(str(source), str(Path(root) / 'output'), 12)
            self.assertGreater(Path(result['output']).stat().st_size, 44)
            self.assertEqual(source.read_bytes(), original)
            with self.assertRaises(ValueError):
                server.ripx_saturate(str(source), str(Path(root) / 'output'), 12)

class CopyEditTests(unittest.TestCase):
    def test_edit_operates_on_copy(self):
        import os
        import time
        from types import SimpleNamespace

        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, {'HOME': root}):
            original = Path(root) / 'original.rip'
            original.write_bytes(b'original')
            original_note = SimpleNamespace(instrument='Piano', start=.25, pitch=SimpleNamespace(midi_number=60))
            clone_note = SimpleNamespace(instrument='Piano', start=.25, pitch=SimpleNamespace(midi_number=60))
            clone_note.adjust_volume = lambda by: setattr(clone_note, 'gain', by)

            def export(**kwargs):
                Path(kwargs['file']).write_bytes(b'audio' if kwargs['type'] == 2 else b'rip-copy')
                return 0

            original_rip = SimpleNamespace(name='Original', file_name=str(original), tempo=120, start=0,
                end=2, number_of_bars=1, notes=[original_note], export=export,
                time_range=lambda **kw: kw)
            clone = SimpleNamespace(file_name='', notes=[clone_note], undo_begin=lambda: None,
                undo_end=lambda: None, remove=lambda: None, export=export, time_range=lambda **kw: kw)
            def add_rip(file):
                clone.file_name = file
                return clone
            view = SimpleNamespace(rip=original_rip)
            view.bind = lambda event, fn: setattr(view, 'tick', fn)
            namespace = {'ripx': SimpleNamespace(current_view=view, riplist=SimpleNamespace(add_rip=add_rip)),
                         'RIP': 1, 'WAV24': 2, 'EXPORT_SUCCESS': 0}
            exec(compile(Path('ripscript/run.py').read_text(), 'run.py', 'exec'), namespace)
            namespace['ripscript']()
            jobs = Path(root) / '.ripx-mcp/jobs'
            job = {'operation': 'preview_edit', 'created_at': time.time(), 'rip_name': 'Original',
                   'rip_file': str(original), 'destination': str(Path(root) / 'result'),
                   'instrument': 'Piano', 'start': 0, 'end': 1, 'pitch_min': 0, 'pitch_max': 127,
                   'action': 'gain', 'amount': -2, 'max_notes': 10}
            import json
            (jobs / ('a' * 32 + '.pending.json')).write_text(json.dumps(job))
            view.tick(None)
            result = json.loads((jobs / ('a' * 32 + '.result.json')).read_text())
            self.assertEqual(result['state'], 'complete')
            self.assertEqual(result['affected'], 1)
            self.assertEqual(clone_note.gain, -2)
            self.assertFalse(hasattr(original_note, 'gain'))
            self.assertEqual(original.read_bytes(), b'original')
