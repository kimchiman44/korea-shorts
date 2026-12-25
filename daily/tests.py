import datetime as dt
import unittest
from unittest.mock import patch
from . import channel as c
from .heritage import evidence, Skip
from .scripts import FEATURES,feature

class Scheduling(unittest.TestCase):
    now=c.parse('2026-12-25T11:00:00+09:00')

    def test_never_uses_existing_calendar(self):
        first=c.choose(self.now,set())
        self.assertEqual(first,[f'2027-01-15T{t}:00+09:00' for t in c.CLOCKS])
        self.assertEqual(c.choose(self.now,{first[0]}),first[1:])
        self.assertEqual(c.choose(self.now,set(first)),[])
        self.assertEqual(c.choose(self.now-dt.timedelta(days=1),set()),[])
        self.assertEqual(c.choose(self.now,set(['2027-01-15T08:02:00+09:00'])),first[1:])

    def test_minimum_lead_and_daily_cap(self):
        now=c.parse('2027-01-18T05:01:00+09:00')
        self.assertEqual(c.choose(now,set())[0][11:16],'12:30')
        used={str(now.date())+'T'+h+':00+09:00' for h in ['06:00','10:30','16:00']}
        self.assertEqual(c.choose(now,used)[0][:10],'2027-01-19')

    def test_experiment(self):
        names={str(i):'brisk' if i<3 else 'story' for i in range(6)}
        data=[[str(i),55,67 if i<3 else 78] for i in range(6)]
        self.assertEqual(c.infer(data,names,{}),'story')
        self.assertEqual(c.infer(data[:-1],names,{}),'')
        self.assertEqual(c.infer([],{},{}),'')

    def test_foreign_channel(self):
        with patch.object(c,'yt',return_value={'items':[{'id':'other'}]}):
            with self.assertRaises(c.Closed):c.channel('test')

    def test_insert_never_repeats_if_response_is_lost(self):
        t=self.now
        first=c.choose(t,set())[0]
        saved={}
        def save(sha,slots):
            saved.update(slots)
            return 'sha'
        with patch.object(c,'validate',return_value=({'topic':'안양','variant':'story'},
                   {'title':'돌기둥','description':'설명'},c.Path(__file__))), \
             patch.object(c,'inventory',return_value=(set(),set(),set(),{},{})), \
             patch.object(c,'ledger',return_value=('sha',saved)), \
             patch.object(c,'save',side_effect=save),patch.object(c.dt,'datetime',wraps=dt.datetime) as clock, \
             patch.object(c,'request',side_effect=['https://www.googleapis.com/upload/youtube/v3/videos?id=1',
                  c.Closed('connection lost')]) as send:
            clock.now.return_value=t
            for _ in range(2):
                with self.assertRaises(c.Closed):c.upload('test',first,None)
            self.assertEqual(send.call_count,2)
            self.assertEqual(saved[first]['state'],'pending')

    def test_evidence_must_match(self):
        with self.assertRaises(Skip):evidence({'content':'827년'},['829년'],'건립 시기')
        for k,v in FEATURES.items():
            ep,_=feature(dict(content=v[2],ccbaMnm1='우리 유산',key=k,ccmaName='사적',
                              url='https://test',page='https://test'))
            self.assertGreaterEqual(len(ep['beats']),15)
