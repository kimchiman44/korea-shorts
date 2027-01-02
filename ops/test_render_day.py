"""Offline checks of the tag trigger and local receipt handoff."""
import datetime as dt
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('render_day',Path(__file__).with_name('render_day.py'))
render=importlib.util.module_from_spec(spec)
spec.loader.exec_module(render)


class ReviewHandoff(unittest.TestCase):
    def test_skipped_push_never_sends_a_tag(self):
        for msg in ('Checkpoint [skip ci]', 'edit [CI skip]', 'no\n\nskip-checks: true',
                    'state [skip actions]', '[actions skip]', '[no ci]'):
            with patch.object(render,'command',return_value=msg) as cmd:
                with self.assertRaisesRegex(RuntimeError,'No tag sent'):
                    render.dispatch(None,'base')
                self.assertEqual(cmd.call_count,1)
        render.ensure_triggerable('Checkpoint narration replacement')

    def test_reuse_never_loses_requested_date_or_overwrites_a_moved_queue(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'daily').mkdir()
            day='2099-01-01'
            (root/day).mkdir()
            (root/day/'order').write_text('["one","two"]')
            ready=root/'daily/redub-ready.json'
            state=root/'daily/redub-state.json'
            state.write_text(json.dumps(dict(clearedAt='ok',jobs={})))
            old=dict(originals=['one','two'],publishOn='2099-01-02',run=1)
            ready.write_text(json.dumps(old))
            with patch.object(render,'PRIVATE',root),patch.object(render,'ROOT',root), \
                 patch.object(render,'review_base',side_effect=['a','a','b','b','b']), \
                 patch.object(render,'dispatch') as dispatch,patch('builtins.print'), \
                 patch.object(render,'receipt',return_value=dict(old,run=2)) as receipt:
                with self.assertRaises(ValueError):
                    render.stage(day,2,dt.date(2099,1,3))
                with self.assertRaises(ValueError):
                    render.stage(day,2,None)
                self.assertEqual(json.loads(ready.read_text()),old)
                render.stage(day,2,None)
                receipt.assert_called_with(2,root/day,day,'2099-01-02')
                self.assertEqual(json.loads(ready.read_text())['run'],2)
                dispatch.assert_not_called()


if __name__=='__main__':
    unittest.main()
