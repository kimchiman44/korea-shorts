import unittest
import tempfile
from pathlib import Path
from .base import ROOT, catalog, read, validate
from .produce import plan,storyboard,research
from unittest.mock import patch
from .quality import audit
from .commons import approved
from .voice import stamp

class Checks(unittest.TestCase):
    def test_selection(self):
        self.assertEqual(plan("자동")[0]["id"],"14_getbol")
        self.assertEqual(plan("auto",['14_getbol'])[0]["id"],"01_gim")
        self.assertEqual(len(plan("전체")),14)
        self.assertEqual(plan("김 수출,한글")[0]["id"],"01_gim")
        for value in ["$(exit 0)","./secret","01,01","00"]:
            with self.assertRaises(ValueError):plan(value)
        with self.assertRaises(ValueError):plan("한글",["02_hangeul"])
    def test_catalog(self):
        for ep in catalog().values():
            validate(ep)
            m=read(ROOT/'media'/(ep["id"]+'.json'))
            self.assertEqual({a["id"] for a in m["assets"]},set(m["order"])-{"map"})
            self.assertEqual(len(set(a['sha1'] for a in m["assets"])),len(m["assets"]))
            self.assertEqual(len(m["order"]),len(ep['beats']))
            lines=[dict(accent=b[3],text=b[0]) for b in ep["beats"]]
            storyboard(ep,lines,m)
            self.assertTrue(all(l["media"] and l["label"] for l in lines))
    def test_rights(self):
        data=dict(mime='image/jpeg',width=1920,height=1080,size=90000,extmetadata={})
        for license in ['','CC BY-NC 4.0','CC BY-ND 4.0','CC BY-SA 3.0','Public domain']:
            data['extmetadata']={'LicenseShortName':{'value':license}}
            with self.assertRaises(ValueError):approved(dict(title="File:a",imageinfo=[data]))
    def test_failed_delivery(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(audit(Path(d),[],[])['passed'])
    def test_subtitles(self):
        self.assertEqual(stamp(59.9997),"00:01:00,000")
        self.assertEqual(stamp(1/30),"00:00:00,033")

    @patch("studio.produce.time.sleep")
    @patch("studio.produce.verify")
    def test_outage_is_different_from_changed_evidence(self,verify,sleep):
        ep=plan("01")[0]
        verify.return_value={"status":"mismatch","missing":["11.3"]}
        self.assertEqual(research(ep)[0]["status"],"mismatch")
        verify.return_value={"status":"unavailable"}
        receipt=read(ROOT/"verified.json")[ep["id"]][0]
        from .base import now
        for at,claim,result in [(now(),receipt["claim"],"verified_snapshot"),
                                (now(),"changed","unavailable"),
                                ("2020-01-01T00:00:00+00:00",receipt["claim"],"unavailable")]:
            with patch("studio.produce.read",return_value={ep["id"]:[dict(receipt,checked=at,claim=claim)]}):
                self.assertEqual(research(ep)[0]["status"],result)

    def test_all_captions_fit(self):
        from .quality import SAFE
        from .graphics import lettering
        from .base import CACHE
        if not (CACHE/"Black.otf").exists():
            self.skipTest("Fonts fetched during first render")
        for ep in catalog().values():
            for i,b in enumerate(ep["beats"]):
                s=dict(text=b[0],accent=b[3])
                lettering(s,ep["style"],i==0)
                x,y,r,bottom=s["box"]
                self.assertTrue(SAFE[0]<=x<r<=SAFE[2] and SAFE[1]<=y<bottom<=SAFE[3])
