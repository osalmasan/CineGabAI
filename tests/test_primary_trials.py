import unittest

import color_trials as ct
from test_color_controller import event, inventory
import color_pipeline as cp


def proof(rgb, **changes):
    return dict(dict(rgb=rgb, frame=2, base="clean", subject=50, black=0, clipped=0,
                     skin=[30,.12], detail_ok=True, light_ok=True, skin_ok=True), **changes)


def scans():
    return {k:dict(clip="A", base="clean", frames=12, method=k,
                   low=[0]*4, high=[0]*4) for k in ("primaries_offset","linear_gain")}


def gain():
    return dict(gamma_test=dict(clip="A",frames=12,mean_delta=.01,only_gamma_changed=True,
                                gain=[.93,1,1.08]),node_gamma="Linear", gamut="DWG", input_transform="input CST",
                output_transform="output CST", verified=True, project_unchanged=True,
                master_before=1, master_after=1, lum_mix=100,
                gain_before=[1,1,1], gain_after=[.93,1,1.08])


def regions():
    return dict(subject=[[32,.14],[33,.15]], background=[[160,.1],[161,.12]],
                background_id="wall")


class PrimaryTests(unittest.TestCase):
    def test_gain(self):
        self.assertEqual(ct.linear_gain(gain()), [-.07,0,.08])
        for bad in (None,dict(gain()["gamma_test"],mean_delta=0),
                    dict(gain()["gamma_test"],only_gamma_changed=False),
                    dict(gain()["gamma_test"],gain=[1]*3)):
            with self.assertRaisesRegex(ValueError, "Gamma"):
                ct.linear_gain(dict(gain(),gamma_test=bad))
        for bad in [dict(node_gamma="log"),dict(project_unchanged=False),
                    dict(gain_after=[1,1,1]),dict(lum_mix=None),dict(master_after=2)]:
            with self.assertRaises(ValueError):
                ct.linear_gain(dict(gain(),**bad))
        self.assertAlmostEqual(ct.gain_seed([[.4,.3,.2],[.2,.15,.1]])[2],1.5)

    def test_compare(self):
        trials=dict(preserve=proof([60,50,40]),primaries_offset=proof([52,50,48]),
                    linear_gain=proof([50]*3,skin=[85,.22]))
        self.assertEqual(ct.compare(trials,True,scans=scans())["choice"],"primaries_offset")
        trials["primaries_offset"]["clipped"]=.03
        self.assertEqual(ct.compare(trials,True,scans=scans())["choice"],"preserve")
        trials["linear_gain"]["frame"]=8
        with self.assertRaises(ValueError):
            ct.compare(trials,True,scans=scans())

    def test_controller_gain(self):
        state=dict(clips=cp.inventory(inventory("A")),operator="editor")
        for stage in cp.STAGES[:4]:
            cp.record(state,event(None,"A",stage))
        r=event(None,"A","balance")
        r.update(correction="adjusted",control="linear_gain",linear=gain(),channel_scans=scans(),
                 patches=[dict(surface=s,light="shade",rgb=[58,54,50]) for s in ("wall","card")],
                 trials=dict(preserve=proof([69,65,60]),primaries_offset=proof([67,65,63]),
                             linear_gain=proof(r["rgb"],skin=r["skin"])))
        for sample in r["trials"].values():
            sample["skin"]=r["skin"]
        cp.record(state,r)
        self.assertEqual(r["direction"]["choice"],"linear_gain")

    def test_channel_selection(self):
        trials=dict(preserve=proof([60,50,40]),primaries_offset=proof([52,50,48]),
                    linear_gain=proof([50]*3))
        evidence=scans()
        def choose():
            return ct.compare(trials,True,scans=evidence,clip="A",frames=12,linear=gain())
        self.assertEqual(ct.compare(trials,True,scans=evidence)["choice"],"primaries_offset")
        self.assertEqual(choose()["choice"],"linear_gain")
        evidence["linear_gain"]["low"]=[.0011,0,0,0]
        self.assertEqual(choose()["choice"],"primaries_offset")
        evidence["primaries_offset"]["high"]=[0,0,0,.002]
        self.assertEqual(choose()["choice"],"preserve")
        self.assertIn("linear_gain",ct.compare(trials,True,creative=True,scans=evidence)["blocked"])
        for bad in (dict(frames=11),dict(clip="B"),dict(method="other"),dict(base="other"),
                    dict(low=[0]*3),dict(high=[float("nan")]*4)):
            evidence=scans()
            evidence["linear_gain"].update(bad)
            with self.assertRaises(ValueError):
                choose()
        with self.assertRaises(ValueError):
            ct.compare(trials,True)

    def test_prime(self):
        r=dict(prime=["exposure","contrast","toe"],node_space="DaVinci Intermediate",
               space_verified=True,pivot_space="DaVinci Intermediate",pivot=.34,
               midtones=[50,50.5,51],correction="adjusted")
        self.assertEqual(ct.prime(r)["drift"],1)
        for bad in [dict(pivot_space="Rec709"),dict(midtones=[50,56,50]),
                    dict(prime=["contrast","exposure"])]:
            with self.assertRaises(ValueError):
                ct.prime(dict(r,**bad))

    def test_regions(self):
        a=regions()
        self.assertGreater(ct.region_match(a,a)["separation"],0)
        b=dict(a,background_id="sea",subject=[[359,.12],[1,.12]])
        result=ct.region_match(b,a)
        self.assertIsNone(result["background_distance"])
        self.assertTrue(result["review"])
        self.assertLess(ct.region_match(b,b)["subject_distance"],.001)

    def test_saturation(self):
        s=dict(control="colorslice",before=1,after=1.04,available=True,
               balance_compared=True,cut_ok=True)
        self.assertEqual(ct.saturation(s,[33,.1],[34,.105]),"colorslice")
        for bad in [dict(available=False),dict(before=0),dict(cut_ok=False)]:
            with self.assertRaises(ValueError):
                ct.saturation(dict(s,**bad),[33,.1],[34,.105])
        with self.assertRaises(ValueError):
            ct.saturation(s,[33,.1],[37,.3])

    def test_fill(self):
        w=dict(control="subtract",key="right",target="left",softness=.7,
               polarity="inside",stops=-.25,hidden_review=True,moving=False,
               alternatives=["preserve","subtract","rescue"],motion_ok=True)
        self.assertEqual(ct.window(w)["shape"],"gradient")
        for bad in [dict(stops=.3),dict(target="right"),dict(moving=True),
                    dict(hidden_review=False)]:
            with self.assertRaises(ValueError):
                ct.window(dict(w,**bad))

    def test_skin_stage_requires_decision(self):
        state=dict(clips=cp.inventory(inventory("A")),operator="editor")
        for stage in cp.STAGES[:6]:
            cp.record(state,event(None,"A",stage))
        r=event(None,"A","skin")
        r.pop("saturation",None)
        with self.assertRaises(ValueError):
            cp.record(state,r)

