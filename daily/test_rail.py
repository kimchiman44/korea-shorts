"""Offline tests only. Never contact YouTube, send media or modify the ledger."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from studio import base
from . import channel as c, rail, batch, desk
from .heritage import Skip


def tasks():
    return [dict(slot=d,variant='brisk') for d in ('2026-12-30T17:30:00+09:00',
            '2027-01-19T12:30:00+09:00','2027-01-20T10:00:00+09:00')]


class Railway(unittest.TestCase):
    def test_story_preserves_exact_title_and_f1_pronunciation(self):
        row=rail.card()
        ep=desk.build_story(row,row['sources'])
        self.assertEqual(ep['title'],ep['beats'][0][0])
        self.assertEqual(ep['title'],c.RAIL_TITLE)
        self.assertEqual(len(ep['beats']),17)
        self.assertEqual(ep['graphics'][0],'question')
        self.assertEqual(ep['graphics'][8],'total')
        self.assertEqual(ep['graphics'][10],'route')
        self.assertIn('이십 킬로미터',ep['beats'][8][1])
        self.assertIn('십 킬로미터',ep['beats'][10][1])

    @patch.dict(os.environ,dict(GITHUB_EVENT_NAME='schedule',RAIL_ONLY='false'))
    def test_existing_slots_only_and_no_tribute_replacement(self):
        batch=c.railway_task(tasks(),set(),set(),{})
        self.assertEqual([r['slot'] for r in batch],[r['slot'] for r in tasks()])
        self.assertEqual([i for i,v in enumerate(batch) if v.get('rail')],[1])
        self.assertFalse(c.railway_task([],set(),set(),{}))
        self.assertEqual(c.railway_task(tasks()[:1],set(),set(),{}),tasks()[:1])
        for t in (rail.TOPIC,rail.TRIBUTE):
            rows=c.railway_task(tasks(),{c.fingerprint(t)},set(),{})
            self.assertEqual(rows,tasks())

    @patch.dict(os.environ,dict(GITHUB_EVENT_NAME='workflow_dispatch',RAIL_ONLY='true'))
    def test_request_cannot_post_substitutes_or_take_wrong_slot(self):
        blocked={'2027-01-19T10:00:00+09:00':'industry'}
        chosen=c.railway_task(tasks(),set(),set(),blocked)
        self.assertEqual(len(chosen),1)
        self.assertEqual(chosen[0]['slot'],tasks()[2]['slot'])
        self.assertTrue(chosen[0]['rail'])
        self.assertFalse(c.railway_task(tasks(),set(),{c.fingerprint(rail.TITLE)},{}))
        self.assertFalse(c.railway_task(tasks()[:1],set(),set(),{}))
        self.assertFalse(c.railway_task(tasks(),{c.fingerprint(rail.TOPIC)},set(),{}))

    def test_three_prior_attempts_block_new_rail(self):
        now=c.parse('2026-12-29T22:30:00+09:00')
        book=c.Reservations({x['slot']:dict(state='pending',topic=str(i),category='sports',
                            reservedAt=now.isoformat()) for i,x in enumerate(tasks())})
        self.assertFalse(c.allocation(now,[],book))

    @patch('builtins.print')
    def test_bad_zip_does_not_occupy_a_delivery_directory(self,_):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            archive=root/'rail.zip'
            archive.write_bytes(b'spoiled')
            with patch.object(rail,'BUNDLE',archive),patch.object(rail,'render',side_effect=AssertionError):
                with self.assertRaises(Skip):
                    rail.delivery(root/'0',dict(topics=[],titles=[]))
                self.assertFalse((root/'0').exists())

    @patch('builtins.print')
    def test_rejected_rail_is_never_replaced_by_first_available_story(self,_):
        with tempfile.TemporaryDirectory() as tmp, patch.object(batch,'WORK',Path(tmp)), \
             patch.object(rail,'delivery',side_effect=Skip('quality')), \
             patch.object(batch,'produce',side_effect=AssertionError):
            base.write(Path(tmp)/'plan.json',dict(tasks=[dict(tasks()[1],rail=True)],topics=[],titles=[]))
            with self.assertRaises(Skip):
                batch.main()
            self.assertTrue((Path(tmp)/'held-0').is_file())
            self.assertFalse((Path(tmp)/'0').exists())

    @patch.dict(os.environ,dict(GITHUB_REPOSITORY=c.REPO,GITHUB_REF='refs/heads/main',
                                GITHUB_EVENT_NAME='workflow_dispatch',PUBLISH='true',RAIL_ONLY='true'))
    @patch.object(c,'redubbing',lambda:False)
    def test_publish_rejects_non_rail_manifest_before_auth(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(c,'WORK',Path(tmp)), \
             patch.object(c.sys,'argv',['channel.py','publish']),patch.object(c,'auth',side_effect=AssertionError):
            base.write(Path(tmp)/'plan.json',dict(tasks=tasks()[1:]))
            with self.assertRaises(c.Closed):
                c.main()
            base.write(Path(tmp)/'plan.json',dict(tasks=[dict(tasks()[1],rail=True)]))
            (Path(tmp)/'0').mkdir()
            base.write(Path(tmp)/'0'/'delivery.json',dict(topic='other'))
            with self.assertRaises(c.Closed):
                c.main()
