"""Dependency-free checks for RC15 FFmpeg argument construction."""
import importlib.util
from pathlib import Path
import unittest

path=Path(__file__).resolve().parents[1]/'custom_components'/'tv_control_center'/'audio.py'
spec=importlib.util.spec_from_file_location('tvcc_audio',path)
audio=importlib.util.module_from_spec(spec)
spec.loader.exec_module(audio)

class AudioTests(unittest.TestCase):
    def test_disabled(self):
        self.assertEqual(audio.audio_args(False),['-an'])
    def test_enabled(self):
        args=audio.audio_args()
        self.assertNotIn('-an',args)
        self.assertEqual(args[args.index('-map')+1],'0:a:0?')
        self.assertEqual(args[args.index('-c:a')+1],'aac')
        self.assertEqual(args[args.index('-profile:a')+1],'aac_low')
        self.assertEqual(args[args.index('-ar')+1],'48000')
    def test_integration(self):
        stream=(path.parent/'streaming.py').read_text()
        self.assertIn("*audio_args(d.get('audio_enabled',True))",stream)
        self.assertNotIn("'-map','0:v:0','-an'",stream)
        self.assertIn("add('audio_enabled',bool,True)",(path.parent/'config_flow.py').read_text())
if __name__=='__main__': unittest.main()
