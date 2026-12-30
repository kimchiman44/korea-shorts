"""No credentials, network traffic, synthesis or live changes."""
import hashlib
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from ops import record_day as day


class Plan(unittest.TestCase):
    def setUp(self):
        self.roster=day.sources._ROSTER['reservations']
        self.first=[r['key'] for r in self.roster if r['slot'][5:16] in
                    ('01-16T08:00','01-16T12:30','01-15T08:00')]
        self.ready={'originals':self.first,'recordedOn':'2026-12-30'}
        self.state={'clearedAt':'2026-12-30','jobs':{k:dict(state='confirmed') for k in self.first}}

    def test_requires_cancellation_and_confirmed_delivery(self):
        for state in (dict(self.state,clearedAt=None),dict(self.state,jobs={}),
                      dict(self.state,jobs={k:dict(state='pending') for k in self.first})):
            self.assertFalse(day.plan(state,self.ready,self.roster,'2026-12-31')[0])
        self.assertFalse(day.plan(self.state,self.ready,self.roster,'2026-12-30')[0])

    def test_future_eligible_batches_do_not_overlap(self):
        done=set(self.first)
        sizes=[]
        while True:
            choices=day.pick(self.roster,done)
            if not choices:break
            keys={r['key'] for r,text in choices}
            self.assertFalse(done.intersection(keys))
            self.assertLessEqual(sum(day.tc.estimate(text) for r,text in choices),1050)
            self.assertEqual(len(choices),len(keys))
            sizes.append(len(keys))
            done.update(keys)
        self.assertEqual(len(done),10)
        self.assertEqual(sizes[0],3)

    def test_unbound_or_changed_original_stops(self):
        row=next(r for r in self.roster if r['key'] in self.first)
        with self.assertRaises(day.sources.Skip):
            day.sources.original_text(dict(row,title='other'))
        self.assertFalse(day.pick([dict(row,topic=None)],set()))


if __name__=='__main__':
    unittest.main()
