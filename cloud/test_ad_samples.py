import unittest

from ad_service import verify_samples


class AdSamples(unittest.TestCase):
    def setUp(self):
        self.refs = [bytes([n])*8100 for n in (50,120,200)]
        self.frames = b"".join(ref + bytes([160])*4050 for ref in self.refs)
        self.sound = bytes([110,140])*120000

    def test_layout_and_audio(self):
        verify_samples(self.refs,self.frames,self.sound)

    def test_reordered_or_short_video(self):
        with self.assertRaises(ValueError):
            verify_samples(self.refs[::-1],self.frames,self.sound)
        with self.assertRaises(ValueError):
            verify_samples(self.refs,self.frames[:-1],self.sound)

    def test_one_missing_line(self):
        frames = bytearray(self.frames)
        start = 90*(135+109)
        frames[start:start+900] = bytes(900)
        with self.assertRaises(ValueError):
            verify_samples(self.refs,frames,self.sound)

    def test_one_silent_scene(self):
        audio = bytearray(self.sound)
        audio[80000:160000] = bytes([128])*80000
        with self.assertRaises(ValueError):
            verify_samples(self.refs,self.frames,audio)
