import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/resolve-colorist/scripts'))
from pipeline import classify, nano_mode, verify_encoding, verified_file, script
from camera_match import compare


class ColorPipeline(unittest.TestCase):
    def test_vendor_evidence_overrides_container(self):
        self.assertEqual(classify((2,2,2), sony=('s-gamut3-cine','s-log3-cine')), 'sony-slog3-cine')
        self.assertEqual(classify((1,1,1), nano=19), 'nano-dlog-m')
        self.assertEqual(classify((1,1,1), iphone=True), 'iphone-sdr')

    def test_no_guess(self):
        for evidence in [{}, dict(nano=2), dict(sony=('s-gamut3','s-log3')),
                         dict(iphone=True, nano=19)]:
            with self.assertRaises(ValueError):
                classify((1,1,1), **evidence)
        for tags in [(9,18,9), (9,16,9), (2,2,2)]:
            with self.assertRaises(ValueError):
                classify(tags, iphone=True)

    def test_nano_stream_metadata(self):
        packet = b'\x0a\x10dvtm_ow001.proto\x12\x04\x22\x02\x08\x13'
        self.assertEqual(nano_mode(packet), 19)
        for invalid in [packet[:-1],packet*2,packet.replace(b'ow001',b'other')]:
            with self.assertRaises(ValueError):
                nano_mode(invalid)

    def test_encoding_and_asset_holds(self):
        verify_encoding('iphone-sdr', 'h264', 'yuv420p', 1)
        for encoding in [('hevc', 'yuv420p10le', 1), ('h264', 'yuv420p', 2)]:
            with self.assertRaises(ValueError):
                verify_encoding('iphone-sdr', *encoding)
        with self.assertRaises(ValueError):
            verified_file(Path(__file__), 'wrong')
        compile(script(), 'inspect', 'exec')

    def test_every_stage_and_skin_guard(self):
        a = np.full((2,8,8,3), 110, np.uint8)
        a[:,4:6,4:6] = [150,100,90]
        b = a.copy()
        b[:,4:6,4:6] = [155,105,119]
        p = [dict(id='portrait', frames=2, crop=[0,0,1,1],
                  check=[[0,2,2,1],[1,2,2,1]], skin=[[0,5,5,1],[1,5,5,1]])]
        early = compare(a,b,p,stage='exposure')
        self.assertIn([0,'skin hue'], early['issues'])
        self.assertFalse(compare(a,b,p,stage='skin')['issues'])
        self.assertIn([0,'reload changed'], compare(a,b,p,stage='reload')['issues'])
        self.assertEqual(len(early['shots'][0]['skin']),2)
        self.assertIn([0,'skin hue'], compare(a,b,p,stage='look')['issues'])
        del p[0]['skin']
        with self.assertRaises(ValueError):
            compare(a,b,p,stage='look')