class OfflineTests(unittest.TestCase):
    def test_image_probe(self):
        from pathlib import Path
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"skills/resolve-colorist/scripts"))
        import primary_probe as pp
        import numpy as np
        data=np.array([[[0,50,65535],[50,50,50]]],dtype=np.uint16)
        self.assertEqual(pp.endpoints(data).tolist(),[[.5,0,0,.5],[0,0,.5,.5]])
        a=np.full((24,48,3),.25)
        a[:,:24]=[.6,.4,.25]
        boxes=dict(subject=[1,1,10,10],background=[32,1,10,10])
        result=pp.measure(a,boxes)
        self.assertGreater(result["subject"][1],.05)
        self.assertAlmostEqual(result["background"][1],0)
        b=pp.apply_gain(a,[1,1,2])
        self.assertAlmostEqual(b[0,0,2],.5)
        self.assertAlmostEqual(a[0,0,2],.25)
        with self.assertRaises(ValueError):
            pp.measure(a,dict(boxes,subject=[47,0,5,5]))
        with self.assertRaises(ValueError):
            pp.measure(a,dict(boxes,background=boxes["subject"]))

    def test_gamma_probe(self):
        from pathlib import Path
        import sys
        from unittest.mock import patch
        import numpy as np
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"skills/resolve-colorist/scripts"))
        import primary_probe as pp
        spec=dict(clip="A",frames=1,gain=[.8,1,1.02],video_range_709_verified=True,
                  gamma_proofs=dict(default="x",linear="y"),only_gamma_changed=True)
        frame=np.zeros((4,4,3),dtype=np.uint16)
        with patch.object(pp,"pixels",side_effect=lambda k:iter([(0,frame)])):
            self.assertEqual(pp.scan(spec)["gamma_test"]["mean_delta"],0)
        with patch.object(pp,"pixels",side_effect=lambda k:iter([(0,frame if k=="x" else frame+512)])):
            self.assertGreater(pp.scan(spec)["gamma_test"]["mean_delta"],.001)
            with self.assertRaises(ValueError):
                pp.scan(dict(spec,frames=2))

    def test_streaming_channel_peaks(self):
        from pathlib import Path
        import sys
        from unittest.mock import patch
        import numpy as np
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"skills/resolve-colorist/scripts"))
        import primary_probe as pp
        spec=dict(clip="A",base="clean",frames=3,video_range_709_verified=True,
                  proofs=dict(preserve="a",linear_gain="b",primaries_offset="c"))
        zero=np.zeros((2,4))
        data={k:[(i,zero) for i in range(3)] for k in "abc"}
        spike=zero.copy()
        spike[1,1]=.003
        data["b"][1]=(1,spike)
        with patch.object(pp,"readings",side_effect=lambda k:iter(data[k])):
            result=pp.scan(spec)["channel_scans"]
            self.assertEqual(result["linear_gain"]["high"],[0,.003,0,0])
            self.assertEqual(result["primaries_offset"]["high"],[0]*4)
            data["b"][1]=(2,spike)
            with self.assertRaises(ValueError):
                pp.scan(spec)
            data["b"].pop(1)
            with self.assertRaises(ValueError):
                pp.scan(spec)

    def test_no_neutral(self):
        trials={k:proof(None) for k in ("preserve","primaries_offset","linear_gain")}
        res=ct.compare(trials,True,scans=scans(),creative=True)
        self.assertEqual(res["technical_wb"],"unverified")
        self.assertNotIn("choice",res)
        with self.assertRaises(ValueError):
            ct.compare(trials,True,scans=scans())

    def test_prime_contrast_only(self):
        from color_direction import exposure_control
        self.assertEqual(exposure_control(dict(stage="rough",correction="adjusted",
                         control="preserve",prime=["exposure","contrast"])), "preserve")

    def test_failed_patch_does_not_win(self):
        trials=dict(preserve=proof([60,50,40]),primaries_offset=proof([52,50,48]),
                    linear_gain=proof([50]*3,skin=None,skin_ok=False))
        self.assertEqual(ct.compare(trials,True,scans=scans())["choice"],"primaries_offset")

    def test_post_look_does_not_certify_neutral(self):
        import tempfile
        from pathlib import Path
        state=dict(clips=cp.inventory(inventory("A")),operator="editor")
        with tempfile.TemporaryDirectory() as d:
            for stage in cp.STAGES:
                r=event(Path(d),"A",stage,"A")
                if stage=="balance":
                    r.pop("rgb")
                    r.update(wb="hold",neutral_exception="Motivated lamp light")
                if stage=="look":
                    r.update(creative_choice="linear_gain",channel_scans=scans(),correction="adjusted",linear=gain(),
                             creative_trials={k:proof(None) for k in
                                              ("preserve","primaries_offset","linear_gain")})
                cp.record(state,r)
                if stage=="look":
                    self.assertEqual(r["direction"]["technical_wb"],"hold")
                    break
