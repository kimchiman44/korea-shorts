import unittest
import tempfile
from pathlib import Path
from .base import ROOT, catalog, read, validate
from .produce import plan,storyboard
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
            lines=[dict(accent=b[3]) for b in ep["beats"]]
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
