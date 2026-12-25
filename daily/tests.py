import datetime as dt
import unittest
from unittest.mock import patch
from . import channel as c
from .heritage import evidence, Skip
from .scripts import FEATURES,feature

class Scheduling(unittest.TestCase):
    now=c.parse('2026-12-25T11:00:00+09:00')

    @patch.dict(c.os.environ,{'GITHUB_EVENT_NAME':'schedule','EXTRA_DAY':'true'})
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
        used.pop()
        self.assertEqual(c.choose(now,used)[1][:10],'2027-01-19')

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
             patch.object(c,'inventory',return_value=(set(),set(),set(),{},{},set())), \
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

    def test_dynamic_story_is_grounded(self):
        from .explore import auto, korean
        self.assertEqual(korean(1993),'천구백구십삼')
        info=dict(ccbaMnm1='새봄 마을 고택',ccmaName='국가민속문화유산',ccbaAsdt='19720402',
            key='1483500210000',url='https://e',page='https://e',ccbaQuan='1동',ccceName='조선시대',
            content='기단을 만들었다. 앞면 3칸·옆면 5칸으로 구성하였다. '+'가나다 '*42)
        ep=auto(info)
        self.assertIn('정면 세 칸에',[b[0] for b in ep['beats']])
        self.assertIn('앞면 3칸·옆면 5칸',ep['sources'][0]['terms'])
        with self.assertRaises(Skip):auto(dict(info,content='알 수 없는 자료입니다.'*20))
        with self.assertRaises(Skip):auto(dict(info,ccbaMnm1='서울 숭례문'))

    def test_matching_uses_related_subjects(self):
        from .matching import matches
        self.assertGreater(matches('갯돌은 왜 둥글까요','몽돌해안'),matches('갯돌은 왜 둥글까요','나무'))
        self.assertGreater(matches('방풍림','원림'),0)

    def test_licence_rows_must_pair(self):
        from .heritage import photos
        from xml.etree.ElementTree import fromstring
        row=dict(key='1234567890123',params={},ccbaMnm1='기둥')
        root=fromstring('<r><ccbaMnm1>기둥</ccbaMnm1><imageUrl>a</imageUrl></r>')
        with patch('daily.heritage.xml',return_value=(root,'https://test')):
            with self.assertRaisesRegex(Skip,'unpaired'):photos(row)
        for code in ('D/F','B/F','C','F',''):
            root=fromstring('<r><ccbaMnm1>기둥</ccbaMnm1>'+(
                f'<imageUrl>https://www.khs.go.kr/unisearch/images/x/a.jpg</imageUrl><imageNuri>{code}</imageNuri><ccimDesc>기둥</ccimDesc>'*10)+'</r>')
            with patch('daily.heritage.xml',return_value=(root,'https://test')):
                with self.assertRaisesRegex(Skip,'licensed'):photos(row)

    def test_uploaded_time_must_be_verified(self):
        slot='2027-01-15T08:00:00+09:00'
        info=dict(items=[dict(snippet={'channelId':c.CHANNEL},status=dict(
            privacyStatus='private',publishAt='2027-01-14T23:00:00Z',uploadStatus='processed'))])
        with patch.object(c,'yt',return_value=info),patch.object(c.time,'sleep'):
            c.status('token','v',slot)
            with self.assertRaises(c.Closed):c.status('token','v','2027-01-15T20:00:00+09:00')

    def test_never_repeats_same_panorama(self):
        from .film import cut
        ep={'id':'90_k0000000000000','topic':'전경','style':'history','graphics':{},
            'tags':['자료','사적'],'sources':[{'terms':['a','b','c','단서']}]}
        assets=[{'id':str(n),'title':'자료 '+str(n)} for n in range(10)]
        scenes=[dict(text='자료',accent='자료') for _ in range(17)]
        cut(ep,scenes,assets,'story')
        wides=[s['media'] for s in scenes if s.get('panorama')]
        self.assertTrue(wides)
        self.assertEqual(len(wides),len(set(wides)))

    @patch.dict(c.os.environ,{'GITHUB_EVENT_NAME':'workflow_dispatch','EXTRA_DAY':'true'})
    def test_manual_day_respects_existing_slots_and_cap(self):
        busy={f'2027-01-15T{t}:00+09:00' for t in c.CLOCKS}
        more=c.choose(self.now,busy)
        self.assertEqual(more,[f'2027-01-16T{t}:00+09:00' for t in c.CLOCKS])
        self.assertEqual(c.choose(self.now,busy|set(more)),[])

    def test_rotation_and_retry(self):
        from collections import Counter
        from .batch import line_up,priority,LAND
        start=dt.date(2027,1,16)
        days=[str(start+dt.timedelta(days=i)) for i in range(24)]
        for day in days:
            row=line_up(day)
            self.assertEqual(len(set(row)),3)
            self.assertLessEqual(len(set(row)&LAND),1)
        counts=Counter(k for day in days[:8] for k in line_up(day))
        self.assertEqual(counts,{k:2 if k in LAND else 5 for k in c.SECTIONS})
        for idx in range(3):
            self.assertEqual({line_up(d)[idx] for d in days},set(c.SECTIONS))
        slots=[days[0]+'T'+t for t in c.CLOCKS]
        self.assertEqual(list(priority(slots[2],{slots[0]:'sports',slots[1]:'nature'})),['industry','technology','food'])

    def test_directed_features(self):
        from .desk import SEEDS,build_story
        for row in SEEDS.values():
            ep=build_story(row,row['sources'])
            self.assertEqual(len(ep['beats']),len(ep['photo_order']))
            self.assertEqual(set(map(int,row['pins'])),set(ep['photo_order']))
